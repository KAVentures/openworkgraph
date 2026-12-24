"""Speak the person's own clock. Evidence is stored in UTC; "yesterday" and "three o'clock" are not UTC.

The connector runs on the person's computer, so the computer's time zone is theirs.
On a computer set to UTC, such as a hosted server, nothing here changes anything.
"""
from __future__ import annotations

import re
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_MOMENTS = {"observed_at", "until", "first_at", "last_at", "from", "since", "first_seen", "last_seen",
            "started_at", "ended_at", "last_observed_at",
            "anchor_observed_at", "matched_at", "latest_observed_at", "earliest_observed_at"}


def parse(value: Any) -> datetime | None:
    if not isinstance(value, str) or len(value) < 16:
        return None
    try:
        return datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None


def zone(moment: datetime | None = None) -> str:
    """"UTC", or for example "UTC+01:00". It follows summer time, so it depends on the moment."""
    offset = (moment or datetime.now(UTC)).astimezone().utcoffset() or timedelta(0)
    minutes = round(offset.total_seconds() / 60)
    return f"UTC{'+' if minutes > 0 else '-'}{abs(minutes) // 60:02d}:{abs(minutes) % 60:02d}" if minutes else "UTC"


def bound(value: str | None, *, end: bool = False, exact: bool = False) -> str | None:
    """A date, or a time without a zone, as the person means it. Anything with its own zone is passed on.

    On a computer set to UTC the value stays as it is, unless ``exact`` asks for a full time."""
    text = (value or "").strip()
    try:
        if _DATE.fullmatch(text):
            moment = datetime.combine(date.fromisoformat(text), time.max if end else time.min).astimezone()
        else:
            moment = parse(text)
            if moment is None or moment.tzinfo is not None:
                return value
            moment = moment.astimezone()
    except (ValueError, OverflowError, OSError):
        return value
    return moment.astimezone(UTC).isoformat() if exact or moment.utcoffset() else value


def localize(value: Any) -> Any:
    """The same reply with its times on the person's clock. They stay exact: each carries its offset."""
    if isinstance(value, list):
        return [localize(item) for item in value]
    if not isinstance(value, dict):
        return value
    out = {}
    for key, item in value.items():
        moment = parse(item) if key in _MOMENTS else None
        if moment is not None and moment.tzinfo is not None and moment.astimezone().utcoffset():
            out[key] = moment.astimezone().isoformat(timespec="seconds")
        else:
            out[key] = localize(item)
    return out


def on_local_clock(reply: dict[str, Any]) -> dict[str, Any]:
    if (now := zone()) == "UTC":
        return reply
    return {"clock": f"Times are the person's local time (now {now}). Send dates and times the same way, without Z.",
            **localize(reply)}
