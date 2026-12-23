"""Which recorded rows look like an error, rejection, cancellation or undo.

A word list over what a row already shows, never a judgement that something
went wrong or matters. The local trace, the goal answer and the hosted goal
answer share it, so a row marked in one is marked in all.
"""
from __future__ import annotations

import re
from typing import Any

# The words end at anything but a letter or digit, so "agent_run_failed" counts and "prefailed" does not.
_WORDS = re.compile(
    r"(?<![^\W_])(errors?|fail(s|ed|ures?)?|reject(s|ed|ions?)?|exceptions?|cancel(s|led|ed|lations?)?|denied|"
    r"declined|timeouts?|time[ds] out|time-out|bounced?|undo|revert(s|ed)?|"
    r"misslyck(ad|ade|ats|ades|as)|avvisa(d|de|des|ts)|neka(d|de|des|ts)|avbr(uten|öts|utits)|felmeddelanden?)"
    r"(?![^\W_])", re.I)
# Every match of _WORDS or _STATUSES contains one of these, so a database can find candidates cheaply.
STEMS = ("error", "fail", "reject", "exception", "cancel", "denied", "declined", "timeout", "timed out", "times out", "time-out", "bounce", "undo", "revert",
         "misslyck", "avvisa", "neka", "avbr", "felmeddelande")
_STATUSES = frozenset({"error", "failed", "denied", "cancelled", "canceled", "timeout", "rejected"})
FIELDS = ("event_type", "action", "target_label", "window_title")


def says_exception(values: Any) -> bool:
    return any(_WORDS.search(str(value or "")) for value in values)


def failure_status(row: dict[str, Any]) -> str | None:
    """The recorded status of an agent step that did not succeed; often the only sign of it."""
    meta = row.get("metadata")
    status = str(meta.get("status") or "").casefold() if isinstance(meta, dict) else ""
    return status if status in _STATUSES else None


def looks_exceptional(row: dict[str, Any]) -> bool:
    if failure_status(row) is not None or says_exception(row.get(key) for key in FIELDS):
        return True
    meta = row.get("metadata")
    if not isinstance(meta, dict):
        return False
    target = meta.get("target")
    labels = [target.get("title"), target.get("label")] if isinstance(target, dict) else []
    return says_exception([meta.get("operation"), meta.get("action"), *labels])


__all__ = ["FIELDS", "STEMS", "failure_status", "looks_exceptional", "says_exception"]
