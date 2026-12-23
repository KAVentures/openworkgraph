"""One day in order: what was open, from when to when, on the person's clock.

A day is hundreds of rows. Most are the same window again after a glance at
something else. Those glances are named inside the stretch they interrupted, so
the order of the real work is easy to read and nothing seen is hidden.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from .local_time import parse, zone
from .trace_folding import fold_visits

BRIEF = timedelta(seconds=120)
SAME_STRETCH = timedelta(minutes=5)  # back in the same window within this time
MAX_STRETCHES = 40
MAX_NAMED = 6
MAX_DAYS = 14
MAX_PER_DAY = 6
BEFORE, AFTER = 3, 5  # stretches shown around one moment


def _seconds(row: dict[str, Any]) -> float:
    value = row.get("duration_seconds")
    return float(value) if type(value) in (int, float) and value > 0 else 0.0


def _visits(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    found = []
    for row in fold_visits(rows):
        start = parse(row.get("observed_at"))
        title = str(row.get("window_title") or "").strip()[:160]
        app = str(row.get("app") or "")
        if start is None or start.tzinfo is None or not (title or app):
            continue
        end = max(parse(row.get("until")) or start, start + timedelta(seconds=_seconds(row)))
        found.append({"start": start, "end": end, "seconds": _seconds(row), "app": app, "title": title,
                      "agent": row.get("source") == "agent", "event_id": row.get("event_id"),
                      "submitted": str(row.get("target_label") or "a form")[:80]
                      if row.get("event_type") == "browser_submit" else None})
    return sorted(found, key=lambda visit: visit["start"])


def _stretches(visits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    glances: list[dict[str, Any]] = []  # brief visits since the last stretch, not yet placed
    submits: list[dict[str, Any]] = []

    def loose() -> None:
        if glances:
            out.append({**glances[0], "end": glances[-1]["end"], "seconds": sum(g["seconds"] for g in glances),
                        "glances": list(glances), "only_glances": True})
            glances.clear()

    for visit in visits:
        if visit["submitted"]:  # a moment, not a visit; it is added to the stretch it happened in
            submits.append(visit)
            continue
        last = out[-1] if out and not out[-1].get("only_glances") else None
        if last and (last["app"], last["title"], last["agent"]) == (visit["app"], visit["title"], visit["agent"]) \
                and visit["start"] - last["end"] <= SAME_STRETCH:
            last["glances"] += glances
            glances.clear()
            last["end"] = max(last["end"], visit["end"])
            last["seconds"] += visit["seconds"]
        elif visit["end"] - visit["start"] < BRIEF and not visit["agent"]:
            glances.append(visit)
        else:
            loose()
            out.append({**visit, "glances": []})
    loose()
    for submit in submits:
        during = [item for item in out if item["start"] <= submit["start"] and not item["agent"]]
        if not during or submit["start"] - during[-1]["end"] > SAME_STRETCH:
            during = [{**submit, "glances": []}]
            out.append(during[0])
        during[-1].setdefault("submits", []).append(submit)
    return sorted(out, key=lambda item: item["start"])


def _names(glances: list[dict[str, Any]]) -> list[dict[str, str]]:
    unique = list(dict.fromkeys(g["title"] or g["app"] for g in glances))
    return [{"window_title": name} for name in unique[:MAX_NAMED]]


def day_timeline(rows: list[dict[str, Any]], *, complete: bool,
                 around: datetime | None = None) -> dict[str, Any] | None:
    """The timeline, or None when the rows are not one or two local days read in full.

    ``around`` keeps only the stretches next to that moment."""
    visits = _visits([row for row in rows if isinstance(row, dict)])
    if not complete or not visits:
        return None
    days = {visit["start"].astimezone().date() for visit in visits}
    if len(days) > 2:
        return None
    stretches = _stretches(visits)
    if around:
        at = max((n for n, item in enumerate(stretches) if item["start"] <= around), default=0)
        stretches = stretches[max(0, at - BEFORE):at + 1 + AFTER]

    def clock(moment: datetime) -> str:
        return f"{moment.astimezone():%H:%M}"

    shown: dict[str, list[dict[str, Any]]] = {}
    for item in stretches[:MAX_STRETCHES]:
        entry: dict[str, Any] = {"from": clock(item["start"]), "to": clock(item["end"])}
        if item.get("only_glances"):
            entry["brief_visits"] = _names(item["glances"])
        elif item["app"] == "Away":
            entry["away"] = True
        else:
            entry["minutes"] = round(item["seconds"] / 60)
            entry.update({"app": item["app"], "window_title": item["title"]})
            if item["agent"]:
                entry.pop("minutes")
                entry["by_ai_agent"] = True
            if item["glances"]:
                entry["glanced_at"] = _names(item["glances"])
        if item.get("submits"):
            entry["submitted"] = [{"window_title": s["title"], "target_label": s["submitted"]}
                                  for s in item["submits"][:MAX_NAMED]]
        entry["event_id"] = item["event_id"]
        shown.setdefault(f"{item['start'].astimezone():%A %Y-%m-%d}", []).append(entry)
    return {
        "times": f"the person's local time, {zone(visits[0]['start'])}",
        "days": [{"day": day, "in_order": entries} for day, entries in shown.items()],
        "stretches_not_shown": max(0, len(stretches) - MAX_STRETCHES),
        "means": "What was open, in order. brief_visits and glanced_at were under two minutes each. A title shows "
                 "that something was open, not what it said, who sent it, or that it was finished. submitted "
                 "means a form or message was submitted there, not that it was accepted. This is all work "
                 "from then: a title that does not name what was asked about is no evidence for it.",
    }


def days_summary(rows: list[dict[str, Any]], *, complete: bool) -> dict[str, Any] | None:
    """Three days to two weeks: what each day was mostly spent on. A day by itself gets the full timeline."""
    visits = _visits([row for row in rows if isinstance(row, dict)])
    by_day: dict[Any, list[dict[str, Any]]] = {}
    for visit in visits:
        by_day.setdefault(visit["start"].astimezone().date(), []).append(visit)
    if not complete or not 2 < len(by_day) <= MAX_DAYS:
        return None
    days = []
    for day, seen in by_day.items():
        spent: dict[tuple[str, str], float] = {}
        for visit in seen:
            if not visit["agent"] and visit["app"] != "Away":
                key = (visit["app"], visit["title"])
                spent[key] = spent.get(key, 0.0) + visit["seconds"]
        long = [key for key, seconds in spent.items() if seconds >= BRIEF.total_seconds()]
        top = set(sorted(long, key=lambda key: -spent[key])[:MAX_PER_DAY])
        agents = list(dict.fromkeys(visit["title"] for visit in seen if visit["agent"] and visit["title"]))
        days.append({
            "day": f"{day:%A %Y-%m-%d}",
            "in_order_of_first_use": [{"window_title": key[1], "app": key[0], "minutes": round(spent[key] / 60)}
                                      for key in spent if key in top],
            "other_titles": len(spent) - len(top),
            **({"by_ai_agent": [{"window_title": title} for title in agents[:MAX_NAMED]]} if agents else {})})
    return {
        "times": f"the person's local days, {zone(visits[0]['start'])}",
        "days": days,
        "means": "What each day was mostly spent on. For the order and times within a day, ask for that day alone. A "
                 "title shows that something was open, not that it was finished. This is all work from then: a title "
                 "that does not name what was asked about is no evidence for it.",
    }


__all__ = ["day_timeline", "days_summary"]
