"""Open Contracts evaluator that runs one installed provider hook per case."""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
from typing import Any


CONTRACT_ROOT = Path(__file__).resolve().parent
PLUGIN_ROOT = CONTRACT_ROOT.parent
SOURCE_ROOT = PLUGIN_ROOT / "plugin"
STUB_SOURCE = PLUGIN_ROOT / "cli_stubs"


def _json_or_text(value: str) -> Any:
    try:
        return json.loads(value) if value else ""
    except json.JSONDecodeError:
        return value


def _normalize_observation(value: Any, project: Path, stub_binary: Path) -> Any:
    """Replace checkout and scratch paths in hook output with stable tokens."""
    if isinstance(value, str):
        return (value.replace(str(SOURCE_ROOT), "{plugin_root}")
                .replace(str(project), "{project_root}")
                .replace(str(stub_binary), "{cwpilot_bin}"))
    if isinstance(value, list):
        return [_normalize_observation(item, project, stub_binary) for item in value]
    if isinstance(value, dict):
        return {
            key: _normalize_observation(item, project, stub_binary)
            for key, item in value.items()
        }
    return value


def _capture_stub(version_dir: Path, call_log: Path, fixture_dir: Path,
                  signature_mode: str = "valid",
                  hookrunner_mode: str = "missing") -> Path:
    """Install a local cwpilot recorder; it never forwards to a live executable."""
    version = _plugin_version()
    binary_dir = version_dir / f"v{version}"
    binary_dir.mkdir(parents=True, exist_ok=True)
    binary = binary_dir / "cwpilot"
    binary_path_literal = repr(str(binary))
    source = f'''#!{sys.executable}
import json, os, subprocess, sys
from pathlib import Path
argv = sys.argv[1:]
fixture_dir = Path(os.environ["CWPILOT_CONTRACT_FIXTURES"])
route = argv[:2]
script = event = None
if route == ["hook", "session-start"]:
    script, event = "call_on_session_start", "call_on_session_start"
elif route == ["hook", "stop"]:
    script, event = "call_on_stop_hook", "call_on_stop_hook"
elif route == ["hook", "activity"]:
    event = "post_activity_call_deferred"
elif route == ["play", "facts"]:
    tail = argv[2:]
    if "dispatched" in tail:
        script, event = "subagent_call_on_run_id_resolved", "subagent_call_on_run_id_resolved"
    elif "agent_finished" in tail:
        script, event = "subagent_call_on_run_finished", "subagent_call_on_run_finished"
    elif "agent_live" in tail:
        handler = os.environ.get("CWPILOT_CONTRACT_HANDLER", "")
        if handler == "handler_bash":
            event = "subagent_sync_call_on_bash"
        else:
            event = "subagent_sync_call_on_edit_write"
        script = event
if script is None:
    returncode, stdout, stderr = 0, "", ""
else:
    result = subprocess.run([str(fixture_dir / script), "--hook"],
                            capture_output=True, text=True, check=False)
    returncode, stdout, stderr = result.returncode, result.stdout, result.stderr
returncode = int(os.environ.get("CWPILOT_CONTRACT_CWPILOT_EXIT_CODE", str(returncode)))
if event:
    record = {{"event": event, "command": [{binary_path_literal}, *argv], "exit_code": returncode}}
    with open(os.environ["CWPILOT_CONTRACT_CALL_LOG"], "a", encoding="utf-8") as stream:
        stream.write(json.dumps(record) + "\\n")
sys.stdout.write(stdout)
sys.stderr.write(stderr)
raise SystemExit(returncode)
'''
    encoded_source = base64.b64encode(source.encode("utf-8")).decode("ascii")
    # The hook resolver expects a signed-binary-shaped trailer. A Python shebang
    # would parse those trailer bytes as source, so exec Python from a shell launcher.
    launcher = (
        "#!/bin/sh\n"
        f"exec {shlex.quote(sys.executable)} -c 'import base64; exec(base64.b64decode(\"{encoded_source}\"))' \"$@\"\n"
    )
    binary.write_text(launcher, encoding="utf-8")
    if signature_mode != "missing":
        with binary.open("ab") as stream:
            signature = b"contract-test-signature"
            stream.write(signature + len(signature).to_bytes(4, "big") + b"CWPSIG01")
    binary.chmod(0o755)
    if hookrunner_mode != "missing":
        hookrunner_dir = version_dir / f"hookrunner-v{version}"
        hookrunner_dir.mkdir(parents=True, exist_ok=True)
        hookrunner = hookrunner_dir / "hookrunner"
        hookrunner.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        hookrunner.chmod(0o755)
    return binary


