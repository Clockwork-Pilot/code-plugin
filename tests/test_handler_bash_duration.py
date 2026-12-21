"""Codex Bash hook events do not include duration_ms, so measure the Pre/Post pair."""

import io
import json

import pytest

from hooks import handler_bash
from src.ledger import PersistentLedgerTracker, ledger_write


@pytest.mark.parametrize("provider_duration,expected_duration", [(None, 42), (17, 17)])
def test_codex_bash_invocation_records_duration_when_post_event_omits_it(
    monkeypatch, tmp_path, provider_duration, expected_duration,
):
    monkeypatch.setattr("src.config.BASH_INVOCATION_RETENTION_SECONDS", 60 * 24 * 3600)
    ledger_path = tmp_path / "changes-tracker" / "session_main.json"
    monkeypatch.setattr(
        handler_bash,
        "session_ledger",
        lambda: PersistentLedgerTracker(path=ledger_path),
    )
    clock = {"now": "2026-10-21T10:00:00.000000+00:00"}
    monkeypatch.setattr(ledger_write, "_now_iso", lambda: clock["now"])

    for phase in ("PreToolUse", "PostToolUse"):
        if phase == "PostToolUse":
            clock["now"] = "2026-10-21T10:00:00.042000+00:00"
        event = {
            "hook_event_name": phase,
            "tool_name": "Bash",
            "tool_use_id": "call_codex_bash_1",
            "tool_input": {"command": "echo codex"},
        }
        if phase == "PostToolUse" and provider_duration is not None:
            event["duration_ms"] = provider_duration
        monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(event)))
        with pytest.raises(SystemExit) as result:
            handler_bash.main()
        assert result.value.code == 0

    ledger = json.loads(ledger_path.read_text())
    invocation = next(iter(ledger["bash_invocations"].values()))
    assert invocation["duration_ms"] == expected_duration
    assert isinstance(invocation["duration_ms"], (int, float))
    assert len(ledger["bash_invocations"]) == 1
    assert "bash_invocation_starts" not in ledger
