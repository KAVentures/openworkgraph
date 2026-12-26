from __future__ import annotations

"""The user's choice of full screen capture, stored in the local recorder config.

``screen_capture_mode`` is ``"off"`` (default) or ``"full"``: every monitor at
native resolution, on device only (see ``collector/screen_capture.py``).
Turning it on requires an explicit acknowledgement that everything visible on
screen, including other people's messages and personal content, will be
captured. The recorder hot-reloads this setting, so turning it off stops new
captures at the next poll. The never-record lists keep applying.
"""

from typing import Any

from collector.screen_capture import DEFAULT_MAX_GB, MIN_INTERVAL_SECONDS, MODES, max_bytes
from shared.capture_files import used_bytes
from shared.config_file import read_config, update_config
from shared.recording_limits import screens_allowed

from .capture_exclusions import _config_path, _read
from .organization_limits import MESSAGE

ACK_VERSION = "full-screen-capture-v1"
MAX_INTERVAL_SECONDS = 3600
MIN_GB, MAX_GB = 1, 1000


def ocr_available() -> bool:
    from collector.text_recognition import engine
    return bool(engine())


def _pictures():
    from .db import DATA_DIR
    return DATA_DIR / "screenshots"


def current() -> dict[str, Any]:
    cfg = _read(_config_path())
    mode = cfg.get("screen_capture_mode") if cfg.get("screen_capture_mode") in MODES else "off"
    allowed = screens_allowed()
    try:
        interval = float(cfg.get("screenshot_interval_seconds", 20))
    except (TypeError, ValueError):
        interval = 20.0
    return {
        "mode": mode if allowed else "off",
        "locked_by_organization": not allowed,
        "modes": list(MODES),
        "ocr_enabled": allowed and cfg.get("screen_text_ocr_enabled") is True,
        "ocr_available": ocr_available(),
        "interval_seconds": max(MIN_INTERVAL_SECONDS, min(interval, MAX_INTERVAL_SECONDS)),
        "max_gb": max_bytes(cfg) / 1e9,
        "default_max_gb": DEFAULT_MAX_GB,
        "used_bytes": used_bytes(_pictures()),
        "acknowledgement_version": ACK_VERSION,
        "acknowledged": cfg.get("screen_capture_ack_version") == ACK_VERSION,
        "captures": "every monitor at native resolution: on focus change, each click/scroll, after a pause in typing and on the interval",
        "stored": "local_only",
        "never_record_lists_apply": True,
        "never_record_masking": ("nothing is captured while a never-record window is focused; where the system "
                                 "lists window positions (macOS, Windows, X11) never-record windows elsewhere on "
                                 "screen are blacked out before saving and text recognition, and each capture "
                                 "records whether that was possible"),
        "applies_to": "new activity from now on",
    }


def update(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("expected an object")
    if (payload.get("mode") == "full" or payload.get("ocr_enabled") is True) and not screens_allowed():
        raise PermissionError(MESSAGE)

    def apply(cfg: dict[str, Any]) -> None:
        if "mode" in payload:
            mode = payload["mode"]
            if mode not in MODES:
                raise ValueError(f"mode must be one of {', '.join(MODES)}")
            if mode == "full":
                if payload.get("acknowledge") != ACK_VERSION:
                    raise PermissionError(
                        "Full screen capture records everything visible on every screen. "
                        f"Send acknowledge={ACK_VERSION!r} to confirm.")
                cfg["screen_capture_ack_version"] = ACK_VERSION
            cfg["screen_capture_mode"] = mode
        if "ocr_enabled" in payload:
            if not isinstance(payload["ocr_enabled"], bool):
                raise ValueError("ocr_enabled must be true or false")
            cfg["screen_text_ocr_enabled"] = payload["ocr_enabled"]
        if "interval_seconds" in payload:
            value = payload["interval_seconds"]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not (
                    MIN_INTERVAL_SECONDS <= value <= MAX_INTERVAL_SECONDS):
                raise ValueError(f"interval_seconds must be {MIN_INTERVAL_SECONDS:g}-{MAX_INTERVAL_SECONDS}")
            cfg["screenshot_interval_seconds"] = float(value)
        if "max_gb" in payload:
            value = payload["max_gb"]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not MIN_GB <= value <= MAX_GB:
                raise ValueError(f"max_gb must be {MIN_GB}-{MAX_GB}")
            cfg["screen_capture_max_gb"] = float(value)

    # Shared lock with every other config.json writer; refuses a damaged file.
    update_config(_config_path(), apply)
    return current()


def settle() -> None:
    if not screens_allowed() and read_config(_config_path()).get("screen_capture_mode") == "full":
        update({"mode": "off", "ocr_enabled": False})


__all__ = ["ACK_VERSION", "current", "settle", "update"]
