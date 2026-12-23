"""Decides which copies to save. Never prints or logs what was copied."""
from __future__ import annotations

import time
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Callable, Protocol

POLL_SECONDS = 0.25
POLICY_SECONDS = 2.0
MESSAGES = {
    "saved": "saved",
    "marked_private": "skipped: marked as private or temporary by the app",
    "unreadable_flags": "skipped: its privacy marks could not be read",
    "not_text": "skipped: not text",
    "too_long": "skipped: too long",
    "changed": "skipped: replaced by a newer copy",
    "other_device": "skipped: copied on another device",
    "window_unknown": ("skipped: the app or window title is unknown, so your never-record list cannot be checked "
                       "(on a Mac, allow Accessibility for the program you start the add-on from)"),
    "window_changed": "skipped: you switched windows at the same moment",
}


class Clipboard(Protocol):
    def token(self) -> int | None:
        """A number that changes with every copy. Reads no content."""

    def refusal(self) -> str | None:
        """Why this copy must not be read, from its type names and marks alone. Raises if they are unreadable."""

    def text(self) -> str | None:
        """The copied text. Called only when refusal() returned None."""


def read_copy(clipboard: Clipboard, token: int | None, allowed: Callable[[], bool]) -> tuple[str, str]:
    """(result, text). The marks are always checked before the content is touched."""
    try:
        refused = clipboard.refusal()
    except Exception:
        return "unreadable_flags", ""
    if refused:
        return refused, ""
    if clipboard.token() != token:  # these marks may belong to a different copy
        return "changed", ""
    if not allowed():
        return "off", ""
    try:
        text = clipboard.text()
    except OverflowError:
        return "too_long", ""
    except Exception:
        return "not_text", ""
    if clipboard.token() != token:
        return "changed", ""
    return ("ready", text) if text and text.strip() else ("not_text", "")


def run(clipboard: Clipboard, client: Any, window: Callable[[], Any], *, report: Callable[[str], None] = print,
        sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic) -> str:
    """Watch until saving is turned off or OpenWorkGraph stops. Returns why it stopped."""
    seen, before, checked, policy = None, None, None, {}
    counts: Counter[str] = Counter()

    def allowed() -> bool:
        nonlocal policy, checked
        policy, checked = client.policy(), clock()
        return policy.get("clipboard", {}).get("enabled") is True and policy.get("recording") is True

    paused = None  # not known yet
    while True:
        if checked is None or clock() - checked >= POLICY_SECONDS:
            active = allowed()
            if policy.get("clipboard", {}).get("enabled") is not True:
                return "Saving copied text is off. Turn it on in Privacy, then start the add-on again."
            if active and paused is not False:
                # What was copied before now, or during a pause, is never read.
                seen, before = clipboard.token(), window()
            if paused is None or paused is active:
                report("Watching for copied text." if active else "Recording is paused. Nothing is read.")
            paused = not active
        if not paused:
            token, now = clipboard.token(), window()
            if token is not None and token != seen:
                seen = token
                result = _handle(clipboard, client, token, before, now, allowed, policy)
                counts[result] += 1
                report(f"Copy {sum(counts.values())} {MESSAGES.get(result, f'not saved: {result}')}")
            before = now
        sleep(POLL_SECONDS)


def _handle(clipboard, client, token, before, now, allowed, policy) -> str:
    copied_at = datetime.now(timezone.utc).isoformat()
    # The copy happened between two looks at the active window. Both must agree on where it came from.
    if not all(getattr(now, name, "") for name in ("app", "title")) or now.app == "Unknown":
        return "window_unknown"
    if (before.app, before.title) != (now.app, now.title):
        return "window_changed"
    result, text = read_copy(clipboard, token, allowed)
    if result != "ready":
        return result
    if len(text) > int(policy.get("limits", {}).get("clipboard", 20_000)):
        return "too_long"
    return client.save({"kind": "clipboard", "text": text, "started_at": copied_at,
                        "source_app": now.app, "source_title": now.title})
