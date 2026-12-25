"""One question, asked in the person's own browser: may connected AI apps learn how they work?

Keeping history, AI access and AI access to saved history are separate settings. An AI app can have the question
opened, but not answer it: the page carries a one-time code that the app never receives.
"""
from __future__ import annotations

import hmac
import json
import os
import secrets
import sys
import threading
import time
import webbrowser
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from shared import history_policy

from . import ai_access

DAYS = 90
OPEN_SECONDS = 10 * 60
ANSWER_HOLDS = timedelta(days=7)  # an AI app may not bring the question up again sooner

_LOCK = threading.RLock()
_question: dict[str, Any] | None = None


def _answer_path() -> Path:
    from .local_auth import auth_dir
    return auth_dir() / "learning_access.json"


class SettingsDamaged(RuntimeError):
    """The history settings cannot be read, so nothing may be widened."""


def last_answer() -> dict[str, Any] | None:
    """The last yes or no, with the AI apps that were on this computer then."""
    try:
        saved = json.loads(_answer_path().read_text(encoding="utf-8"))
        apps = saved.get("apps", [])
        return {"answered_at": datetime.fromisoformat(saved["answered_at"]),
                "apps": [str(app) for app in apps] if isinstance(apps, list) else []}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def _answered_recently() -> bool:
    found = last_answer()
    try:
        return found is not None and datetime.now(timezone.utc) - found["answered_at"] < ANSWER_HOLDS
    except TypeError:  # a time without a zone
        return False


def _keep_longer(policy: dict[str, Any], kind: str) -> bool:
    """Only ever keeps more, and never overrules a number of days the person chose."""
    kept = policy[f"{kind}_retention"]
    return kept["mode"] == "ephemeral" or (
        kept["mode"] == "days" and kept["days"] < DAYS and not policy["onboarding_complete"])


def _kept(value: dict[str, Any]) -> str:
    return {"ephemeral": "this session only", "forever": "until you delete it"}.get(value["mode"], f"{value['days']} days")


def changes() -> dict[str, str]:
    """What a yes would change now, in the words the person reads. Empty when nothing is missing."""
    policy, found = history_policy.read_policy(), {}
    if _keep_longer(policy, "human"):
        found["keep_history"] = (f"Keep {DAYS} days of your recorded work on this computer "
                                 f"(now: {_kept(policy['human_retention'])}).")
    if _keep_longer(policy, "agent"):
        found["keep_ai_runs"] = (f"Keep {DAYS} days of what your AI apps did on this computer "
                                 f"(now: {_kept(policy['agent_retention'])}).")
    if not ai_access.ai_access_enabled():
        found["ai_access"] = "Turn on AI access: the AI apps you connect can read your recorded work."
    if history_policy.active_ai_history_access().get("mode") != "all_saved":
        found["saved_history"] = "Let those apps read all the history you keep, not just the current session."
    return found