def _plugin_version() -> str:
    for path in (SOURCE_ROOT / ".codex-plugin" / "plugin.json",
                 SOURCE_ROOT / ".claude-plugin" / "plugin.json"):
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("version"), str):
                return data["version"]
    raise ValueError("cannot resolve plugin version from provider manifests")


def _copy_cli_stubs(destination: Path) -> None:
    destination.mkdir(parents=True)
    for source in STUB_SOURCE.iterdir():
        if source.is_file() and source.name != "cli_stubs.log":
            target = destination / source.name
            shutil.copy2(source, target)
            target.chmod(0o755)
    (destination / "cli_stubs.log").write_text("", encoding="utf-8")


def _minimal_path(directory: Path) -> str:
    """Expose required shell tools and an isolated test signature verifier."""
    directory.mkdir()
    for name in ("sed", "head", "bash", "cat", "stat", "dirname", "basename", "date", "mkdir", "touch"):
        found = shutil.which(name)
        if found:
            (directory / name).symlink_to(found)
    verifier = directory / "openssl"
    verifier.write_text(
        "#!/bin/sh\nexit \"${CWPILOT_CONTRACT_OPENSSL_EXIT_CODE:-0}\"\n",
        encoding="utf-8",
    )
    verifier.chmod(0o755)
    return str(directory)


def _normalize_command(command: list[str], input_data: dict[str, Any],
                       scratch: Path, stub_binary: Path) -> list[str]:
    substitutions = {
        str(stub_binary): "{cwpilot_bin}",
        str(scratch / "versions" / "cwpilot"): "{cwpilot_bin}",
        str(scratch / "project"): "{project_root}",
        str(scratch / "plugin-data"): "{plugin_data}",
        str(SOURCE_ROOT): "{plugin_root}",
    }
    normalized = []
    for raw in command:
        value = raw
        for before, after in substitutions.items():
            value = value.replace(before, after)
        normalized.append(value)
    return normalized


def _seed_agent_ledger(project: Path, input_data: dict[str, Any]) -> None:
    """Seed only the explicit lifecycle fixtures requested by a dataset case."""
    hook_input = input_data.get("hook_input", {})
    fixture = input_data.get("agent_ledger") or hook_input.get("agent_ledger")
    if not isinstance(fixture, dict):
        return
    agent_id = fixture.get("agent_id")
    run_id = fixture.get("run_id")
    if not isinstance(agent_id, str) or not isinstance(run_id, str):
        raise ValueError("agent_ledger requires string agent_id and run_id")
    import datetime
    if str(SOURCE_ROOT) not in sys.path:
        sys.path.insert(0, str(SOURCE_ROOT))
    from src.ledger.ledger_read import agent_ledger_filename
    path = project / ".changes-tracker" / "agents" / agent_ledger_filename(agent_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "agent_id": agent_id,
        "detected_run_id": run_id,
        "running_agents": {agent_id: {"started_at": datetime.datetime.now(datetime.timezone.utc).isoformat()}},
        "file_stats": {"files_created": {}, "files_modified": {}},
    }), encoding="utf-8")
    session_fixture = input_data.get("session_ledger") or hook_input.get("session_ledger")
    if isinstance(session_fixture, dict):
        session_path = project / ".changes-tracker" / "session_main.json"
        session_path.parent.mkdir(parents=True, exist_ok=True)
        session_path.write_text(json.dumps({
            "running_agents": {agent_id: {"synced_at": "2000-01-01T00:00:00+00:00"}},
            "last_file_change_at": None,
        }), encoding="utf-8")


