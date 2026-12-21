"""The binding's scoped work-advance flag applies on the first Bash call."""

import io
import json

import pytest

from hooks import handler_bash


PROJECT_POLICY = {
    "subagent_denied_commands": ["git"],
    "disable_work_advancing_in_subagent": True,
}


def _run_pretooluse(monkeypatch, command, agent_id="agent-no-first-contact", policy=None):
    """Drive handler_bash.main() for a sub-agent command using the per-call policy seam."""
    policy = PROJECT_POLICY if policy is None else policy

    def _fetch(event, *args, **kwargs):
        return policy if event == "subagent_fetch_policy" else None

    monkeypatch.setattr(handler_bash, "invoke_and_get_payload", _fetch)
    monkeypatch.setattr(handler_bash, "invoke_throttled_sync", lambda *a, **k: None)
    monkeypatch.setattr(handler_bash, "invoke_hook_cli", lambda *a, **k: None)
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({
        "hook_event_name": "PreToolUse",
        "agent_id": agent_id,
        "tool_input": {"command": command},
    })))
    with pytest.raises(SystemExit) as exit_info:
        handler_bash.main()
    return exit_info.value.code


class TestPolicyIsFetchedPerBashCall:
    def test_implement_work_advance_is_blocked(self, monkeypatch):
        code = _run_pretooluse(
            monkeypatch, "cwpilot play advance run_implement_work_abc123")
        assert code == 2

    def test_other_playbook_advance_is_allowed(self, monkeypatch):
        code = _run_pretooluse(
            monkeypatch, "cwpilot play advance run_review_work_abc123")
        assert code == 0

    def test_git_is_still_blocked(self, monkeypatch):
        code = _run_pretooluse(monkeypatch, "git commit -m wip")
        assert code == 2

    @pytest.mark.parametrize("policy", [
        {"subagent_denied_commands": ["git"], "disable_work_advancing_in_subagent": False},
        {"subagent_denied_commands": ["git"]},
    ])
    def test_false_or_absent_flag_leaves_advance_unrestricted(self, monkeypatch, policy):
        code = _run_pretooluse(
            monkeypatch,
            "cwpilot play advance run_implement_work_abc123",
            policy=policy,
        )
        assert code == 0

    def test_the_orchestrator_is_never_gated(self, monkeypatch):
        code = _run_pretooluse(
            monkeypatch,
            "cwpilot play advance run_implement_work_abc123",
            agent_id=None,
        )
        assert code == 0

    def test_no_policy_is_persisted_anywhere(self, monkeypatch, _isolated_ledger_dir):
        """The policy is fetched per call and is never copied to a ledger."""
        _run_pretooluse(monkeypatch, "cwpilot play advance run_review_work_abc123")
        for path in _isolated_ledger_dir.rglob("*.json"):
            assert "denied_commands" not in path.read_text(), (
                f"{path.name} persisted policy; it must be fetched, never stored"
            )
