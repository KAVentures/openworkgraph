from __future__ import annotations

import json
import os
import threading
from collections import deque
from datetime import datetime, timezone
from typing import Any

_LOCK = threading.RLock()
_ENABLED = False
_LOADED = False
_REVISION = 0
# AI access is OFF until the person explicitly turns it on, independently of
# whether they authorized capture. Explicit choices are remembered across
# restarts, and the optional reset-on-restart privacy setting still forces
# access OFF for that launch.
_RESET_ON_RESTART = False
_ACTIVITY: deque[dict[str, Any]] = deque(maxlen=200)
_STATE_FILE = "ai_access.json"


def _state_path():
    from .local_auth import auth_dir

    return auth_dir() / _STATE_FILE


def parse_switches(raw: str | bytes) -> dict[str, bool]:
    """Accept unambiguous boolean choices only, including on upgrade."""
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate AI access setting")
        return result

    data = json.loads(raw, object_pairs_hook=unique)
    reset = "reset_on_restart"
    if (not isinstance(data, dict) or not data or set(data) - {"enabled", reset}
            or any(type(value) is not bool for value in data.values())):
        raise ValueError("Invalid AI access setting")
    return data


def _load_unlocked() -> None:
    global _ENABLED, _LOADED, _RESET_ON_RESTART
    if _LOADED:
        return
    _LOADED = True
    _ENABLED = _RESET_ON_RESTART = False
    try:
        value = parse_switches(_state_path().read_bytes())
    except (OSError, ValueError, RecursionError):
        return
    _RESET_ON_RESTART = value.get("reset_on_restart", False)
    _ENABLED = value.get("enabled", False) and not _RESET_ON_RESTART


def _save_unlocked() -> None:
    path = _state_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"enabled": bool(_ENABLED), "reset_on_restart": bool(_RESET_ON_RESTART)}), encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except Exception:
            pass
        os.replace(tmp, path)
    except Exception:
        # Fail safe: the in-memory switch still works; it just will not be
        # remembered. Nothing is ever turned ON by a failed write.
        pass


def ai_access_enabled() -> bool:
    with _LOCK:
        _load_unlocked()
        return bool(_ENABLED)


def ai_access_snapshot() -> tuple[bool, int]:
    """Capture the global switch and its in-process transition revision."""
    with _LOCK:
        _load_unlocked()
        return bool(_ENABLED), _REVISION


def set_ai_access(enabled: bool) -> bool:
    """Turn AI access on or off. Remembered across restarts unless reset_on_restart is set."""
    global _ENABLED, _REVISION
    with _LOCK:
        _load_unlocked()
        if _ENABLED != bool(enabled):
            _REVISION += 1
        _ENABLED = bool(enabled)
        _save_unlocked()
        return _ENABLED


def resets_on_restart() -> bool:
    with _LOCK:
        _load_unlocked()
        return bool(_RESET_ON_RESTART)


def set_reset_on_restart(value: bool) -> bool:
    global _RESET_ON_RESTART
    with _LOCK:
        _load_unlocked()
        _RESET_ON_RESTART = bool(value)
        _save_unlocked()
        return _RESET_ON_RESTART


def record_mcp_activity(entry: dict[str, Any]) -> dict[str, Any]:
    safe = {
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "tool": str(entry.get("tool") or "unknown")[:120],
        "status": str(entry.get("status") or "ok")[:32],
        "rows": max(0, int(entry.get("rows") or 0)),
        "bytes": max(0, int(entry.get("bytes") or 0)),
        "range_start": str(entry.get("range_start") or "")[:80],
        "range_end": str(entry.get("range_end") or "")[:80],
        "client": str(entry.get("client") or "")[:40],
        # Search terms/arguments are intentionally not logged by default.
    }
    with _LOCK:
        _ACTIVITY.appendleft(safe)
    return safe


def recent_mcp_activity(limit: int = 50) -> list[dict[str, Any]]:
    n = max(1, min(int(limit), 200))
    with _LOCK:
        return list(_ACTIVITY)[:n]


def reset_for_tests() -> None:
    global _ENABLED, _LOADED, _RESET_ON_RESTART, _REVISION
    with _LOCK:
        _REVISION += 1
        _ENABLED = False
        _RESET_ON_RESTART = False
        _LOADED = True
        _ACTIVITY.clear()
        try:
            _state_path().unlink(missing_ok=True)
        except Exception:
            pass
