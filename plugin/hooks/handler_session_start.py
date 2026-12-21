#!/usr/bin/env python3
"""Handler for SessionStart event.

Injects whatever the configured CLI returns for session start, so a fresh session
lands on the frontier.

By-run file-change attribution used to happen here too (draining an ephemeral
FilesChangesTracker scratch and attributing it onto the active run's WorkNode
evidence).
"""

import sys
import json
import os
import shlex
from pathlib import Path
from typing import Optional

from src.config import LOG_ENVS
from src.hook_logging import redact_session_fields, setup_logger

logger = setup_logger("SessionStart", log_envs=LOG_ENVS, reset_log=True)

# Import the binary seam after logger creation; it resolves only the plugin root.
from src import binary_resolver  # noqa: E402

# Keep the CLI seams available for tests without resolving project-root configuration
# at handler import time. The real callables are loaded only when the handler runs.
invoke_and_get_payload = None
find_cwpilot = None

# The install command lives in binary_resolver so the cwpilot-path handler shares it.
_INSTALL_COMMAND_BASE = binary_resolver.INSTALL_COMMAND_BASE
_install_command = binary_resolver.install_command


def _hookrunner_install_command(version: str) -> str:
    """The one install.sh command for THIS plugin's whole cwpilot world (both binaries)."""
    return f"{_INSTALL_COMMAND_BASE} -s -- {shlex.quote(version)}"


def _whole_install_command(fallback_version: Optional[str]) -> str:
    return binary_resolver.whole_install_command(fallback_version)


def _cwpilot_version_from_path(cwpilot_path: str) -> Optional[str]:
    """The exact version a resolved cwpilot path is actually installed as, or None.

    Recovered from install.sh's own self-describing on-disk layout
    (``<CWPILOT_VERSIONS_DIR>/v<version>/cwpilot``, with a stable symlink pointing
    into it) rather than any ``cwpilot --version`` flag -- none is assumed to exist.
    None (not a versioned layout at all: a hand-built or system-packaged cwpilot,
    say) means there is nothing to look a trusted checksum up by; the caller fails
    soft exactly like every other undetermined case in this handler.
    """
    try:
        real = Path(cwpilot_path).resolve()
    except OSError:
        return None
    if real.name != "cwpilot" or not real.parent.name.startswith("v"):
        return None
    return real.parent.name[1:] or None


def _major_minor(version: str) -> Optional[str]:
    """The first two dotted components of ``version``, or None if it has fewer."""
    parts = version.split(".")
    if len(parts) < 2:
        return None
    return f"{parts[0]}.{parts[1]}"


def _plugin_required_cwpilot_minor() -> Optional[str]:
    """This plugin build's required cwpilot major.minor, or None if undetermined.

    Reuses hook_cli_calls.plugin_version() -- the same .claude-plugin/plugin.json
    read src.hook_cli_calls already treats as canonical for every agent provider
    (even under CWPILOT_AGENT_PROVIDER=codex) -- rather than a second read of the
    same file. The plugin's own version is major.minor-only by convention (no patch
    digit), but only the first two components are ever taken here regardless, so a
    stray third component cannot silently loosen the comparison below. Imported
    lazily, matching invoke_and_get_payload's own deferred import in main(): neither
    should resolve project-root configuration at handler import time.
    """
    from src.hook_cli_calls import plugin_version

    return _major_minor(plugin_version())


def _recommended_cwpilot_version(required_minor: Optional[str]) -> Optional[str]:
    """The version string to recommend installing -- correct for THIS plugin.

    The bare ``required_minor``: install.sh's own VERSION handling resolves a bare
    major.minor like "1.0" to that family's newest patch via the release list, so this
    is a concrete, installable recommendation that can never cross into a different
    major.minor. None (unknown requirement) installs whatever the installer calls latest.
    """
    return required_minor


def _cwpilot_api_compatible(installed_version: Optional[str],
                            required_minor: Optional[str]) -> Optional[bool]:
    """Whether ``installed_version``'s major.minor exactly matches ``required_minor``.

    None (not False) whenever either side is unknown -- an undetermined cwpilot
    version (a system-packaged or hand-built install with no v<version> layout) or
    an unreadable plugin.json must never be treated as a confirmed mismatch. Same
    "can't tell" contract: only a POSITIVE major.minor mismatch blocks anything.
    """
    if not installed_version or not required_minor:
        return None
    installed_minor = _major_minor(installed_version)
    if installed_minor is None:
        return None
    return installed_minor == required_minor


