"""A short summary of a whole requested period, sent with the first page of its trace.

A day is often longer than one page. An AI that reads only the first page then
answers "what took most of my time?" from the morning alone. This adds up the
rows the AI may already read, so it needs no new permission or stored data.
"""
from __future__ import annotations

from typing import Any

MIN_ROWS = 8  # a shorter page is already an overview
ROWS_PER_READ = 500
MAX_READS = 4  # about four busy days of recorded rows
MAX_TITLES = 12
MAX_AGENT_TITLES = 5


def _seconds(row: dict[str, Any]) -> float:
    try:
        return max(0.0, float(row.get("foreground_seconds") or row.get("duration_seconds") or 0))
    except (TypeError, ValueError):
        return 0.0


def window_overview(rows: list[dict[str, Any]], *, complete: bool) -> dict[str, Any] | None:
    """Time, visits and first/last sighting per window title, in order of first sighting."""
    if len(rows) < MIN_ROWS:
        return None
    found: dict[tuple[str, str, bool], dict[str, Any]] = {}
    previous = None
    for row in rows:
        title = str(row.get("window_title") or "").strip()[:160]
        app = str(row.get("app") or "")
        if not (title or app):
            continue
        agent = row.get("source") == "agent"
        key = (app, title, agent)
        at = row.get("observed_at")
        item = found.setdefault(key, {"app": app, "window_title": title, "seconds": 0.0, "visits": 0, "first_at": at,
                                      **({"by_ai_agent": True} if agent else {})})
        item["seconds"] += _seconds(row)
        item["visits"] += key != previous
        item["last_at"] = at
        previous = key
    people = sorted((v for k, v in found.items() if not k[2]), key=lambda v: -v["seconds"])
    agents = [v for k, v in found.items() if k[2]]
    shown = people[:MAX_TITLES] + agents[:MAX_AGENT_TITLES]
    shown.sort(key=lambda v: str(v["first_at"]))
    for item in shown:
        item["seconds"] = round(item["seconds"])
    return {
        "titles": shown,
        "titles_not_shown": len(found) - len(shown),
        "covers_whole_period": complete,
        "means": "Observed seconds per window title over the requested period, not only this page. "
                 "Durations may overlap and do not show effort or completion. This is all work from the period: "
                 "a title that does not name what was asked about is no evidence for it.",
    }


def long_enough(titles: list[dict[str, Any]], seconds: int = 120) -> tuple[list[dict[str, Any]], int]:
    """The titles that took some time, and how many brief ones were left for the day's timeline to name."""
    kept = [item for item in titles if item["seconds"] >= seconds or item.get("by_ai_agent")]
    return kept, len(titles) - len(kept)


__all__ = ["MAX_READS", "ROWS_PER_READ", "long_enough", "window_overview"]
