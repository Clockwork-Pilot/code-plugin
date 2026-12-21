"""The project denylist and the scoped implement_work gate are enforced per call."""

from hooks.handler_bash import should_block_subagent_command


PROJECT_POLICY = {
    "subagent_denied_commands": ["git"],
    "disable_work_advancing_in_subagent": True,
}


class TestScopedImplementWorkAdvanceGate:
    def test_implement_work_advance_is_blocked(self):
        result = should_block_subagent_command(
            "cwpilot play advance run_implement_work_abc123",
            agent_id="agent-1",
            denied=PROJECT_POLICY["subagent_denied_commands"],
            detected_run_id="run_implement_work_abc123",
            disable_work_advancing=PROJECT_POLICY["disable_work_advancing_in_subagent"],
        )
        assert result

    def test_other_playbook_advance_is_allowed(self):
        assert not should_block_subagent_command(
            "cwpilot play advance run_create_work_abc123",
            agent_id="agent-1",
            denied=PROJECT_POLICY["subagent_denied_commands"],
            detected_run_id="run_create_work_abc123",
            disable_work_advancing=PROJECT_POLICY["disable_work_advancing_in_subagent"],
        )

    def test_git_remains_denied(self):
        assert should_block_subagent_command(
            "git commit -m wip",
            agent_id="agent-1",
            denied=PROJECT_POLICY["subagent_denied_commands"],
            detected_run_id="run_implement_work_abc123",
            disable_work_advancing=PROJECT_POLICY["disable_work_advancing_in_subagent"],
        )


class TestTheFlagIsOptIn:
    def test_false_flag_leaves_implement_work_advance_unrestricted(self):
        assert not should_block_subagent_command(
            "cwpilot play advance run_implement_work_abc123",
            agent_id="agent-1",
            denied=["git"],
            detected_run_id="run_implement_work_abc123",
            disable_work_advancing=False,
        )

    def test_absent_flag_leaves_implement_work_advance_unrestricted(self):
        policy = {"subagent_denied_commands": ["git"]}
        assert not should_block_subagent_command(
            "cwpilot play advance run_implement_work_abc123",
            agent_id="agent-1",
            denied=policy["subagent_denied_commands"],
            detected_run_id="run_implement_work_abc123",
            disable_work_advancing=policy.get("disable_work_advancing_in_subagent") is True,
        )

    def test_orchestrator_is_never_gated(self):
        assert not should_block_subagent_command(
            "cwpilot play advance run_implement_work_abc123",
            agent_id=None,
            denied=PROJECT_POLICY["subagent_denied_commands"],
            detected_run_id="run_implement_work_abc123",
            disable_work_advancing=PROJECT_POLICY["disable_work_advancing_in_subagent"],
        )
