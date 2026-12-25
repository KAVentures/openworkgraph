"""Decides when to read a window. Never prints or logs what it says."""
from __future__ import annotations

import hashlib
import time
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Any, Callable

POLL_SECONDS = 0.5
POLICY_SECONDS = 2.0
SETTLE_SECONDS = 2.0  # a window must stay in front this long, so passing by reads nothing
AGAIN_SECONDS = 60.0
SLOW_AGAIN_SECONDS = 300.0  # after a read that hit a limit, leave the app alone for longer
MESSAGES = {
    "saved": "saved",
    "unchanged": "skipped: the same text as before",
    "no_text": "skipped: this app does not tell other programs what its window says",
    "window_changed": "skipped: you switched windows at the same moment",
    "no_access": "skipped: Accessibility is not allowed for OpenWorkGraph",
}


def run(read: Callable[[], tuple[str, bool]], client: Any, window: Callable[[], Any], *,
        report: Callable[[str], None] = print, sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic) -> str:
    """Read chosen apps until saving is turned off or OpenWorkGraph stops. Returns why it stopped."""
    policy: dict[str, Any] = {}
    checked, front, due, paused = None, None, 0.0, None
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
            front, due = here, clock() + SETTLE_SECONDS
        elif all(here) and clock() >= due and _chosen(policy, here[0]) and allowed(here[0]):
            result, complete = _handle(read, client, window, here, known)
            due = clock() + (AGAIN_SECONDS if complete else SLOW_AGAIN_SECONDS)
            report(f"Window {MESSAGES.get(result, f'not saved: {result}')}")
        sleep(POLL_SECONDS)


def _chosen(policy: dict[str, Any], app: str) -> bool:
    chosen = policy.get("window_text", {})
    return (chosen.get("enabled") is True and policy.get("recording") is True
            and app.casefold() in {str(name).casefold() for name in chosen.get("apps") or []})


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