def emit_additional_context(event_name: str, text: str,
                            system_message: Optional[str] = None) -> None:
    """Print the hook JSON for ``event_name``.

    Two channels, two audiences:
      • ``hookSpecificOutput.additionalContext`` → injected into the AGENT's context
        (silent; the model acts on it).
      • ``systemMessage`` → rendered to the USER by Claude Code when the hook fires
        (the visible hint), independent of whether the model surfaces anything.
    """
    hook_output: dict = {"hookEventName": event_name}
    if text:
        hook_output["additionalContext"] = text
    out: dict = {"hookSpecificOutput": hook_output}
    if system_message:
        out["systemMessage"] = system_message
    json.dump(out, sys.stdout)
    sys.stdout.write("\n")


# SessionStart also fires when a session CONTINUES -- resumed, after /clear, after
# compaction -- and says which in the hook input's "source". The user already saw the
# hookrunner notice when that session began, and the agent's offer must not restart
# every time its context is wiped, so these sources get no hookrunner notice at all.
# Only these known repeats are suppressed: a host that sends no "source", or one this
# list has never heard of, is treated as a fresh start and still gets the notice.
_CONTINUATION_SOURCES = ("resume", "clear", "compact")


def _offer_marker() -> Path:
    """Remembers the plugin version the agent was last told to offer hookrunner for."""
    from src.config import PLUGIN_DATA

    return Path(PLUGIN_DATA) / "hookrunner-install-offered"


def _offer_already_made(version: str) -> bool:
    try:
        return _offer_marker().read_text(encoding="utf-8").strip() == version
    except OSError:
        return False


def _record_offer(version: str) -> None:
    try:
        marker = _offer_marker()
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(version, encoding="utf-8")
    except OSError as exc:
        logger.warning(f"could not record the hookrunner install offer: {exc}")


def _export_plugin_data_to_session() -> None:
    """Make the agent's Bash tool resolve the same plugin data dir the hooks use.

    Claude Code exports CLAUDE_PLUGIN_DATA to hook processes only. A `cwpilot check
    --stop-hook` run by the agent then fell back to another directory, wrote its
    results there, and the Stop hook kept reading a stale file. SessionStart may append
    exports to $CLAUDE_ENV_FILE, which Claude Code sources before each Bash command.
    Codex has no such file, so it is left alone.
    """
    if os.environ.get("CWPILOT_AGENT_PROVIDER") == "codex":
        return
    env_file = os.environ.get("CLAUDE_ENV_FILE")
    if not env_file:
        return
    try:
        from src.config import PLUGIN_DATA

        data = str(Path(PLUGIN_DATA).resolve())
        with open(env_file, "a", encoding="utf-8") as handle:
            handle.write(f"export CWPILOT_PLUGIN_DATA={shlex.quote(data)}\n")
    except Exception as exc:  # never let this break session start
        logger.warning(f"could not export CWPILOT_PLUGIN_DATA to the session: {exc}")


