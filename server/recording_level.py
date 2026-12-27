"""How much OpenWorkGraph records, as one choice of three, over the separate switches under Privacy.

A level only sets those switches, so each part can still be turned off by itself. Keeping the screen recorded and
listening all the time are never part of a level: each is its own choice.
"""
from __future__ import annotations

from threading import RLock
from typing import Any

from shared.recording_limits import allows
from shared.recording_limits import current as organization_limits

from . import captured_content, screen_capture_settings, work_text_capture
from .organization_limits import MESSAGE, describe

_ONE_AT_A_TIME = RLock()  # a level sets several switches: two choices at once would leave a mix of both
LEVELS = ("standard", "detailed", "everything")
ALWAYS_SECONDS, SOMETIMES_SECONDS = 2.0, 20.0
_NAMES = {"clipboard": "copied text", "window_text": "text from desktop apps", "screen_text": "text read from your screens",
          "work_text": "text from web pages"}
_NEW = {
    "detailed": ["The text in web pages (with the browser extension) and in desktop apps you choose, including what you type "
                 "there. Password fields are never read."],
    "everything": ["The text in web pages (with the browser extension) and in every desktop app, including what you type "
                   "there. Password fields are never read.",
                   "Pictures of all your screens while you work: when you switch windows, click, scroll or stop typing.",
                   "The text that can be read in those pictures.", "The text you copy."],
}
WARNING = ("Anything visible or typed can be saved, such as private messages, other people's information, or a password or key "
           "shown as readable text. Filters stop many of these, not all. I am allowed to record this.")


def _wanted(level: str) -> dict[str, bool]:
    """The parts of a level, without what the organization turned off."""
    limits = organization_limits()
    parts = {"work_text": level != "standard", "window_text": level != "standard", "every_app": level == "everything",
            "screens": level == "everything", "screen_text": level == "everything", "clipboard": level == "everything"}
    return {part: wanted and allows(limits, part) for part, wanted in parts.items()}


def _parts(policy: dict[str, Any], screens: dict[str, Any]) -> dict[str, bool]:
    return {"work_text": work_text_capture.get_policy()["capture_enabled"], "window_text": policy["window_text"]["enabled"],
            "every_app": policy["window_text"]["every_app"], "screens": screens["mode"] == "full",
            "screen_text": policy["screen_text"]["enabled"], "clipboard": policy["clipboard"]["enabled"]}


def current() -> dict[str, Any]:
    policy, screens = captured_content.get_policy(), screen_capture_settings.current()
    parts = _parts(policy, screens)
    counts = captured_content.counts()
    chosen = next((level for level in LEVELS if _wanted(level) == parts), "custom")
    return {
        "level": chosen, "parts": parts, "warning": WARNING, "saves": {"standard": [], **_NEW},
        "deletes": {level: [_NAMES[part] for part in _NAMES if parts[part] and not _wanted(level)[part]
                            and (part == "work_text" or counts.get(part))] for level in LEVELS},
        "organization": describe(),
        "always_screen": parts["screens"] and screens["interval_seconds"] <= ALWAYS_SECONDS,
        "always_sound": policy["sound"]["enabled"], "listen_to": policy["sound"]["listen_to"],
        "sound_warning": captured_content.ACKNOWLEDGEMENTS["sound"],
        "pictures": {key: screens[key] for key in ("used_bytes", "max_gb", "ocr_available")},
        "text_hours": max(policy[kind]["retention_hours"] for kind in ("window_text", "screen_text", "clipboard")),
        "apps_chosen": len(policy["window_text"]["apps"]),
    }


def choose(payload: Any) -> dict[str, Any]:
    """Change the level, whether the screen is always recorded, or both. More than now needs an acknowledgement."""
    if not isinstance(payload, dict) or not payload or set(payload) - {"level", "always_screen", "ai_may_read", "acknowledged"}:
        raise ValueError("Expected level, always_screen, ai_may_read or acknowledged")
    if any(not isinstance(payload[key], bool) for key in set(payload) - {"level"}):
        raise ValueError("Expected true or false")
    level, always = payload.get("level"), payload.get("always_screen")
    if level is not None and level not in LEVELS:
        raise ValueError("level must be " + ", ".join(LEVELS))
    if level and level != "standard" and LEVELS.index(level) > LEVELS.index(organization_limits()["recording_max_level"]):
        raise captured_content.Declined("organization", MESSAGE)
    agreed = payload.get("acknowledged") is True
    if not agreed and (level in {"detailed", "everything"} or always):
        raise captured_content.Declined("not_acknowledged", "Read and accept what will be saved first")
    with _ONE_AT_A_TIME:
        if level:
            _apply(level, payload.get("ai_may_read"))
        if always is not None:
            if always and screen_capture_settings.current()["mode"] != "full":
                raise captured_content.Declined("no_pictures", "Turn on pictures of your screens first")
            screen_capture_settings.update({"interval_seconds": ALWAYS_SECONDS if always else SOMETIMES_SECONDS})
        return current()


def _apply(level: str, ai_may_read: bool | None) -> None:
    wanted = _wanted(level)
    # The settings file first: when it is damaged this is refused before anything else has changed.
    screen_capture_settings.update({
        "mode": "full" if wanted["screens"] else "off", "ocr_enabled": wanted["screen_text"],
        **({"acknowledge": screen_capture_settings.ACK_VERSION} if wanted["screens"] else {"interval_seconds": SOMETIMES_SECONDS})})
    reading = {} if ai_may_read is None else {"ai_read_enabled": ai_may_read}
    captured_content.set_policy({
        kind: {"enabled": True, "acknowledged": True, **reading,
               **({"every_app": wanted["every_app"]} if kind == "window_text" else {})} if wanted[kind] else {"enabled": False}
        for kind in ("window_text", "screen_text", "clipboard")})
    work_text_capture.set_policy({"capture_enabled": wanted["work_text"], **(reading if wanted["work_text"] else {})})


__all__ = ["LEVELS", "choose", "current"]
