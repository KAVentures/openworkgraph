from __future__ import annotations

"""What the latest collector heartbeat says about sensor visibility."""

from datetime import datetime, timezone
from typing import Any

HEARTBEAT_MAX_AGE_SECONDS = 90  # same window as capture coverage (interaction_evidence)

_FOREGROUND_TEXT = {"session_type": 16, "desktop": 16, "method": 32, "reason": 64, "screenshots": 16, "message": 300}


def _foreground(value: Any) -> dict[str, Any] | None:
    """Linux only: whether window titles and screenshots can be captured."""
    if not isinstance(value, dict) or type(value.get("available")) is not bool:
        return None
    state: dict[str, Any] = {"available": value["available"]}
    for key, limit in _FOREGROUND_TEXT.items():
        state[key] = str(value.get(key) or "")[:limit]
    return state


def collector_heartbeat(status: dict[str, Any] | None, now: datetime | None = None) -> dict[str, Any]:
    """Whether the recorder reported recently.

    The last heartbeat stays in memory after a crash, so its age decides. A
    missing, unreadable, timezone-less or future time is not proof of life.
    """
    now = now or datetime.now(timezone.utc)
    try:
        seen = datetime.fromisoformat(str((status or {}).get("received_at") or "").replace("Z", "+00:00"))
        age = (now - seen).total_seconds() if seen.tzinfo else None
    except (TypeError, ValueError, OverflowError):
        age = None
    if age is None or age < 0:
        return {"collector_alive": False, "collector_heartbeat_age_seconds": None}
    return {"collector_alive": age <= HEARTBEAT_MAX_AGE_SECONDS, "collector_heartbeat_age_seconds": int(age)}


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
