"""Settings an AI app may change for the person, on their request.

Turning something off happens at once. Turning something on, or anything that deletes saved work, opens the same
one-time question in the person's own browser as ``learning_access``: the app can ask, but not answer.
"""
from __future__ import annotations

import time
from typing import Any, Literal

from pydantic import BaseModel, Field, StrictBool

from . import learning_access as questions

Setting = Literal["recording", "screen_capture", "copied_text", "meeting_transcripts", "ai_access"]
NO_HOLDS_SECONDS = 60 * 60
_KINDS = {"copied_text": "clipboard", "meeting_transcripts": "transcript"}
_ON = {
    "recording": ("Start recording again?", "OpenWorkGraph records your work on this computer again, with the settings you chose."),
    "screen_capture": ("Turn on full screen capture?",
                       "Save pictures of every screen while you work: on each window switch, click and scroll, and at regular "
                       "times. They show everything visible, including private and other people's information. Windows on your "
                       "never-record list are hidden where OpenWorkGraph can find them. The pictures stay on this computer."),
    "copied_text": ("Save the text you copy?", ""),
    "meeting_transcripts": ("Allow meeting transcripts?", ""),
}
_OFF = {
    "copied_text": ("Stop saving copied text?", "Stop saving the text you copy, and delete all copied text saved so far."),
    "meeting_transcripts": ("Stop meeting transcripts?", "Stop saving transcripts, and delete all transcripts saved so far."),
}
_AI_NOTE = " This does not let AI apps read it. That is a separate choice, under Privacy."
_refused: dict[tuple[str, bool], float] = {}


class SettingChange(BaseModel):
    setting: Setting
    on: StrictBool
    client: str = Field(default="", max_length=80, pattern=r"^[a-zA-Z0-9_.-]*$")


def is_on(setting: str) -> bool:
    if setting == "recording":
        from shared.capture_control import read_state
        return read_state().get("state") == "recording"
    if setting == "screen_capture":
        from .screen_capture_settings import current
        return current()["mode"] == "full"
    if setting == "ai_access":
        from .ai_access import ai_access_enabled
        return ai_access_enabled()
    from .captured_content import get_policy
    return get_policy()[_KINDS[setting]]["enabled"]


def request_change(base_url: str, change: SettingChange) -> dict[str, Any]:
    from .connections import is_enabled, unscoped_blocked
    setting, on, client = change.setting, change.on, change.client
    if (client and not is_enabled(client, "mcp")) or (not client and unscoped_blocked()):
        return {"status": "app_switched_off"}
    if is_on(setting) == on:
        return {"status": "already_on" if on else "already_off"}
    if setting == "ai_access" and on:
        return {"status": "use_ask_to_learn_how_i_work"}
    if not on and setting not in _OFF:
        apply(setting, False)
        return {"status": "turned_off"}
    if time.monotonic() < _refused.get((setting, on), 0):
        return {"status": "the_person_said_no"}
    return questions.open_question(base_url, client, (setting, on))


def describe(setting: str, on: bool) -> dict[str, Any]:
    """What the page shows. ``changes`` is empty when the setting is already as asked."""
    title, text = (_ON if on else _OFF)[setting]
    if on and setting in _KINDS:
        from .captured_content import ACKNOWLEDGEMENTS, get_policy
        hours = get_policy()[_KINDS[setting]]["retention_hours"]
        text = ACKNOWLEDGEMENTS[_KINDS[setting]] + f" It is deleted after {hours} hours."
        if setting == "meeting_transcripts":
            text += " Each call still needs your own yes before anything is recorded."
        text += _AI_NOTE
    return {"title": title, "intro": "If you say yes, OpenWorkGraph will do this:",
            "changes": [] if is_on(setting) == on else [text], "yes": "Yes",
            "detail": "You can change this at any time in OpenWorkGraph, under Privacy."}


def apply(setting: str, on: bool) -> None:
    if setting == "recording":
        from . import enterprise_app
        from shared.capture_control import read_state
        if not on:
            enterprise_app.pause_capture()
        elif read_state().get("state") == "stopped":
            enterprise_app.start_new_capture_run()
        else:
            enterprise_app.resume_capture()
    elif setting == "screen_capture":
        from .screen_capture_settings import ACK_VERSION, update
        update({"mode": "full", "acknowledge": ACK_VERSION} if on else {"mode": "off"})
    elif setting == "ai_access":
        if on:
            raise ValueError("AI access is turned on with the learning question")
        from shared.history_policy import set_ai_history_access
        from .ai_access import set_ai_access
        set_ai_access(False)
        set_ai_history_access(mode="off", expires_minutes=None)
        questions.remember_answer(False)
    else:
        from .captured_content import set_policy
        set_policy({_KINDS[setting]: {"enabled": True, "acknowledged": True} if on else {"enabled": False}})


def answered(setting: str, on: bool, allow: bool) -> None:
    if allow:
        apply(setting, on)
    else:
        _refused[(setting, on)] = time.monotonic() + NO_HOLDS_SECONDS
