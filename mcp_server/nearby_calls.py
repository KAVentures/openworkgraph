"""Point to a call that was transcribed around the work being shown. Only its time, never what was said.

Titles show that an order was changed, not why. The reason is often said in a call minutes earlier, and an AI
that is not told a transcript exists answers that the reason was not recorded.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from shared.core.browser_utils import is_browser_app, page_title

from . import secure_runtime
from .local_time import parse

BEFORE, AFTER = timedelta(minutes=1), timedelta(minutes=10)
MOST_CALLS, MOST_ROWS, MAX_TITLE = 6, 4, 120
MEANS = (
    "These calls were transcribed at about the time of this work. What was said is not shown here: read it with "
    "get_captured_content before saying that a reason was not recorded. A call at the same time is not always the "
    "reason, as people talk about one thing and do another. Call it the reason only if what was said fits the work."
)


def _moment(value: Any) -> datetime | None:
    at = parse(value)
    return at if at and at.tzinfo else None


def _span(row: Any) -> tuple[datetime, datetime] | None:
    if not isinstance(row, dict) or (start := _moment(row.get("observed_at"))) is None:
        return None
    seconds = row.get("duration_seconds")
    end = _moment(row.get("until")) or start + timedelta(
        seconds=float(seconds) if type(seconds) in (int, float) and 0 < seconds < 86_400 else 0)
    return start, max(start, end)


def call_times(since: datetime, until: datetime) -> list[tuple[datetime, datetime]]:
    """When transcribed calls were, oldest first. Nothing unless the person lets AI apps read transcripts."""
    try:
        reply = secure_runtime.secure_get("/v1/captured-content/ai", {
            "since": since.isoformat(), "until": until.isoformat(), "kind": "transcript", "limit": 1, "times_only": True})
        found = reply.get("calls") if isinstance(reply, dict) else None  # an older service has no such key
        spans = [_span({"observed_at": call["started_at"], "until": call["ended_at"]}) for call in found or []]
    except Exception:
        return []
    return sorted(span for span in spans if span)


def calls_between(first: datetime, last: datetime, *, first_page: bool) -> list[tuple[datetime, datetime]]:
    """Calls that began between two rows of a recording, so that no page repeats one of the page before.

    The first page also has a call from just before its first row, which may be why that work was done."""
    start = first - AFTER if first_page else first
    return [call for call in call_times(start, last) if start <= call[0] <= last]


def _when(row: tuple[datetime, datetime], call: tuple[datetime, datetime]) -> str | None:
    if row[0] > call[1] + AFTER or row[1] < call[0] - BEFORE:
        return None
    if row[0] > call[1]:
        return f"{max(1, round((row[0] - call[1]).total_seconds() / 60))} min after it"
    return "during it" if row[1] >= call[0] else "just before it"


def how_to_read(call: tuple[datetime, datetime]) -> dict[str, Any]:
    end = call[1].replace(microsecond=0) + timedelta(seconds=1)  # replies carry whole seconds
    return {"tool": "get_captured_content", "arguments": {
        "kind": "transcript", "since": call[0].isoformat(timespec="seconds"), "until": end.isoformat(timespec="seconds")}}


def calls_near(rows: list[Any]) -> dict[str, Any]:
    """``calls_near_this_work`` for the rows in a reply, in their order, or nothing.

    Not for goal search: its examples can be other work than the question is about, and so would the calls be."""
    spans = [(row, span) for row in rows if (span := _span(row))]
    if not spans:
        return {}
    calls = call_times(min(span[0] for _, span in spans) - AFTER, max(span[1] for _, span in spans) + BEFORE)
    near: dict[tuple[datetime, datetime], list[str]] = {}
    for row, span in spans:
        for call in calls:
            if when := _when(span, call):
                title = " ".join(str(row.get("window_title") or row.get("app") or "").split())
                if is_browser_app(str(row.get("app") or "")):  # the desktop and the extension name one page differently
                    title = page_title(title) or title
                title = title[:MAX_TITLE]
                shown = near.setdefault(call, [])
                if (line := f"{title}: {when}") not in shown:
                    shown.append(line)
    if not near:
        return {}
    listed = [{"started_at": call[0].isoformat(), "ended_at": call[1].isoformat(), "work": lines[:MOST_ROWS],
               "read_with": how_to_read(call)} for call, lines in list(near.items())[:MOST_CALLS]]
    more = {"more_calls": len(near) - MOST_CALLS} if len(near) > MOST_CALLS else {}
    return {"calls_near_this_work": {"calls": listed, **more, "means": MEANS}}


__all__ = ["MEANS", "call_times", "calls_between", "calls_near", "how_to_read"]
