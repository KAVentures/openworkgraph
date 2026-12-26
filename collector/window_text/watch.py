"""Decides when to read a window. Never prints or logs what it says."""
from __future__ import annotations

import hashlib
import time
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from shared.core.browser_utils import is_browser_app

POLL_SECONDS = 0.5
POLICY_SECONDS = 2.0
SETTLE_SECONDS = 2.0  # a window must stay in front this long, so passing by reads nothing
AGAIN_SECONDS = 60.0
PAUSE_SECONDS, AT_LEAST_SECONDS = 1.5, 8.0  # after typing or a click stops: read then, but not more often than this
SLOW_AGAIN_SECONDS = 300.0  # after a read that hit a limit, leave the app alone for longer
MESSAGES = {
    "saved": "saved",
    "unchanged": "skipped: the same text as before",
    "no_text": "skipped: this app does not tell other programs what its window says",
    "window_changed": "skipped: you switched windows at the same moment",
    "no_access": "skipped: Accessibility is not allowed for OpenWorkGraph",
}


def run(read: Callable[[], tuple[str, bool]], client: Any, window: Callable[[], Any], *,
        idle: Callable[[], float | None] = lambda: None, private: Callable[[str, str], bool] = lambda _app, _title: False,
        report: Callable[[str], None] = print, sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic) -> str:
    """Read chosen apps until saving is turned off or OpenWorkGraph stops. Returns why it stopped."""
    policy: dict[str, Any] = {}
    checked, front, due, paused, read_at, slow = None, None, 0.0, None, 0.0, False
    known: OrderedDict[tuple[str, str], bytes] = OrderedDict()

    def allowed(app: str) -> bool:
        nonlocal policy, checked
        policy, checked = client.policy(), clock()
        return _chosen(policy, app)

    while True:
        now = window()
        if checked is None or clock() - checked >= POLICY_SECONDS:
            allowed("")
            if policy.get("window_text", {}).get("enabled") is not True:
                return "Saving text in desktop apps is off. You can turn it on in Privacy."
            if paused is not (paused := policy.get("recording") is not True):
                report("Recording is paused. Nothing is read." if paused else "Waiting for an app you chose.")
        here = (str(getattr(now, "app", "") or ""), str(getattr(now, "title", "") or ""))
        if here != front:
            front, due, read_at, slow = here, clock() + SETTLE_SECONDS, 0.0, False
        elif all(here) and (clock() >= due or read_at and not slow and _paused_since(read_at, idle(), clock())) \
                and _chosen(policy, here[0]) and not private(*here) and allowed(here[0]):
            result, complete = _handle(read, client, window, here, known)
            read_at, slow = clock(), not complete
            due = read_at + (AGAIN_SECONDS if complete else SLOW_AGAIN_SECONDS)
            report(f"Window {MESSAGES.get(result, f'not saved: {result}')}")
        sleep(POLL_SECONDS)


def never_record(app: str, title: str) -> bool:
    """The person's own never-record lists, asked before anything is read. A damaged settings file excludes everything."""
    from collector.main import load_config
    from collector.privacy import should_exclude
    from shared.settings_path import settings_path
    config = load_config(settings_path(Path(__file__).resolve().parents[2]))
    return should_exclude(app, title, config["excluded_apps"], config["excluded_title_patterns"])


def _paused_since(read_at: float, idle: float | None, now: float) -> bool:
    """The person typed or clicked after the last read, and has stopped for a moment."""
    return idle is not None and idle >= PAUSE_SECONDS and now - idle > read_at and now - read_at >= AT_LEAST_SECONDS


def _chosen(policy: dict[str, Any], app: str) -> bool:
    chosen = policy.get("window_text", {})
    if chosen.get("enabled") is not True or policy.get("recording") is not True:
        return False
    if chosen.get("every_app") is True:
        return bool(app) and app != "Unknown" and not is_browser_app(app)  # pages in a browser have their own switch
    return app.casefold() in {str(name).casefold() for name in chosen.get("apps") or []}


def _handle(read, client, window, here, known) -> tuple[str, bool]:
    seen_at = datetime.now(timezone.utc).isoformat()
    try:
        text, complete = read()
    except PermissionError:
        return "no_access", False
    except Exception:
        return "no_text", False
    now = window()
    if (now.app, now.title) != here:  # the text may be from the other window
        return "window_changed", complete
    if not text.strip():
        return "no_text", complete
    mark = hashlib.sha256(text.encode("utf-8", "replace")).digest()
    if known.get(here) == mark:
        return "unchanged", complete
    result = client.save({"kind": "window_text", "text": text, "started_at": seen_at,
                          "source_app": here[0], "source_title": here[1]})
    known[here] = mark
    known.move_to_end(here)
    while len(known) > 200:
        known.popitem(last=False)
    return result, complete
