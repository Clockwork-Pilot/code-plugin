"""Per-session key/value storage shared by plugin hook processes.

This mirrors the cwpilot session_store API without making the plugin depend on that
repository as a submodule. Session files are merged under an advisory lock and replaced
atomically so concurrent hooks do not erase each other's keys.
"""

from __future__ import annotations

import fcntl
import os
from pathlib import Path

__all__ = [
    "session_file_path",
    "read_entries",
    "read_value",
    "resolve_critical_keys",
    "write_entries",
    "write_value",
    "replace_value_if",
]


def session_file_path(session_id: str) -> Path:
    return Path(f"/tmp/.session-{session_id}")


def read_entries(session_id: str) -> dict[str, str]:
    if not session_id:
        return {}
    try:
        path = session_file_path(session_id)
        if not path.exists():
            return {}
        entries = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                entries[key] = value
        return entries
    except OSError:
        return {}


def read_value(session_id: str, key: str) -> str | None:
    return read_entries(session_id).get(key) if session_id else None


def resolve_critical_keys(session_id: str | None, *names: str) -> tuple[str | None, ...]:
    """Resolve environment overrides first, then values stored for this session."""
    return tuple(os.environ.get(name) or read_value(session_id or "", name) for name in names)


def write_entries(session_id: str, entries: dict[str, str]) -> None:
    if not session_id:
        return
    path = session_file_path(session_id)
    lock_path = Path(f"{path}.lock")
    with open(lock_path, "w", encoding="utf-8") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            merged = read_entries(session_id)
            merged.update(entries)
            temporary = path.with_suffix(f".tmp{os.getpid()}")
            temporary.write_text(
                "".join(f"{key}={value}\n" for key, value in merged.items()),
                encoding="utf-8",
            )
            os.replace(temporary, path)
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def write_value(session_id: str, key: str, value: str) -> None:
    write_entries(session_id, {key: value})


def replace_value_if(session_id: str, key: str, expected: str, value: str) -> bool:
    if not session_id:
        return False
    path = session_file_path(session_id)
    with open(f"{path}.lock", "w", encoding="utf-8") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            entries = read_entries(session_id)
            if entries.get(key) != expected:
                return False
            entries[key] = value
            temporary = path.with_suffix(f".tmp{os.getpid()}")
            temporary.write_text(
                "".join(f"{name}={entry}\n" for name, entry in entries.items()),
                encoding="utf-8",
            )
            os.replace(temporary, path)
            return True
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
