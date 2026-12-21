#!/usr/bin/env python3
"""Apply the Edit/Write guards and ledger tracking to Codex apply_patch."""

import json
import re
import sys
from pathlib import Path

from src.config import GUIDE_MESSAGE_UNVERIFIED_BLOCKING_CONSTRAINTS
from src.hook_cli_calls import stamp_agent_live
from src.session_activity import stamp_last_activity
from src.hook_logging import setup_logger
from src.ledger import tracker_for_hook
from hooks import is_knowledge_file, is_edit_blocked_by_unverified_constraints, send_error

logger = setup_logger("apply_patch")


def _patch_text(hook_input):
    """Codex sends the free-form patch in tool_input.command."""
    tool_input = hook_input.get("tool_input") or {}
    if isinstance(tool_input, dict):
        value = tool_input.get("command")
        return value if isinstance(value, str) else ""
    return ""


def _operations(patch):
    """Return (path, kind) operations from the apply_patch envelope."""
    result = []
    current = None
    for line in patch.splitlines():
        match = re.match(r"\*\*\* (Add|Update|Delete) File: (.+?)\s*$", line)
        if match:
            kind = {"Add": "add", "Update": "update", "Delete": "delete"}[match.group(1)]
            current = [match.group(2), kind]
            result.append(current)
        elif line.startswith("*** Move to: ") and current and current[1] == "update":
            result.append([line[len("*** Move to: "):].strip(), "add"])
        elif line.startswith("*** End Patch"):
            current = None
    return [(path, kind) for path, kind in result if path]


def _deny(path):
    if is_edit_blocked_by_unverified_constraints(path):
        return ("Cannot edit: one or more specs in this project contain unverified constraints.\n\n"
                "Unverified constraints must be removed or fixed before modifications are allowed.\n\n"
                + GUIDE_MESSAGE_UNVERIFIED_BLOCKING_CONSTRAINTS)
    if is_knowledge_file(path):
        return (f"Cannot edit knowledge document: {path}\n\nKnowledge documents should only be modified "
                "using patch_knowledge_document.py to ensure proper validation and automatic markdown rendering.")
    return None


def main():
    raw = sys.stdin.read()
    setup_logger(input_payload_size=len(raw.encode("utf-8")))
    hook_input = json.loads(raw) if raw else {}
    stamp_last_activity()
    phase = hook_input.get("hook_event_name", "")
    ops = _operations(_patch_text(hook_input))
    agent_id = hook_input.get("agent_id")
    tracker = tracker_for_hook(agent_id)

    # Preflight every target before recording any of them. A rejected multi-file
    # patch must not leave a partial ledger entry.
    if phase == "PreToolUse":
        for path, _kind in ops:
            message = _deny(path)
            if message:
                send_error(message, path)
                logger.error({"phase": phase, "status": "blocked", "file_path": path})
                sys.exit(2)
        for path, kind in ops:
            # A deletion affects its existing source path; a move records both
            # source and destination through the two parsed operations.
            tracker.record_file_change(path, is_creation=(kind == "add"))
        if ops:
            stamp_agent_live(agent_id, tracker)
    elif phase in ("PostToolUse", "PostToolUseFailure") and agent_id:
        stamp_agent_live(agent_id, tracker)

    logger.info({"phase": phase, "operations": ops,
                 "tool_name": hook_input.get("tool_name")})
    return 0


if __name__ == "__main__":
    sys.exit(main())
