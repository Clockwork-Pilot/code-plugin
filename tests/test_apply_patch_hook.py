"""Codex apply_patch hooks share Edit/Write protections and ledger handling."""

import io
import json
from pathlib import Path

import pytest

from hooks import handler_apply_patch


def test_codex_hooks_register_apply_patch_pre_and_post():
    config_path = Path(__file__).parents[1] / "plugin" / "hooks" / "hooks.codex.json"
    hooks = json.loads(config_path.read_text())["hooks"]

    for phase in ("PreToolUse", "PostToolUse"):
        matches = [entry for entry in hooks[phase] if entry["matcher"] == "apply_patch"]
        assert len(matches) == 1
        assert "handler_apply_patch" in matches[0]["hooks"][0]["command"]


class Tracker:
    def __init__(self):
        self.changes = []

    def record_file_change(self, path, is_creation=None):
        self.changes.append((path, is_creation))


def _run(monkeypatch, phase, patch, agent_id="agent-1", tool_input=None):
    tracker = Tracker()
    stamps = []
    monkeypatch.setattr(handler_apply_patch, "tracker_for_hook", lambda _agent: tracker)
    monkeypatch.setattr(handler_apply_patch, "stamp_agent_live",
                        lambda agent, _tracker: stamps.append(agent))
    monkeypatch.setattr(handler_apply_patch, "is_edit_blocked_by_unverified_constraints", lambda _p: False)
    monkeypatch.setattr(handler_apply_patch, "is_knowledge_file", lambda _p: False)
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({
        "hook_event_name": phase, "agent_id": agent_id,
        "tool_name": "apply_patch", "tool_input": tool_input or {"command": patch},
    })))
    result = handler_apply_patch.main()
    return tracker, stamps, result


def test_codex_patch_command_payload_tracks_multiple_operation_kinds(monkeypatch):
    patch = """*** Begin Patch
*** Add File: new.py
+x = 1
*** Update File: old.py
@@
-x = 1
+x = 2
*** Move to: moved.py
*** Delete File: gone.py
*** End Patch"""
    tracker, stamps, result = _run(monkeypatch, "PreToolUse", patch)
    assert result == 0
    assert tracker.changes == [
        ("new.py", True), ("old.py", False),
        ("moved.py", True), ("gone.py", False),
    ]
    assert stamps == ["agent-1"]


@pytest.mark.parametrize("call_path", ["direct", "code_mode_nested"])
def test_apply_patch_tool_inputs_track_each_file_once(monkeypatch, call_path):
    """Both call paths use the canonical apply_patch command payload."""
    patch = f"*** Begin Patch\n*** Add File: {call_path}.py\n+x\n*** End Patch"
    tracker, stamps, result = _run(
        monkeypatch, "PreToolUse", patch, tool_input={"command": patch})

    assert result == 0
    assert tracker.changes == [(f"{call_path}.py", True)]
    assert stamps == ["agent-1"]


def test_post_and_failure_after_preflight_do_not_double_count(monkeypatch):
    patch = "*** Begin Patch\n*** Add File: once.py\n+x\n*** End Patch"
    tracker, stamps, _ = _run(monkeypatch, "PreToolUse", patch)
    assert tracker.changes == [("once.py", True)]

    for phase in ("PostToolUse", "PostToolUseFailure"):
        same_tracker, phase_stamps, _ = _run(monkeypatch, phase, patch)
        assert same_tracker.changes == []
        assert phase_stamps == ["agent-1"]


@pytest.mark.parametrize("blocked", ["protected.k.json", "unverified.py"])
def test_patch_preflight_blocks_any_protected_target_before_ledger(monkeypatch, blocked):
    tracker = Tracker()
    monkeypatch.setattr(handler_apply_patch, "tracker_for_hook", lambda _agent: tracker)
    monkeypatch.setattr(handler_apply_patch, "is_edit_blocked_by_unverified_constraints",
                        lambda path: path == "unverified.py")
    monkeypatch.setattr(handler_apply_patch, "is_knowledge_file",
                        lambda path: path == "protected.k.json")
    monkeypatch.setattr(handler_apply_patch, "send_error", lambda *_args: None)
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({
        "hook_event_name": "PreToolUse", "tool_input": {"command":
            f"*** Begin Patch\n*** Add File: ok.py\n+x\n*** Update File: {blocked}\n*** End Patch"},
    })))
    with pytest.raises(SystemExit) as exc:
        handler_apply_patch.main()
    assert exc.value.code == 2
    assert tracker.changes == []


def test_post_and_failure_phases_only_refresh_liveness(monkeypatch):
    for phase in ("PostToolUse", "PostToolUseFailure"):
        tracker, stamps, _ = _run(monkeypatch, phase, "*** Begin Patch\n*** Add File: a.py\n+x\n*** End Patch")
        assert tracker.changes == []
        assert stamps == ["agent-1"]


def test_real_hook_phase_updates_session_ledger_and_change_timestamp(monkeypatch, tmp_path):
    from src.ledger.ledger import PersistentLedgerTracker

    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setenv("CWPILOT_PROJECT_ROOT", str(project))
    monkeypatch.setenv("CHANGES_TRACKER_DIR", str(project / ".changes-tracker"))
    monkeypatch.setattr(handler_apply_patch, "tracker_for_hook", lambda _agent: PersistentLedgerTracker(
        path=project / ".changes-tracker" / "session_main.json"))
    target = project / "created.py"
    patch = f"*** Begin Patch\n*** Add File: {target}\n+x = 1\n*** End Patch"
    monkeypatch.setattr(handler_apply_patch, "is_edit_blocked_by_unverified_constraints", lambda _p: False)
    monkeypatch.setattr(handler_apply_patch, "is_knowledge_file", lambda _p: False)
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({
        "hook_event_name": "PreToolUse", "tool_name": "apply_patch",
        "tool_input": {"command": patch},
    })))

    handler_apply_patch.main()

    ledger = json.loads((project / ".changes-tracker" / "session_main.json").read_text())
    assert str(target) in ledger["file_stats"]["files_created"]
    assert ledger["last_file_change_at"]


def test_dispatcher_routes_known_agent_patch_to_agent_ledger(monkeypatch, tmp_path):
    from hooks import __main__ as dispatcher
    from src.ledger import agent_ledger, session_ledger

    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setenv("CWPILOT_PROJECT_ROOT", str(project))
    monkeypatch.setenv("CHANGES_TRACKER_DIR", str(project / ".changes-tracker"))
    session = session_ledger()
    session.record_agent_start("agent-1")

    target = project / "created_by_agent.py"
    patch = f"*** Begin Patch\n*** Add File: {target}\n+x = 1\n*** End Patch"
    monkeypatch.setattr("sys.argv", ["hooks", "handler_apply_patch"])
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({
        "hook_event_name": "PreToolUse", "tool_name": "apply_patch",
        "agent_id": "agent-1", "tool_input": {"command": patch},
    })))

    assert dispatcher.main() == 0
    agent_data = agent_ledger("agent-1").load()
    assert str(target) in agent_data["file_stats"]["files_created"]
    assert agent_data["last_file_change_at"]

    # Codex applies the patch after the successful PreToolUse hook returns.
    target.write_text("x = 1\n")
    assert target.read_text() == "x = 1\n"
    assert session.load()["file_stats"] == {"files_created": {}, "files_modified": {}}
