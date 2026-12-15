from __future__ import annotations

"""Time ranges in which the user also deleted AI conversation records.

Kept separate from evidence tombstones: a range deletion only blocks re-import
of agent conversation messages and working detail when the user explicitly
chose to delete those too. Native AI-tool session files are never modified.
"""

import threading
from pathlib import Path
from typing import Any

from .evidence_deletion import (
    _coalesce, _parse, data_dir, normalize_range,
    _read_interval_state, _registry_writer, _write_interval_state,
)

_LOCK = threading.RLock()


def state_path() -> Path:
    return data_dir() / "agent_conversation_deletions.json"


def read_state(*, root: Path | None = None) -> dict[str, Any]:
    with _LOCK:
        path = state_path() if root is None else Path(root) / "agent_conversation_deletions.json"
        return _read_interval_state(path)


def add_tombstone(since: str, until: str) -> dict[str, Any]:
    normalized_since, normalized_until = normalize_range(since, until)
    with _LOCK:
        path = state_path()
        with _registry_writer(path):
            value = _read_interval_state(path)
            value["intervals"] = _coalesce([
                *value["intervals"], {"since": normalized_since, "until": normalized_until},
            ])
            return _write_interval_state(path, value)


def is_deleted(observed_at: Any, *, state: dict[str, Any] | None = None) -> bool:
    observed = _parse(str(observed_at or ""))
    if observed is None:
        return False
    for item in (state if state is not None else read_state())["intervals"]:
        start, end = _parse(item["since"]), _parse(item["until"])
        if start is not None and end is not None and start <= observed < end:
            return True
    return False


__all__ = ["add_tombstone", "is_deleted", "read_state", "state_path"]
