#!/usr/bin/env python3
"""Single entrypoint for every hook handler: ``python3 -m hooks <handler_name>``.

Lives in the package it routes into, so there is one hooks entrypoint and no
router floating at the repo root. ``hooks/__init__.py`` stays pure utilities --
every handler imports it, and an entrypoint there would run on each of those
imports (and could not be reached by ``-m`` anyway, which always executes this
file).

Dispatches by handler name so the separate Nuitka flow ships one binary
instead of one per hook.

stdin/stdout/env are passed through untouched -- handlers read their payload from
stdin and configuration from the environment, not from argv, so argv here only
ever carries the dispatch key.
"""

import importlib
import io
import json
import sys

_HANDLERS = (
    "handler_bash",
    "handler_apply_patch",
    "handler_compaction",
    "handler_cwpilot_path",
    "handler_edit",
    "handler_post_change",
    "handler_session_start",
    "handler_stop",
    "handler_subagent_start",
    "handler_subagent_stop",
    "handler_write",
)

_HANDLER_MODULES = {handler: f"hooks.{handler}" for handler in _HANDLERS}

_HANDLER_EVENTS = {
    "handler_bash": "Bash",
    "handler_apply_patch": "apply_patch",
    "handler_compaction": "Compaction",
    "handler_cwpilot_path": "CwpilotPath",
    "handler_edit": "Edit",
    "handler_post_change": "PostChange",
    "handler_session_start": "SessionStart",
    "handler_stop": "Stop",
    "handler_subagent_start": "SubagentStart",
    "handler_subagent_stop": "SubagentStop",
    "handler_write": "Write",
}


def _prime_hook_context() -> tuple[dict, int]:
    """Make hook JSON available to config resolvers before handler import.

    Handlers still own parsing their stdin, so the original text is restored after the
    dispatcher registers the context. This matters because several handlers import the
    CLI seam at module load time, before their ``main()`` can inspect the payload. Return
    the raw byte count so logger setup can receive it as configuration.
    """
    input_data = sys.stdin.read()
    try:
        hook_input = json.loads(input_data) if input_data else {}
    except (TypeError, ValueError):
        hook_input = {}
    if not isinstance(hook_input, dict):
        hook_input = {}

    sys.stdin = io.StringIO(input_data)
    return hook_input, len(input_data.encode("utf-8"))

# The build explicitly includes every module in _HANDLER_MODULES. Import the selected
# handler and call main() directly, like cwpilot's compiled CLI dispatcher. Running a
# handler through runpy.run_module() asks Nuitka's loader for get_code(), which its
# compiled module loader does not provide.


def _running_binary():
    """Path of the compiled hookrunner executable this process was started from, or None
    when running from Python source (``python3 -m hooks``).

    Nuitka --onefile unpacks to a temp dir, so sys.executable would name the unsigned
    extracted copy; ``__compiled__.original_argv0`` is the file that was actually exec'd.
    """
    compiled = globals().get("__compiled__")
    if compiled is None and not getattr(sys, "frozen", False):
        return None
    return getattr(compiled, "original_argv0", None) or sys.argv[0]


def _verify_self() -> bool:
    """False when this binary does not match the signature embedded in it.

    run-hook.sh already checks before exec'ing, but it is a separate file; this makes the
    hookrunner refuse on its own when started any other way. An undecidable check (no
    openssl, unreadable file) passes, the same fail-soft rule as run-hook.sh. A tampered
    binary can of course skip this, so it complements the launcher check, not replaces it.
    """
    path = _running_binary()
    if path is None:
        return True
    from src import binary_integrity

    return binary_integrity.verify(
        path, warn=lambda message: print(f"hookrunner: {message}", file=sys.stderr)) is not False


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] not in _HANDLERS:
        known = ", ".join(_HANDLERS)
        print(f"usage: python3 -m hooks <handler_name>\nknown handlers: {known}",
              file=sys.stderr)
        return 64  # EX_USAGE

    if not _verify_self():
        print("hookrunner: embedded signature does not verify; refusing to run",
              file=sys.stderr)
        return 1

    handler = sys.argv[1]
    sys.argv = [handler] + sys.argv[2:]
    event = _HANDLER_EVENTS[handler]

    hook_input, input_payload_size = _prime_hook_context()

    # Set up logging before importing the handler. Some handlers import project-root
    # configuration at module load time; a missing root must remain a real error, but
    # it must not prevent the hook from recording why it failed.
    from src.hook_logging import setup_logger

    setup_logger(event, input_payload_size=input_payload_size).info({
        "phase": "hook_start",
        "handler": handler,
    })
    from src.config import set_hook_input
    set_hook_input(hook_input)
    try:
        module = importlib.import_module(_HANDLER_MODULES[handler])
        return module.main()
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else (1 if exc.code else 0)


if __name__ == "__main__":
    sys.exit(main())