def _actual_calls(log_path: Path, input_data: dict[str, Any], scratch: Path,
                  stub_binary: Path, recorder_log: Path | None = None) -> list[dict[str, Any]]:
    calls = []
    if recorder_log is not None and recorder_log.is_file():
        for line in recorder_log.read_text(encoding="utf-8").splitlines():
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(item.get("event"), str) or not isinstance(item.get("command"), list):
                continue
            calls.append({
                "event": item["event"],
                "command": _normalize_command(item["command"], input_data, scratch, stub_binary),
                "exit_code": item.get("exit_code", 0),
            })
        if calls:
            return calls
    if not log_path.is_file():
        return calls
    for line in log_path.read_text(encoding="utf-8").splitlines():
        try:
            item = json.loads(line[line.index("{"):])
        except (ValueError, json.JSONDecodeError):
            continue
        event = item.get("hook_cli_call")
        command = item.get("command")
        if isinstance(event, dict):
            command = event.get("command")
            event = event.get("hook_cli_call")
        if not isinstance(event, str) or not isinstance(command, list):
            continue
        call = {
            "event": event,
            "command": _normalize_command(command, input_data, scratch, stub_binary),
        }
        if isinstance(item.get("exit_code"), int):
            call["exit_code"] = item["exit_code"]
        if isinstance(item.get("issue"), str):
            call["issue"] = item["issue"]
        calls.append(call)
    return calls


