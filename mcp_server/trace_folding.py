"""Merge consecutive recorder rows about one window into one visit.

The desktop recorder writes a row every two minutes of unchanged work, and one
per click and scroll. That protects against data loss, but a working day is
hundreds of rows and an AI reading 40 of them sees less than an hour. A merged
visit keeps its first event id and its start and end, so it can be cited, and
opened in full by asking for that period with ``detail='rich'``.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from .continuity import extract_resource_pointers

VISIT = "window_visit"
_FOLDABLE = frozenset({"focus_span", "screen_click", "screen_scroll"})
_COUNTERS = ("foreground_seconds", "engaged_seconds", "keypress_count", "click_count", "scroll_count")
# A longer silence starts a new visit even in the same window.
_MAX_SILENCE = timedelta(minutes=10)


def _at(row: dict[str, Any]) -> datetime | None:
    try:
        moment = datetime.fromisoformat(str(row.get("observed_at") or ""))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _start(row: dict[str, Any]) -> datetime:
    moment = _at(row)
    assert moment is not None  # only rows that passed _foldable get here
    return moment


def _number(value: Any) -> float:
    try:
        return max(0.0, float(value or 0))
    except (TypeError, ValueError):
        return 0.0


def _foldable(row: dict[str, Any]) -> bool:
    """A labelled click, a copied reference or an agent action says something of its own; it is never merged."""
    if row.get("event_type") not in _FOLDABLE or row.get("source") == "agent" or _at(row) is None:
        return False
    return not (row.get("target_label") or row.get("semantic_action") or row.get("clipboard_transfer_id"))


def _key(row: dict[str, Any]) -> tuple[Any, ...]:
    return tuple(row.get(name) for name in ("app", "window_title", "source", "session_id", "page_host", "page_path"))


def _same_visit(run: list[dict[str, Any]], row: dict[str, Any]) -> bool:
    if _key(row) != _key(run[-1]) or _silence(run[-1], row) > _MAX_SILENCE:
        return False
    if row.get("event_type") != "focus_span":
        return True  # clicks and scrolls do not carry the file or record the window is about
    span = next((item for item in run if item.get("event_type") == "focus_span"), None)
    return span is None or extract_resource_pointers(span) == extract_resource_pointers(row)


def fold_visits(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return rows in the same order, with each run of same-window rows as one ``window_visit``."""
    folded: list[dict[str, Any]] = []
    run: list[dict[str, Any]] = []
    slot = 0

    def close() -> None:
        if len(run) > 1:
            folded[slot] = _merge(run)
        run.clear()

    for row in rows:
        if not _foldable(row):
            if run and _key(row) != _key(run[-1]):
                close()
            folded.append(row)
            continue
        if run and not _same_visit(run, row):
            close()
        if not run:
            slot = len(folded)
            folded.append(row)
        run.append(row)
    close()
    return folded


def _end(row: dict[str, Any]) -> datetime:
    return _start(row) + timedelta(seconds=_number(row.get("duration_seconds")))


def _silence(left: dict[str, Any], right: dict[str, Any]) -> timedelta:
    first, second = sorted((left, right), key=_start)
    return _start(second) - _end(first)


def _merge(run: list[dict[str, Any]]) -> dict[str, Any]:
    ordered = sorted(run, key=_start)
    spans = [row for row in ordered if row.get("event_type") == "focus_span"]
    merged = {**(spans or ordered)[0],
              "event_id": ordered[0].get("event_id"), "observed_at": ordered[0].get("observed_at"),
              "event_type": VISIT, "until": f"{max(map(_end, ordered)).astimezone(UTC):%Y-%m-%dT%H:%M:%SZ}",
              "rows_merged": len(ordered),
              "duration_seconds": round(sum(_number(row.get("duration_seconds")) for row in spans))}
    for name in _COUNTERS:  # the spans already count the clicks and scrolls inside them
        merged[name] = round(sum(_number(row.get(name)) for row in spans))
    if not spans:
        merged["click_count"] = sum(row.get("event_type") == "screen_click" for row in ordered)
        merged["scroll_count"] = sum(row.get("event_type") == "screen_scroll" for row in ordered)
    return merged


__all__ = ["VISIT", "fold_visits"]
