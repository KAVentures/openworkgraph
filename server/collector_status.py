from __future__ import annotations

"""What the latest collector heartbeat says about sensor visibility."""

from typing import Any

_FOREGROUND_TEXT = {"session_type": 16, "desktop": 16, "method": 32, "reason": 64, "screenshots": 16, "message": 300}


def _foreground(value: Any) -> dict[str, Any] | None:
    """Linux only: whether window titles and screenshots can be captured."""
    if not isinstance(value, dict) or type(value.get("available")) is not bool:
        return None
    state: dict[str, Any] = {"available": value["available"]}
    for key, limit in _FOREGROUND_TEXT.items():
        state[key] = str(value.get(key) or "")[:limit]
    return state


def sensor_state(status: dict[str, Any] | None) -> dict[str, Any]:
    """Missing OS permissions and away state; a blind sensor is not "recording"."""
    activity = (status or {}).get("activity")
    activity = activity if isinstance(activity, dict) else {}
    permissions = activity.get("permissions")
    permissions = permissions if isinstance(permissions, dict) else {}
    state: dict[str, Any] = {
        "missing_permissions": sorted(str(k) for k, v in permissions.items() if v is False),
        "away": bool(activity.get("away")),
    }
    foreground = _foreground(activity.get("foreground_capture"))
    if foreground is not None:
        state["foreground_capture"] = foreground
    return state