def main():
    global invoke_and_get_payload, find_cwpilot
    if invoke_and_get_payload is None:
        from src.hook_cli_calls import invoke_and_get_payload as configured_invoke

        invoke_and_get_payload = configured_invoke
    if find_cwpilot is None:
        from src.hook_cli_calls import find_cwpilot as configured_find_cwpilot

        find_cwpilot = configured_find_cwpilot

    input_data = sys.stdin.read()
    setup_logger(input_payload_size=len(input_data.encode("utf-8")))
    hook_input = json.loads(input_data) if input_data else {}

    log_entry = {
        "hook_input": redact_session_fields(hook_input),
    }

    logger.info(log_entry)

    _export_plugin_data_to_session()

    # Nothing is downloaded here. hookrunner is optional: dist/run-hook.sh falls back to
    # `python3 -m hooks` when it is not installed, and the mode line below says which
    # implementation is running. When it is missing, the user is told the one command that
    # installs it -- running a remote install script is theirs to approve, never done
    # silently from a hook.
    notices = []
    hookrunner_agent_notice = ""
    path = binary_resolver.find_hookrunner()
    if path is None:
        version = binary_resolver.plugin_version()
        logger.warning("hookrunner not installed; hooks run from Python source")
        if hook_input.get("source") in _CONTINUATION_SOURCES:
            logger.info(f"session continues ({hook_input.get('source')}); no hookrunner notice")
        elif version:
            install_command = _hookrunner_install_command(version)
            notices.append(
                "hookrunner: not installed, hooks run from Python source. Install with: "
                f"{install_command}"
            )
            # The user's line above is passive and shown at every fresh start. The
            # agent's offer interrupts, so it is made once per plugin version: a user
            # who declined is not asked again by every new session.
            if not _offer_already_made(version):
                _record_offer(version)
                hookrunner_agent_notice = (
                    "The plugin's hookrunner binary is not installed, so hooks run from "
                    "Python source (slower, but fully working). Once, early in this "
                    "session, offer the user to install it by running "
                    f"`{install_command}`; run it only if they agree, and do not ask again "
                    "this session either way."
                )
    else:
        logger.info(f"hookrunner resolved: {path}")
        if binary_resolver.verify_signature(Path(path)) is False:
            # run-hook.sh refuses to run a hookrunner that fails its signature and runs
            # the source instead, so this session is the fallback -- say why.
            logger.warning(f"hookrunner has no valid embedded signature: {path}")
            install_command = _whole_install_command(None)
            notices.append(
                "hookrunner: does not match its embedded signature, or has none. Not run; "
                f"hooks run from Python source. Reinstall with: {install_command}"
            )

    # This process knows its own mode: compiled runners expose either sys.frozen or
    # Nuitka's __compiled__ marker, while neither is set under the interpreter.
    # Reported for the hookrunner only -- cwpilot is a subprocess this hook shells out
    # to, while the hookrunner is the thing currently executing this line.
    if getattr(sys, "frozen", False) or "__compiled__" in globals():
        notices.append("using plugin binary.")
    else:
        notices.append("using python plugin.")
    # This hook records no session roots of its own. The configured CLI is handed both
    # roots as arguments (see cw-plugin-cli-hooks.json) and owns the per-session store it
    # shares with the rest of that project -- the store's layout is that project's
    # business, not this plugin's, and a second writer here only invited the two to
    # disagree. Inside a hook subprocess CLAUDE_PROJECT_DIR/CLAUDE_PLUGIN_ROOT are set by
    # the harness, so src.config resolves both without reading anything.
    #
    # Resolve cwpilot's path/version ONCE, before deciding whether to even call it --
    # reused below both to gate the call on API compatibility and (on a successful
    # call) to verify its checksum, so the two can never resolve a different binary
    # from each other. Calls the exact same seam the configured {cwpilot_bin} call
    # itself resolves through (src.hook_cli_calls.find_cwpilot), so the two can never
    # disagree about where cwpilot is.
    cwpilot_path = find_cwpilot()
    installed_version = _cwpilot_version_from_path(cwpilot_path) if cwpilot_path else None
    required_minor = _plugin_required_cwpilot_minor()
    api_compatible = _cwpilot_api_compatible(installed_version, required_minor)

    # agent_notice carries the actionable half of a notice into additionalContext, so
    # the MODEL, not just the user, knows to raise it. Told explicitly to say it once:
    # this fires on every SessionStart, and a binary left unfixed must not turn into
    # the model repeating the same advisory on every later turn of the same session.
    agent_notice = ""

    if api_compatible is False:
        # A CONFIRMED major.minor mismatch: never call an incompatible cwpilot. This
        # is the one case where the binary genuinely is present and IS the one that
        # would have run -- unlike 127 (nothing found) or a checksum mismatch
        # (present, possibly tampered), so the call is skipped outright rather than
        # made and then reported on.
        recommended_version = _recommended_cwpilot_version(required_minor)
        install_command = _whole_install_command(recommended_version)
        notices.append(
            f"cwpilot: installed version {installed_version} is not compatible with "
            f"this plugin (needs {required_minor}.x). Update with: {install_command}"
        )
        agent_notice = (
            f"The installed cwpilot ({installed_version}) is not API-compatible with "
            f"this plugin (needs {required_minor}.x). "
            "Do not run the installed incompatible cwpilot, whether by its path or "
            "as `cwpilot` on $PATH. Follow the cwpilot:getting-started skill."
        )
        session_start_payload: dict = {}
    elif cwpilot_path and binary_resolver.verify_signature(Path(cwpilot_path)) is False:
        # Verified BEFORE it runs, not after: a binary that fails its signature (or has
        # none stored) must never be executed by this plugin, and a check made after the
        # call would only report on something already run. Like the incompatible case,
        # the call is skipped outright.
        problem = binary_resolver.signature_problem(Path(cwpilot_path))
        reason = f" Missing: {problem}." if problem else ""
        logger.warning(f"cwpilot has no valid stored signature: {cwpilot_path}.{reason}")
        install_command = _whole_install_command(_recommended_cwpilot_version(required_minor))
        notices.append(
            f"cwpilot: binary does not match its stored signature, or has none. Not run."
            f"{reason} Update with: {install_command}"
        )
        agent_notice = (
            "The installed cwpilot binary does not match its stored signature, or has "
            "none, so the plugin did not run it. Do not run that cwpilot yourself. "
            "Follow the cwpilot:getting-started skill."
        )
        session_start_payload = {}
    else:
        # call_on_session_start's stdout, if a JSON object, may carry "additional_context"
        # (agent-facing) and/or "system_message" (user-facing) text to splice into this
        # SessionStart hook's own output below. See cli_stubs/call_on_session_start for the
        # documented payload shape; a stub that prints nothing/non-JSON degrades to {}.
        model = hook_input.get("model")
        if model is None:
            # Keep the seam compatible with minimal test/stub callables that only accept
            # the event name when the host supplied no model at all.
            session_start_result = invoke_and_get_payload("call_on_session_start")
        else:
            session_start_result = invoke_and_get_payload(
                "call_on_session_start", extra={"model": str(model)}
            )
        if isinstance(session_start_result, tuple) and len(session_start_result) == 2:
            session_start_payload, cwpilot_exit_code = session_start_result
        else:
            cwpilot_exit_code = getattr(session_start_result, "exit_code", None)
            if cwpilot_exit_code is None and isinstance(session_start_result, dict):
                cwpilot_exit_code = session_start_result.get("exit_code", 0)
            cwpilot_exit_code = cwpilot_exit_code or 0
            session_start_payload = session_start_result
        if not isinstance(session_start_payload, dict):
            session_start_payload = {}

        # The configured cwpilot call is the presence check. 127 means no executable was
        # found; 126 means one was found but could not be executed. Keep those actionable
        # notices distinct, while leaving every other CLI failure fail-soft as before.
        if cwpilot_exit_code == 127:
            # Pin the command to this plugin's own major.minor, so whichever notice
            # below gets read, the install can never land an incompatible family.
            install_version = _recommended_cwpilot_version(required_minor)
            install_command = _whole_install_command(install_version)
            notices.append(f"cwpilot: not installed. Install with: {install_command}")
            agent_notice = (
                "cwpilot is not installed. Follow the cwpilot:getting-started skill."
            )
        elif cwpilot_exit_code == 126:
            notices.append(
                "cwpilot: found but not executable. Check CWPILOT_BIN and execute permissions."
            )

    # The agent's Bash has no CLAUDE_PLUGIN_ROOT (the harness sets it for hook
    # subprocesses only), so the helper's location can only reach the agent from here.
    # The getting-started skill uses it when it cannot tell its own directory.
    helper_path = Path(binary_resolver.PLUGIN_ROOT) / "dist" / "cwpilot-path.sh"
    helper_notice = (
        "At the start of this session, load the cwpilot:getting-started skill and "
        f"follow it. Plugin setup helper: `{helper_path}`."
    )

    binaries_notice = " ".join(notices)

    # The configured CLI supplies project-specific context. Keep the plugin's helper
    # notices alongside it without adding plugin-owned steering.
    cli_context = session_start_payload.get("additional_context") or ""
    extra_context = " ".join(
        part for part in (helper_notice, agent_notice, hookrunner_agent_notice,
                          cli_context)
        if part
    )
    extra_system_message = session_start_payload.get("system_message") or ""

    emit_additional_context(
        "SessionStart",
        extra_context,
        # The binaries notice goes to the USER only: which binaries this session will
        # actually call (or that there are none) is an install fact they can act on,
        # and it is worthless context for the model.
        system_message=" ".join(
            part for part in (binaries_notice, extra_system_message) if part
        ),
    )

    sys.exit(0)


if __name__ == '__main__':
    main()
