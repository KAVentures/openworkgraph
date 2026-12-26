"""Keeps this computer's recording choices within what the organization allows (``shared/recording_limits.py``).

The settings themselves are read through these limits, so a limit counts at once. ``settle`` also writes the lower
choice down: recording that was stopped by a limit does not start again by itself when the limit is lifted.
"""
from __future__ import annotations

from typing import Any

from shared.recording_limits import OPEN, allows, current

MESSAGE = "Your organization has turned this off"


def describe() -> dict[str, Any]:
    """What the person sees under Privacy."""
    limits = current()
    blocked = [part for part in ("work_text", "window_text", "every_app", "clipboard", "screens", "screen_text", "sound",
                                 "transcript") if not allows(limits, part)]
    return {"limited": limits != OPEN, "max_level": limits["recording_max_level"], "blocked": blocked,
            "max_days": limits["recording_max_days"]}


def settle() -> None:
    from . import captured_content, screen_capture_settings, work_text_capture
    if current() == OPEN:
        return
    captured_content.settle()
    work_text_capture.settle()
    screen_capture_settings.settle()


__all__ = ["MESSAGE", "describe", "settle"]
