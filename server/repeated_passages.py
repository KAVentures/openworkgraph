"""App-to-app sequences that keep recurring inside longer stretches of work.

``workflow_candidates`` compares whole runs, so a job done in the middle of a
busy day, with no pause around it, is invisible to it. This looks inside: it
reads each person's work as a series of app visits and reports sequences seen
more often than the mix of apps would produce by chance.

It knows apps and times only. Whether a passage is one job is for a person, or
an AI app reading the trace for the given times, to judge.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from statistics import median
from typing import Any

from shared.core.browser_utils import is_browser_app
from shared.core.normalizer import browser_window_site

from . import procedural_feedback as feedback
from .procedural_memory import _ts

MIN_STEPS, MAX_STEPS = 3, 6
MIN_TIMES = 3
MIN_TIMES_CHANCE = 3.0  # seen at least this many times as often as chance would give
LUCK = 1.0  # sequences of one length that pure luck may be expected to produce in a history
PRIVATE = "Excluded"  # an app the person excluded: never a step
BREAK_SECONDS = 600.0
GLANCE_SECONDS = 10.0  # shorter visits are passing through, not a step
DETOUR_SECONDS = 120.0  # away from an app this briefly and back again is an interruption
MAX_PATTERNS = 400  # counted closely, most frequent first
MAX_EXAMPLES = 5
MEANING = ("App sequences seen inside longer work far more often than chance. Apps and times only: open a few "
           "latest_examples with get_workflow_trace before calling one a job. A job done within one app, or going "
           "back and forth between two, is not listed here.")


@dataclass
class _Visit:
    app: str
    start: float
    end: float
    site: bool = False  # a website, named by its address


def _visits(events: list[dict[str, Any]]) -> list[list[_Visit]]:
    """Unbroken stretches of app visits, one list per person and stretch."""
    people: dict[str, list[tuple[float, dict[str, Any]]]] = defaultdict(list)
    for event in events:
        kind = str(event.get("event_type") or "")
        when = _ts(event.get("observed_at"))
        if when is None or event.get("source") == "agent" or not (
                kind in {"focus_span", "focus_period", "away_span"} or kind.startswith(("browser_", "screen_"))):
            continue
        people[str(event.get("actor_id") or event.get("device_id") or "")].append((when, event))
    stretches: list[list[_Visit]] = []
    for rows in people.values():
        rows.sort(key=lambda row: (row[0], str(row[1].get("event_id") or "")))
        stretch: list[_Visit] = []
        for when, event in rows:
            try:
                end = when + max(0.0, float(event.get("duration_seconds") or 0))
            except (TypeError, ValueError):
                end = when
            if event.get("event_type") == "away_span":
                if end - when >= BREAK_SECONDS / 2 and stretch:
                    stretches.append(stretch)
                    stretch = []
                continue
            if stretch and when - stretch[-1].end > BREAK_SECONDS:
                stretches.append(stretch)
                stretch = []
            seen_by_sensor = str(event.get("event_type")).startswith("browser_")
            site = "" if seen_by_sensor else browser_window_site(event)
            app = site or feedback._safe_event_surface(event)
            named = seen_by_sensor or bool(site)
            last = stretch[-1] if stretch else None
            if last and app == "Browser" and is_browser_app(str(event.get("app") or "")) and last.site:
                app = last.app  # the window row of a site the browser sensor already named
            if last and app != "Browser" and last.app == "Browser" and named:
                last.app = app
            if last and last.app == app:
                last.end = max(last.end, end)
            else:
                stretch.append(_Visit(app, when, end))
            if named:
                stretch[-1].site = True
        if stretch:
            stretches.append(stretch)
    return [_without_glances(stretch) for stretch in stretches]


def _without_glances(stretch: list[_Visit]) -> list[_Visit]:
    kept: list[_Visit] = []
    for visit in stretch:
        if visit.end - visit.start < GLANCE_SECONDS and len(stretch) > 1:
            continue
        if len(kept) > 1 and kept[-2].app == visit.app and kept[-1].end - kept[-1].start < DETOUR_SECONDS:
            kept.pop()
        if kept and kept[-1].app == visit.app:
            kept[-1].end = max(kept[-1].end, visit.end)
        else:
            kept.append(visit)
    return kept


def _match(stretch: list[_Visit], at: int, pattern: tuple[str, ...], used: set[int]) -> list[int] | None:
    """Positions of the pattern from ``at``, allowing one other visit in between."""
    positions, skipped = [], False
    for app in pattern:
        if at < len(stretch) and stretch[at].app != app and positions and not skipped:
            skipped, at = True, at + 1
        if at >= len(stretch) or stretch[at].app != app or at in used:
            return None
        positions.append(at)
        at += 1
    return positions


def _luck(times: int, expected: float) -> float:
    """Chance of seeing a sequence at least ``times`` when ``expected`` are due by chance (Poisson)."""
    term = below = math.exp(-expected)
    for n in range(1, times):
        term *= expected / n
        below += term
    if below < 1 - 1e-9:
        return 1 - below
    term *= expected / times  # the sum has no digits left; the first terms of the tail do
    return term / (1 - expected / (times + 1)) if expected < times + 1 else 1.0


def repeated_passages(events: list[dict[str, Any]], *, limit: int = 8) -> list[dict[str, Any]]:
    stretches = _visits(events)
    total = sum(map(len, stretches))
    if not total:
        return []
    share = {app: count / total for app, count in Counter(v.app for s in stretches for v in s).items()}
    counts: Counter[tuple[str, ...]] = Counter()
    for stretch in stretches:
        apps = [visit.app for visit in stretch]
        for size in range(MIN_STEPS, MAX_STEPS + 1):
            counts.update(tuple(apps[at:at + size]) for at in range(len(apps) - size + 1))
    # Three different apps: going back and forth between two is how most work looks.
    patterns = [pattern for pattern, times in sorted(counts.items(), key=lambda row: (-row[1] * len(row[0]), row[0]))
                if times >= 2 and len(set(pattern)) >= 3 and PRIVATE not in pattern][:MAX_PATTERNS]
    used: list[set[int]] = [set() for _ in stretches]

    def occurrences(pattern: tuple[str, ...]) -> list[tuple[int, list[int]]]:
        found = []
        for number, stretch in enumerate(stretches):
            at = 0
            while at < len(stretch):
                positions = _match(stretch, at, pattern, used[number]) if stretch[at].app == pattern[0] else None
                if positions:
                    found.append((number, positions))
                at = positions[-1] + 1 if positions else at + 1
        return found

    def by_chance(pattern: tuple[str, ...]) -> float:
        # The app after another is never that same app, so each step is a little likelier than its share.
        steps = math.prod(share[app] / (1 - share[before]) for before, app in zip(pattern, pattern[1:], strict=False))
        return total * share[pattern[0]] * steps * len(pattern)

    result: list[dict[str, Any]] = []
    found = {pattern: occurrences(pattern) for pattern in patterns}
    while found and len(result) < limit:
        # Explain the most work first; what it used cannot count for an overlapping sequence too.
        pattern = max(found, key=lambda p: (len(found[p]) * (len(p) - 1), p))
        times = found.pop(pattern)
        if len(times) < MIN_TIMES:
            break
        expected = by_chance(pattern)
        # With thousands of possible sequences some recur by luck alone, so ask more of common ones.
        possible = len(share) * (len(share) - 1) ** (len(pattern) - 1)
        if len(times) < MIN_TIMES_CHANCE * expected or _luck(len(times), expected) * possible > LUCK:
            continue
        for number, positions in times:
            used[number].update(positions)
        spans = [(stretches[number][positions[0]].start, stretches[number][positions[-1]].end)
                 for number, positions in times]
        result.append({
            "steps": list(pattern),
            "times_seen": len(times),
            "days_seen": len({_iso(start)[:10] for start, _end in spans}),
            "expected_by_chance": round(expected, 1),
            "median_minutes": round(median(end - start for start, end in spans) / 60, 1),
            "total_minutes": round(sum(end - start for start, end in spans) / 60, 1),
            "latest_examples": [{"since": _iso(start), "until": _iso(end)}
                                for start, end in sorted(spans, reverse=True)[:MAX_EXAMPLES]],
        })
        apps = set(pattern)
        for other in list(found):
            if apps & set(other):
                found[other] = occurrences(other)
                if len(found[other]) < MIN_TIMES:
                    del found[other]
    return result


def _iso(stamp: float) -> str:
    return datetime.fromtimestamp(stamp, UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


__all__ = ["MEANING", "repeated_passages"]
