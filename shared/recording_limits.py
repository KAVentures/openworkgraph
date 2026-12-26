"""What an organization lets its computers record. Limits only ever take away: none can turn recording on.

They come from the organization's sharing policy, which the connector saves here after each fetch, or from
``organization_recording_limits`` in config.json, which IT can manage without a Gateway. With both, the stricter
value counts. The last fetched limits stay in force while the Gateway cannot be reached and end when the computer
leaves the organization. Someone who controls the computer can get around them: this is a setting, not a lock.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from shared.config_file import replace_file
from shared.settings_path import INSTALL_ROOT, settings_path

FILE_NAME = "organization_recording_limits.json"
LEVELS = ("standard", "detailed", "everything")
MAX_DAYS = 30
OPEN: dict[str, Any] = {"recording_max_level": "everything", "recording_block_screens": False,
                        "recording_block_sound": False, "recording_max_days": 0}  # 0 days means no limit
STRICTEST: dict[str, Any] = {"recording_max_level": "standard", "recording_block_screens": True,
                             "recording_block_sound": True, "recording_max_days": 1}


def valid(key: str, value: Any) -> bool:
    if key == "recording_max_level":
        return value in LEVELS
    if key == "recording_max_days":
        return type(value) is int and 0 <= value <= MAX_DAYS
    return type(value) is bool


def normalize(value: Any) -> dict[str, Any]:
    """A setting that is there but not understood counts as the strictest one."""
    if value is None:
        return dict(OPEN)
    if not isinstance(value, dict):
        return dict(STRICTEST)
    return {key: OPEN[key] if key not in value else value[key] if valid(key, value[key]) else STRICTEST[key] for key in OPEN}


def strictest(*limits: dict[str, Any]) -> dict[str, Any]:
    days = [item["recording_max_days"] for item in limits if item["recording_max_days"]]
    return {"recording_max_level": min((item["recording_max_level"] for item in limits), key=LEVELS.index),
            "recording_block_screens": any(item["recording_block_screens"] for item in limits),
            "recording_block_sound": any(item["recording_block_sound"] for item in limits),
            "recording_max_days": min(days, default=0)}


def _path(folder: Path | None = None) -> Path:
    return Path(folder or os.getenv("WORKFLOW_OBSERVER_DATA") or INSTALL_ROOT / "data") / FILE_NAME


def save(folder: Path, policy: dict[str, Any]) -> None:
    """Called by the connector after it fetched the organization's policy."""
    path, text = _path(folder), json.dumps(normalize({key: policy[key] for key in OPEN if key in policy})) + "\n"
    try:
        if path.read_text(encoding="utf-8") == text:
            return
    except (OSError, ValueError):
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix="limits-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(text)
        replace_file(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def forget(folder: Path) -> None:
    _path(folder).unlink(missing_ok=True)


_READ: dict[str, tuple[Any, Any]] = {}


def _json(path: Path) -> Any:
    """The file's content, {} when there is none, or None when it cannot be read. Reads again only when it changed."""
    cached = _READ.get(str(path))
    try:
        info = path.stat()
        stamp = (info.st_ino, info.st_size, info.st_mtime_ns)
        if cached and cached[0] == stamp:
            return cached[1]
        found = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except OSError:  # Windows can refuse this for a moment: what was read last still counts
        return cached[1] if cached else None
    except ValueError:
        return None
    _READ[str(path)] = (stamp, found)
    return found


def current() -> dict[str, Any]:
    """The limits that count on this computer now."""
    config = _json(settings_path())
    config = config if isinstance(config, dict) else {}  # damaged settings already stop pictures (shared/config_file)
    limits = [normalize(config.get("organization_recording_limits"))]
    gateway = config.get("gateway")
    if isinstance(gateway, dict) and gateway.get("enabled"):
        saved = _json(_path())
        limits.append(dict(STRICTEST) if saved is None else normalize(saved))
    return strictest(*limits)


def allows(limits: dict[str, Any], part: str) -> bool:
    """Whether a part of recording may be on: see ``server/recording_level.py`` for the parts of each level."""
    if part in {"screens", "screen_text"} and limits["recording_block_screens"]:
        return False
    if part in {"sound", "transcript"}:
        return not limits["recording_block_sound"]
    needs = "detailed" if part in {"work_text", "window_text"} else "everything"
    return LEVELS.index(limits["recording_max_level"]) >= LEVELS.index(needs)


def screens_allowed() -> bool:
    return allows(current(), "screens")


__all__ = ["LEVELS", "MAX_DAYS", "OPEN", "STRICTEST", "allows", "current", "forget", "normalize", "save", "screens_allowed",
           "strictest", "valid"]
