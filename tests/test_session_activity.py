import json
import os
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from src import config, hook_cli_calls, session_activity
from src.config import HOOK_CLI_EVENTS


class _MemoryStore:
    """In-memory stand-in for session_store, recording every write."""

    def __init__(self, fail=False):
        self.entries = {}
        self.writes = []
        self.fail = fail

    def read_value(self, session_id, key):
        if self.fail:
            raise OSError("store unreadable")
        return self.entries.get((session_id, key))

    def write_value(self, session_id, key, value):
        self.writes.append((session_id, key, value))
        self.entries[(session_id, key)] = value

    def replace_value_if(self, session_id, key, expected, value):
        if self.entries.get((session_id, key)) != expected:
            return False
        self.write_value(session_id, key, value)
        return True

    def patches(self):
        return (
            patch.object(session_activity, "read_value", side_effect=self.read_value),
            patch.object(session_activity, "write_value", side_effect=self.write_value),
            patch.object(session_activity, "replace_value_if", side_effect=self.replace_value_if),
        )


def _stamp(store, now, calls, session="current-session"):
    read, write, replace = store.patches()
    with (
        patch.object(session_activity, "current_session_id", return_value=session),
        patch.object(session_activity, "hook_session_id", return_value=None),
        read, write, replace,
        patch.object(session_activity, "invoke", side_effect=lambda *a, **k: calls.append((a, k))),
    ):
        return session_activity.stamp_last_activity(now=now)


def test_activity_sync_is_throttled_to_once_per_interval():
    store, calls = _MemoryStore(), []
    start = datetime(2026, 10, 7, 12, 0, tzinfo=timezone.utc)

    _stamp(store, start, calls)
    _stamp(store, start + timedelta(seconds=5), calls)
    _stamp(store, start + timedelta(seconds=59), calls)
    assert len(calls) == 1

    _stamp(store, start + timedelta(seconds=60), calls)
    assert len(calls) == 2
    _stamp(store, start + timedelta(seconds=61), calls)
    assert len(calls) == 2


def test_throttled_calls_still_write_last_activity_every_time():
    store, calls = _MemoryStore(), []
    start = datetime(2026, 10, 7, 12, 0, tzinfo=timezone.utc)

    values = [_stamp(store, start + timedelta(seconds=i), calls) for i in (0, 1, 2)]

    activity_writes = [w for w in store.writes if w[1] == session_activity.LAST_ACTIVITY_AT]
    assert [w[2] for w in activity_writes] == values
    assert len(calls) == 1


def test_activity_sync_throttle_is_per_session():
    store, calls = _MemoryStore(), []
    now = datetime(2026, 10, 7, 12, 0, tzinfo=timezone.utc)

    _stamp(store, now, calls, session="session-a")
    _stamp(store, now, calls, session="session-b")
    assert len(calls) == 2


def test_unreadable_store_skips_the_cwpilot_sync():
    store, calls = _MemoryStore(fail=True), []
    now = datetime(2026, 10, 7, 12, 0, tzinfo=timezone.utc)

    assert _stamp(store, now, calls) is not None
    assert calls == []


def test_lost_claim_skips_the_cwpilot_sync():
    """Another hook claimed the slot between our read and replace: we must not sync."""
    store, calls = _MemoryStore(), []
    start = datetime(2026, 10, 7, 12, 0, tzinfo=timezone.utc)
    _stamp(store, start, calls)
    calls.clear()

    store.replace_value_if = lambda *args: False
    _stamp(store, start + timedelta(seconds=120), calls)
    assert calls == []


def test_unparseable_stored_sync_time_is_treated_as_due():
    store, calls = _MemoryStore(), []
    store.entries[("current-session", session_activity.LAST_ACTIVITY_SYNC_AT)] = "garbage"
    _stamp(store, datetime(2026, 10, 7, 12, 0, tzinfo=timezone.utc), calls)
    assert len(calls) == 1


