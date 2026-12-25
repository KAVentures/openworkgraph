"""Which windows a goal's words were found in, and what was often open beside them.

People name a project in one language and its files in another. The connected AI knows both, so it can pass the other
words; what it cannot know is what this person calls things. These lists show it, for the next call.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Callable, Iterable

from shared.core.browser_utils import is_browser_app, page_title

from .local_time import parse

MAX_RELATED, MAX_RELATED_CHARS = 8, 60
MATCHING, NEARBY = 15, 12
PLACES, NEAR = 8, timedelta(minutes=8)  # stretches of work read around matches, and how far to each side
MEANS = ("windows whose titles share words with the goal, and windows open within minutes of them on several occasions. Nearby "
         "is not proof of the same work. If titles use other words or another language for this, call again with those "
         "as related_words.")
NOTHING = ("No title shares a word with the goal. People often name files, courses, customers and tools differently from how they "
           "describe the work. Call again with related_words: synonyms, the other languages this person works in, "
           "names of tools, files, sites or people it could involve.")


def related(words: list[str] | None) -> list[str]:
    if words is None:
        return []
    if not isinstance(words, list) or len(words) > MAX_RELATED or not all(
            isinstance(word, str) and 3 <= len(word.strip()) <= MAX_RELATED_CHARS for word in words):
        raise ValueError(f"related_words must be a list of at most {MAX_RELATED} words or short phrases, each 3 to {MAX_RELATED_CHARS} characters")
    return list(dict.fromkeys(" ".join(word.split()) for word in words))


def _window(row: dict[str, Any]) -> tuple[str, str] | None:
    app, title = str(row.get("app") or ""), " ".join(str(row.get("window_title") or "").split())
    title = page_title(title) if is_browser_app(app) else title
    return (app, title[:140]) if title and app not in {"Excluded", "Away"} and row.get("source") != "agent" else None


def _places(times: Iterable[datetime]) -> list[datetime]:
    """Moments spread over different days first, so one long afternoon does not speak for the whole project."""
    by_day: dict[str, list[datetime]] = defaultdict(list)
    for at in sorted(times, reverse=True):
        day = by_day[f"{at.astimezone():%Y-%m-%d}"]
        if not day or day[-1] - at > 2 * NEAR:
            day.append(at)
    longest = max(map(len, by_day.values()), default=0)
    return [day[n] for n in range(longest) for day in by_day.values() if n < len(day)][:PLACES]


def goal_windows(rows: list[dict[str, Any]], matches: Callable[[str], int],
                 around: Callable[[datetime, datetime], list[dict[str, Any]]]) -> dict[str, Any]:
    found: dict[tuple[str, str], dict[str, Any]] = {}
    moments: dict[tuple[str, str], list[datetime]] = defaultdict(list)
    for row in rows:
        window, at = _window(row), parse(row.get("observed_at"))
        if window is None or at is None or not (words := matches(window[1])):
            continue
        found.setdefault(window, {"words": words})
        moments[window].append(at)
    if not found:
        return {"means": NOTHING}

    def shown(window: tuple[str, str], times: list[datetime], **more: Any) -> dict[str, Any]:
        return {"app": window[0], "window_title": window[1], **more, "last": f"{max(times).astimezone():%Y-%m-%d}"}

    order = sorted(found, key=lambda window: (-found[window]["words"], -len(moments[window]), window))
    best = found[order[0]]["words"]
    # Only the windows that match best say where the work was: one common word would lead anywhere.
    places = _places(at for window in order if found[window]["words"] == best for at in moments[window])
    beside: dict[tuple[str, str], set[datetime]] = defaultdict(set)
    for place in places:
        for row in around(place - NEAR, place + NEAR):
            window = _window(row) if isinstance(row, dict) else None
            if window is not None and window not in found:
                beside[window].add(place)
    often = sorted((window for window, seen in beside.items() if len(seen) >= 2), key=lambda window: (-len(beside[window]), window))
    return {
        "matching": [shown(window, moments[window], days=len({f"{at.astimezone():%j}" for at in moments[window]})) for window in order[:MATCHING]],
        **({"matching_not_shown": len(order) - MATCHING} if len(order) > MATCHING else {}),
        "often_open_nearby": [shown(window, list(beside[window]), occasions=len(beside[window])) for window in often[:NEARBY]],
        "occasions_read": len(places), "means": MEANS,
    }


__all__ = ["goal_windows", "related"]