def _open_browser(url: str) -> bool:
    if os.getenv("WORKFLOW_OBSERVER_NO_BROWSER") or (
            sys.platform.startswith("linux") and not (os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY"))):
        return False  # without a screen, Python would start a text browser inside this process
    try:
        return bool(webbrowser.open(url))
    except Exception:
        return False


def new_question(base_url: str, app: str = "", setting: tuple[str, bool] | None = None) -> str:
    """The page's address. Its code works once, for a few minutes, and must never be returned to an AI app."""
    from .connections import CLIENTS

    global _question
    known = CLIENTS.get(app)
    with _LOCK:
        _question = {"code": secrets.token_urlsafe(32), "app": known.label if known else app, "setting": setting,
                     "until": time.monotonic() + OPEN_SECONDS}
        return f"{base_url.rstrip('/')}/learning-access#code={_question['code']}"


def _waiting() -> bool:
    return _question is not None and time.monotonic() < _question["until"]


def _matches(code: str) -> bool:
    return _waiting() and hmac.compare_digest(_question["code"].encode(), str(code).encode())


def ask(base_url: str, client: str = "", *, person_asked: bool = False) -> dict[str, Any]:
    """An AI app wants to learn. After an answer it may not ask again for a week, unless the person asks it to."""
    from .connections import is_enabled, unscoped_blocked
    if (client and not is_enabled(client, "mcp")) or (not client and unscoped_blocked()):
        return {"status": "app_switched_off"}
    if history_policy.policy_damage() is not None:
        return {"status": "history_settings_damaged"}
    with _LOCK:
        missing = changes()
        if not missing:
            return {"status": "allowed", "ai_access_resets_on_restart": ai_access.resets_on_restart()}
        if _answered_recently() and not person_asked:
            return {"status": "answered_recently", "still_off": sorted(missing)}
        return open_question(base_url, client)


def open_question(base_url: str, client: str, setting: tuple[str, bool] | None = None) -> dict[str, Any]:
    """Show one question at a time. ``setting`` is a single change (see setting_change); without it, learning."""
    with _LOCK:
        if _waiting():
            return {"status": "waiting_for_the_person" if _question["setting"] == setting else "another_question_is_open"}
        opened = _open_browser(new_question(base_url, client, setting))
        if not opened:
            _drop()
        return {"status": "question_opened" if opened else "could_not_open_a_browser"}


def _drop() -> None:
    global _question
    _question = None


def question(code: str) -> dict[str, Any] | None:
    from .ai_context import DETAIL_FULL, effective_detail
    with _LOCK:
        if not _matches(code):
            return None
        if _question["setting"]:
            from .setting_change import describe
            return {"app": _question["app"], **describe(*_question["setting"])}
        return {"app": _question["app"], "changes": list(changes().values()),
                "full_detail": effective_detail()["detail_level"] == DETAIL_FULL,
                "resets_on_restart": ai_access.resets_on_restart()}


def answer(code: str, allow: bool) -> bool:
    """Apply the person's answer. False when the code is wrong, used or too old."""
    with _LOCK:
        if not _matches(code):
            return False
        setting = _question["setting"]
        _drop()
        if setting:
            from .setting_change import answered
            answered(*setting, allow)
            return True
        if allow:
            try:
                grant()
            except SettingsDamaged:
                return False
        remember_answer(allow)
        return True


def require_readable_settings() -> None:
    if history_policy.policy_damage() is not None:
        raise SettingsDamaged("The history settings could not be read. Choose how long to keep history under Privacy first.")


def grant() -> None:
    """What a yes means: exactly the lines ``changes`` lists."""
    with _LOCK:
        require_readable_settings()
        policy, missing = history_policy.read_policy(), changes()
        if "keep_history" in missing or "keep_ai_runs" in missing:
            keep = {kind: {"mode": "days", "days": DAYS} if _keep_longer(policy, kind) else policy[f"{kind}_retention"]
                    for kind in ("human", "agent")}
            history_policy.update_retention(human_mode=keep["human"]["mode"], human_days=keep["human"]["days"],
                                            agent_mode=keep["agent"]["mode"], agent_days=keep["agent"]["days"])
        if "saved_history" in missing:
            from .reconstruction_review_store import clear_saved_reconstruction_review
            clear_saved_reconstruction_review()
            history_policy.set_ai_history_access(mode="all_saved", expires_minutes=None)
        # Last, so nothing is readable if an earlier step failed.
        if "ai_access" in missing:
            ai_access.set_ai_access(True)


def remember_answer(allowed: bool, apps: list[str] | None = None) -> None:
    """Also called when the person turns AI access off: that is an answer too. ``apps`` are those on the computer now."""
    path = _answer_path()
    if apps is None:
        apps = (last_answer() or {}).get("apps", [])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"answered_at": datetime.now(timezone.utc).isoformat(), "allowed": allowed,
                                "apps": sorted(apps)}), encoding="utf-8")