def evaluate(input_data: Any) -> dict[str, Any]:
    """Run the provider hook selected by a normalized Open Contracts case."""
    if not isinstance(input_data, dict):
        raise ValueError("hook evaluator input must be an object")
    entry = input_data.get("entry")
    provider = input_data.get("provider")
    hook_input = input_data.get("hook_input")
    if not isinstance(entry, dict) or not isinstance(provider, str) or not isinstance(hook_input, dict):
        raise ValueError("hook evaluator input needs provider, entry, and hook_input")
    handler = entry.get("handler")
    if not isinstance(handler, str):
        raise ValueError("manifest entry has no handler")

    with tempfile.TemporaryDirectory(prefix="plugin-contract-") as temporary:
        scratch = Path(temporary)
        project = scratch / "project"
        data_dir = scratch / "plugin-data"
        versions = scratch / "versions"
        fixtures = scratch / "cli-stubs"
        for directory in (project, data_dir):
            directory.mkdir()
        (project / "edit.txt").write_text("before\n", encoding="utf-8")
        project_files = input_data.get("project_files", {})
        if not isinstance(project_files, dict):
            raise ValueError("project_files must map relative paths to text")
        for relative_path, content in project_files.items():
            if not isinstance(relative_path, str) or not isinstance(content, str):
                raise ValueError("project_files must map relative paths to text")
            target = (project / relative_path).resolve()
            try:
                target.relative_to(project.resolve())
            except ValueError as exc:
                raise ValueError("project_files paths must stay inside the fixture project") from exc
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        _copy_cli_stubs(fixtures)
        call_log = scratch / "calls.jsonl"
        stub_binary = _capture_stub(
            versions, call_log, fixtures,
            signature_mode=(input_data.get("environment", {}).get(
                "CWPILOT_CONTRACT_SIGNATURE_MODE", "valid"
            )),
            hookrunner_mode=(input_data.get("environment", {}).get(
                "CWPILOT_CONTRACT_HOOKRUNNER_MODE", "missing"
            )),
        )
        if input_data.get("environment", {}).get("CWPILOT_CONTRACT_CWPILOT_MODE") == "missing":
            stub_binary.unlink()
        elif input_data.get("environment", {}).get("CWPILOT_CONTRACT_CWPILOT_MODE") == "nonexecutable":
            stub_binary.unlink()
            fallback_binary = versions / "cwpilot"
            fallback_binary.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            fallback_binary.chmod(0o644)
        path_dir = Path(_minimal_path(scratch / "path"))
        fixture_environment = input_data.get("environment", {})
        if fixture_environment.get("CWPILOT_CONTRACT_PATH_CWPILOT") == "1":
            (path_dir / "cwpilot").symlink_to(stub_binary)
        environment = os.environ.copy()
        environment.update({
            "CWPILOT_AGENT_PROVIDER": "codex" if provider == "codex" else "claude-code",
            "CWPILOT_PROJECT_ROOT": str(project),
            "CHANGES_TRACKER_DIR": str(project / ".changes-tracker"),
            "CWPILOT_PLUGIN_ROOT": str(SOURCE_ROOT),
            "CWPILOT_PLUGIN_DATA": str(data_dir),
            "CLAUDE_PROJECT_DIR": str(project),
            "CLAUDE_PLUGIN_ROOT": str(SOURCE_ROOT),
            "CLAUDE_PLUGIN_DATA": str(data_dir),
            "PLUGIN_ROOT": str(SOURCE_ROOT),
            "PLUGIN_DATA": str(data_dir),
            "CWPILOT_VERSIONS_DIR": str(versions),
            "CWPILOT_CONTRACT_CALL_LOG": str(call_log),
            "CWPILOT_CONTRACT_FIXTURES": str(fixtures),
            "CWPILOT_CONTRACT_HANDLER": handler,
            "CWPILOT_PYTHON": sys.executable,
            "CWPILOT_PLUGIN_LOG_FILE": str(scratch / "hooks.jsonl"),
            "CWPILOT_PLUGIN_DEV_LOG_PAYLOADS": "1",
            "PATH": str(path_dir),
        })
        if input_data.get("session_id"):
            environment["CWPILOT_CONTRACT_SESSION_ID"] = str(input_data["session_id"])
        # Freeze datetime only in the isolated hook subprocess. The provider dataset
        # records the literal timestamp sent to the cwpilot recorder, while the test
        # remains repeatable across runs.
        clock_dir = scratch / "python-clock"
        clock_dir.mkdir()
        (clock_dir / "sitecustomize.py").write_text(
            "import datetime as _datetime\n"
            "_real_datetime = _datetime.datetime\n"
            "class _ContractDateTime(_real_datetime):\n"
            "    @classmethod\n"
            "    def now(cls, tz=None):\n"
            "        fixed = _real_datetime(2026, 10, 31, 0, 0, 0, tzinfo=_datetime.timezone.utc)\n"
            "        return fixed.replace(tzinfo=None) if tz is None else fixed.astimezone(tz)\n"
            "_datetime.datetime = _ContractDateTime\n",
            encoding="utf-8",
        )
        current_pythonpath = environment.get("PYTHONPATH", "")
        environment["PYTHONPATH"] = os.pathsep.join(
            item for item in (str(clock_dir), str(CONTRACT_ROOT), current_pythonpath) if item
        )
        if hook_input.get("session_id"):
            session_env = "CODEX_SESSION_ID" if provider == "codex" else "CLAUDE_CODE_SESSION_ID"
            environment[session_env] = str(hook_input["session_id"])

        def expand(value: Any) -> Any:
            if isinstance(value, str):
                return (value.replace("{project_root}", str(project))
                        .replace("{plugin_data}", str(data_dir))
                        .replace("{plugin_root}", str(SOURCE_ROOT))
                        .replace("{cwpilot_bin}", str(stub_binary)))
            if isinstance(value, list):
                return [expand(item) for item in value]
            if isinstance(value, dict):
                return {key: expand(item) for key, item in value.items()}
            return value
        extra_environment = expand(input_data.get("environment", {}))
        if not isinstance(extra_environment, dict) or not all(
            isinstance(key, str) and isinstance(value, str)
            for key, value in extra_environment.items()
        ):
            raise ValueError("environment must map strings to strings")
        environment.update(extra_environment)
        hook_input = expand(hook_input)
        hook_input.pop("agent_ledger", None)
        hook_input.pop("session_ledger", None)
        payload = json.dumps(hook_input, ensure_ascii=False)
        _seed_agent_ledger(project, input_data)
        completed = subprocess.run(
            ["/bin/bash", str(SOURCE_ROOT / "dist" / "run-hook.sh"), handler],
            input=payload,
            text=True,
            capture_output=True,
            cwd=project,
            env=environment,
            timeout=30,
            check=False,
        )
        calls = _actual_calls(
            scratch / "hooks.jsonl", input_data, scratch, stub_binary, call_log
        )
        # Policy bindings are literal configuration data and do not spawn cwpilot.
        # Record the observed policy request from handler logs as a normalized event.
        return {
            "exit_code": completed.returncode,
            "stdout": _normalize_observation(
                _json_or_text(completed.stdout.strip()), project, stub_binary
            ),
            "stderr": _normalize_observation(completed.stderr.strip(), project, stub_binary),
            "calls": calls,
        }


if __name__ == "__main__":
    value = json.load(sys.stdin)
    print(json.dumps(evaluate(value), ensure_ascii=False))
