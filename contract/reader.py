"""Read provider hook manifests and turn authored cases into Open Contracts bundles."""

from __future__ import annotations

import json
import re
import shlex
from pathlib import Path
from typing import Any


PLUGIN_ROOT = Path(__file__).resolve().parents[1]
HOOK_MANIFESTS = {
    "codex": PLUGIN_ROOT / "plugin" / "hooks" / "hooks.codex.json",
    "claude": PLUGIN_ROOT / "plugin" / "hooks" / "hooks.json",
}
PLUGIN_MANIFESTS = {
    "codex": PLUGIN_ROOT / "plugin" / ".codex-plugin" / "plugin.json",
    "claude": PLUGIN_ROOT / "plugin" / ".claude-plugin" / "plugin.json",
}
CLI_MANIFEST = PLUGIN_ROOT / "plugin" / "cw-plugin-cli-hooks.json"
_ENV_ASSIGNMENT = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$")


def read_json(path: str | Path) -> Any:
    """Read a JSON object from ``path`` and preserve useful parse errors."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in {path}: {exc}") from exc


def hook_entries(manifest: dict[str, Any], provider: str) -> dict[str, dict[str, Any]]:
    """Flatten a provider manifest into stable event/matcher/handler entries."""
    hooks = manifest.get("hooks")
    if not isinstance(hooks, dict):
        raise ValueError("provider hook manifest must contain an object named hooks")
    result: dict[str, dict[str, Any]] = {}
    for event, entries in hooks.items():
        if not isinstance(event, str) or not isinstance(entries, list):
            raise ValueError("hook events must map names to arrays")
        for event_index, entry in enumerate(entries):
            if not isinstance(entry, dict):
                raise ValueError(f"{event}[{event_index}] must be an object")
            matcher = entry.get("matcher", "*")
            commands = entry.get("hooks")
            if not isinstance(matcher, str) or not isinstance(commands, list):
                raise ValueError(f"{event}[{event_index}] must have matcher and hooks")
            for command_index, command in enumerate(commands):
                if not isinstance(command, dict) or command.get("type") != "command":
                    raise ValueError(f"{event}[{event_index}].hooks[{command_index}] must be a command")
                raw_command = command.get("command")
                if not isinstance(raw_command, str):
                    raise ValueError(f"{event}[{event_index}].hooks[{command_index}].command must be text")
                words = shlex.split(raw_command)
                assignments: dict[str, str] = {}
                while words and (match := _ENV_ASSIGNMENT.match(words[0])):
                    assignments[match.group(1)] = match.group(2)
                    words.pop(0)
                if len(words) < 2 or words[0] != "${CLAUDE_PLUGIN_ROOT}/dist/run-hook.sh":
                    raise ValueError(f"unsupported hook command in {provider}:{event}[{event_index}]")
                provider_value = assignments.get("CWPILOT_AGENT_PROVIDER")
                if provider_value != ("codex" if provider == "codex" else "claude-code"):
                    raise ValueError(f"{provider}:{event}[{event_index}] has the wrong provider binding")
                handler = words[1]
                entry_id = f"{event}/{matcher}/{event_index}/{command_index}"
                result[entry_id] = {
                    "id": entry_id,
                    "event": event,
                    "matcher": matcher,
                    "handler": handler,
                    "timeout": command.get("timeout"),
                    "provider": provider_value,
                }
    return result


def _call_definitions(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    calls = payload.get("hook_cli_calls")
    if not isinstance(calls, dict):
        raise ValueError("CLI manifest must contain hook_cli_calls")
    result = {}
    for name, definition in calls.items():
        if not isinstance(name, str) or not isinstance(definition, dict):
            raise ValueError("each hook_cli_calls entry must be an object")
        if "policy" in definition:
            if not isinstance(definition["policy"], dict) or "cmd" in definition:
                raise ValueError(f"{name} must define policy or cmd, not both")
            continue
        command = definition.get("cmd")
        if not isinstance(command, list) or not command or not all(isinstance(arg, str) for arg in command):
            raise ValueError(f"hook_cli_calls.{name}.cmd must be a non-empty string array")
        result[name] = {"cmd": command, "timeout": definition.get("timeout")}
    return result


def _matches_command_template(template: list[str], command: list[str]) -> bool:
    """Check authored argv structure against a manifest without substituting values."""
    if len(template) != len(command):
        return False
    for template_arg, actual_arg in zip(template, command):
        pieces = []
        offset = 0
        for placeholder in re.finditer(r"\{[A-Za-z_][A-Za-z0-9_]*\}", template_arg):
            pieces.append(re.escape(template_arg[offset:placeholder.start()]))
            pieces.append(".*?")
            offset = placeholder.end()
        pieces.append(re.escape(template_arg[offset:]))
        if not re.fullmatch("".join(pieces), actual_arg):
            return False
    return True


def _calls_predicate(calls: list[dict[str, Any]]) -> str:
    """Build a predicate requiring exactly the observed call events and argv."""
    terms = []
    for call_index, call in enumerate(calls):
        base = f".calls.{call_index}"
        terms.append(f"{base}.event == {json.dumps(call['event'])}")
        for argument_index, argument in enumerate(call["command"]):
            terms.append(
                f"{base}.command.{argument_index} == {json.dumps(argument)}"
            )
        terms.append(
            f"{base}.command.{len(call['command'])} == null"
        )
        if "exit_code" in call:
            terms.append(f"{base}.exit_code == {call['exit_code']}")
    terms.append(f".calls.{len(calls)} == null")
    return " AND ".join(terms)


def read_dataset(source: Any) -> dict[str, Any]:
    """Adapt one authored provider dataset into a validated Open Contracts bundle.

    Dataset cases name their manifest ``entry`` and include each expected CLI event
    with the complete command vector. The reader validates those authored calls against
    ``cw-plugin-cli-hooks.json`` so a command change requires an explicit dataset edit.
    """
    if not isinstance(source, dict):
        raise ValueError("provider dataset must be an object")
    provider = source.get("provider")
    if provider not in HOOK_MANIFESTS:
        raise ValueError("provider must be codex or claude")
    authored_cases = source.get("cases")
    if not isinstance(authored_cases, list):
        raise ValueError("provider dataset cases must be an array")
    manifest = read_json(HOOK_MANIFESTS[provider])
    plugin_manifest = read_json(PLUGIN_MANIFESTS[provider])
    version = plugin_manifest.get("version") if isinstance(plugin_manifest, dict) else None
    if not isinstance(version, str) or not version:
        raise ValueError(f"{provider} plugin manifest must define a non-empty version")
    entries = hook_entries(manifest, provider)
    cli_calls = _call_definitions(read_json(CLI_MANIFEST))

    normalized_cases = []
    seen_ids: set[str] = set()
    covered_calls: set[str] = set()
    for authored in authored_cases:
        if not isinstance(authored, dict):
            raise ValueError("each authored case must be an object")
        case_id = authored.get("id")
        entry_id = authored.get("entry")
        hook_input = authored.get("input")
        expected = authored.get("expected")
        if not isinstance(case_id, str) or not case_id or case_id in seen_ids:
            raise ValueError(f"invalid or duplicate case id: {case_id!r}")
        if entry_id not in entries:
            raise ValueError(f"case {case_id} names unknown manifest entry {entry_id!r}")
        if not isinstance(hook_input, dict) or not isinstance(expected, dict):
            raise ValueError(f"case {case_id} must contain input and expected objects")
        project_files = authored.get("project_files", {})
        environment = authored.get("environment", {})
        if not isinstance(project_files, dict) or not all(
            isinstance(path, str) and isinstance(content, str)
            for path, content in project_files.items()
        ):
            raise ValueError(f"case {case_id}.project_files must map paths to text")
        if not isinstance(environment, dict) or not all(
            isinstance(key, str) and isinstance(value, str)
            for key, value in environment.items()
        ):
            raise ValueError(f"case {case_id}.environment must map strings to strings")
        authored_calls = expected.get("calls", [])
        if not isinstance(authored_calls, list):
            raise ValueError(f"case {case_id}.expected.calls must be an array")
        if not authored_calls:
            raise ValueError(f"case {case_id}.expected.calls must contain observed CLI calls")
        expected_calls = []
        for call_index, authored_call in enumerate(authored_calls):
            if not isinstance(authored_call, dict):
                raise ValueError(f"case {case_id}.expected.calls[{call_index}] must be an object")
            name = authored_call.get("event")
            command = authored_call.get("command")
            if not isinstance(name, str):
                raise ValueError(f"case {case_id}.expected.calls[{call_index}].event must be text")
            if not isinstance(command, list) or not all(isinstance(arg, str) for arg in command):
                raise ValueError(f"case {case_id}.expected.calls[{call_index}].command must be an array of strings")
            if name not in cli_calls:
                raise ValueError(f"case {case_id} expects unknown or policy-only CLI call {name!r}")
            if not _matches_command_template(cli_calls[name]["cmd"], command):
                raise ValueError(
                    f"case {case_id} CLI command for {name!r} differs from the configured manifest command"
                )
            normalized_call = {"event": name, "command": command}
            if "exit_code" in authored_call:
                exit_code = authored_call["exit_code"]
                if not isinstance(exit_code, int):
                    raise ValueError(f"case {case_id}.expected.calls[{call_index}].exit_code must be an integer")
                normalized_call["exit_code"] = exit_code
            if "issue" in authored_call:
                issue = authored_call["issue"]
                if not isinstance(issue, str):
                    raise ValueError(f"case {case_id}.expected.calls[{call_index}].issue must be text")
                normalized_call["issue"] = issue
            expected_calls.append(normalized_call)
            covered_calls.add(name)
        seen_ids.add(case_id)
        entry = entries[entry_id]
        normalized_cases.append({
            "id": case_id,
            "input": {
                "provider": provider,
                "provider_id": entry["provider"],
                "entry": entry,
                "hook_input": _replace_version(hook_input, version),
                "agent_ledger": authored.get("agent_ledger"),
                "project_files": project_files,
                "environment": environment,
            },
            "predicate": _calls_predicate(expected_calls),
        })
    missing_calls = sorted(set(cli_calls) - covered_calls)
    if missing_calls:
        raise ValueError(f"dataset omits configured hook CLI calls: {missing_calls}")
    return {"version": 1, "kind": "custom", "cases": normalized_cases}


def _replace_version(value: Any, version: str) -> Any:
    """Expand the provider plugin version in authored hook input strings."""
    if isinstance(value, str):
        return value.replace("{version}", version)
    if isinstance(value, list):
        return [_replace_version(item, version) for item in value]
    if isinstance(value, dict):
        return {key: _replace_version(item, version) for key, item in value.items()}
    return value


def dataset_inventory(source: Any) -> dict[str, int]:
    """Return authored case, manifest-entry, and CLI-call coverage counts.

    ``read_dataset`` performs the completeness validation; counts here are derived
    from the same manifests and authored dataset that Open Contracts executes.
    """
    bundle = read_dataset(source)
    provider = source["provider"]
    entries = hook_entries(read_json(HOOK_MANIFESTS[provider]), provider)
    cli_calls = _call_definitions(read_json(CLI_MANIFEST))
    covered_entries = {
        case["input"]["entry"]["id"] for case in bundle["cases"]
        if case["input"]["entry"]["id"] in entries
    }
    covered_calls = {
        call["event"]
        for case in source["cases"]
        for call in case.get("expected", {}).get("calls", [])
    }
    return {
        "cases": len(bundle["cases"]),
        "manifest_entries": len(covered_entries),
        "manifest_entry_total": len(entries),
        "cli_calls": len(covered_calls),
        "cli_call_total": len(cli_calls),
    }