def test_activity_stamp_writes_and_syncs_only_the_current_session():
    writes = []
    calls = []
    now = datetime(2026, 10, 7, 12, 0, tzinfo=timezone.utc)

    with (
        patch.object(session_activity, "current_session_id", return_value="current-session"),
        patch.object(session_activity, "hook_session_id", return_value=None),
        patch.object(session_activity, "read_value", return_value=None),
        patch.object(session_activity, "write_value", side_effect=lambda *args: writes.append(args)),
        patch.object(session_activity, "invoke", side_effect=lambda *args, **kwargs: calls.append((args, kwargs))),
    ):
        timestamp = session_activity.stamp_last_activity(now=now)

    assert timestamp == "2026-10-07T12:00:00.000000Z"
    assert writes == [
        ("current-session", session_activity.LAST_ACTIVITY_AT, timestamp),
        ("current-session", session_activity.LAST_ACTIVITY_SYNC_AT, timestamp),
    ]
    assert calls == [(
        ("post_activity_call_deferred",),
        {"extra": {"timestamp": timestamp}},
    )]


def test_activity_stamp_without_current_session_is_a_noop():
    writes = []
    calls = []
    with (
        patch.object(session_activity, "current_session_id", return_value=None),
        patch.object(session_activity, "hook_session_id", return_value=None),
        patch.object(session_activity, "write_value", side_effect=lambda *args: writes.append(args)),
        patch.object(session_activity, "invoke", side_effect=lambda *args, **kwargs: calls.append((args, kwargs))),
    ):
        assert session_activity.stamp_last_activity() is None
    assert writes == []
    assert calls == []


def test_activity_stamp_uses_codex_hook_payload_session_id():
    writes = []
    calls = []
    now = datetime(2026, 10, 30, 12, 0, tzinfo=timezone.utc)

    with (
        patch.dict(os.environ, {"CWPILOT_AGENT_PROVIDER": "codex"}, clear=False),
        patch.dict(os.environ, {"CODEX_SESSION_ID": "", "CLAUDE_CODE_SESSION_ID": ""}, clear=False),
        patch.object(config, "_HOOK_INPUT", {"session_id": "codex-payload-session"}),
        patch.object(session_activity, "read_value", return_value=None),
        patch.object(session_activity, "write_value", side_effect=lambda *args: writes.append(args)),
        patch.object(session_activity, "invoke", side_effect=lambda *args, **kwargs: calls.append((args, kwargs))),
    ):
        timestamp = session_activity.stamp_last_activity(now=now)

    assert timestamp == "2026-10-30T12:00:00.000000Z"
    assert writes == [
        ("codex-payload-session", session_activity.LAST_ACTIVITY_AT, timestamp),
        ("codex-payload-session", session_activity.LAST_ACTIVITY_SYNC_AT, timestamp),
    ]
    assert calls == [(
        ("post_activity_call_deferred",),
        {"extra": {"timestamp": timestamp}},
    )]


def test_deferred_activity_binding_uses_timestamp_and_project_graph_path(tmp_path):
    plugin_root = Path(__file__).resolve().parents[1] / "plugin"
    config = json.loads((plugin_root / "cw-plugin-cli-hooks.json").read_text(encoding="utf-8"))
    calls = config["hook_cli_calls"]
    binding = calls["post_activity_call_deferred"]["cmd"]
    assert list(HOOK_CLI_EVENTS).count("post_activity_call_deferred") == 1
    assert binding == [
        "{cwpilot_bin}", "hook", "activity", "{timestamp}", "--doc",
        "{project_root}/executable_graph.k.json",
    ]

    timestamp = "2026-10-07T12:00:00.000000Z"
    with (
        patch.object(hook_cli_calls, "HOOK_CLI_CALLS", {
            "post_activity_call_deferred": {"cmd": binding, "timeout": 5},
        }),
        patch.object(hook_cli_calls, "HOOK_CLI_ENV", {}),
        patch.object(hook_cli_calls, "PLUGIN_ROOT", tmp_path / "plugin"),
        patch.object(hook_cli_calls, "PROJECT_ROOT", tmp_path / "project"),
        patch.object(hook_cli_calls.binary_resolver, "find_cwpilot", return_value="/versions/v1/cwpilot"),
        patch.object(hook_cli_calls.subprocess, "run") as run,
    ):
        run.return_value = subprocess.CompletedProcess([], 0, "", "")
        assert hook_cli_calls.invoke(
            "post_activity_call_deferred", extra={"timestamp": timestamp},
        )
    assert run.call_args.args[0] == [
        "/versions/v1/cwpilot", "hook", "activity", timestamp, "--doc",
        str(tmp_path / "project" / "executable_graph.k.json"),
    ]
