"""Per-session activity stamps and deferred cwpilot synchronization."""

import re
from datetime import datetime, timezone

from src.config import (AGENT_LIVE_STAMP_INTERVAL_SECONDS, LAST_ACTIVITY_AT,
                        LAST_ACTIVITY_SYNC_AT, current_session_id, hook_session_id)
from src.hook_cli_calls import invoke
from src.session_store import read_value, replace_value_if, write_value

_SAFE_SESSION_ID = re.compile(r"^[A-Za-z0-9._-]+$")


def _seconds_between(earlier: str, later: datetime) -> float | None:
    """Seconds from a stored ISO stamp to ``later``; None when the stamp is unparseable."""
    try:
        parsed = datetime.fromisoformat(earlier.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return (later - parsed).total_seconds()


def _claim_activity_sync(session_id: str, value: str, now: datetime) -> bool:
    """Claim this session's deferred-sync slot; True when the caller may spawn cwpilot.

    `cwpilot hook activity` loads, patches and commits the whole graph, so running it after
    every tool call produced a write every couple of seconds and constant document
    conflicts. The slot is claimed BEFORE the subprocess runs, and atomically
    (replace_value_if), so overlapping hooks cannot both sync. Any store failure skips the
    sync: a late heartbeat is tolerated (the stale threshold spans several intervals), extra
    write pressure during contention is not.
    """
    try:
        last = read_value(session_id, LAST_ACTIVITY_SYNC_AT)
        if last is None:
            write_value(session_id, LAST_ACTIVITY_SYNC_AT, value)
            return True
        age = _seconds_between(last, now)
        if age is not None and 0 <= age < AGENT_LIVE_STAMP_INTERVAL_SECONDS:
            return False
        return replace_value_if(session_id, LAST_ACTIVITY_SYNC_AT, last, value)
    except OSError:
        return False


def stamp_last_activity(*, now: datetime | None = None) -> str | None:
    """Store and defer-sync a timestamp for the current session only.

    Codex supplies its session id in the hook payload instead of exporting it in the
    hook process environment, so fall back to that payload when the environment has no
    session id.
    """
    session_id = current_session_id() or hook_session_id()
    if not session_id or not _SAFE_SESSION_ID.fullmatch(session_id):
        return None

    timestamp = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    value = timestamp.isoformat(timespec="microseconds").replace("+00:00", "Z")
    try:
        write_value(session_id, LAST_ACTIVITY_AT, value)
    except OSError:
        # Activity is observational and must never block a tool when storage is absent.
        return None
    if not _claim_activity_sync(session_id, value, timestamp):
        return value
    try:
        invoke("post_activity_call_deferred", extra={"timestamp": value})
    except Exception:  # pylint: disable=broad-except
        # Tool activity must stay non-blocking if cwpilot is unavailable or rejects sync.
        pass
    return value
