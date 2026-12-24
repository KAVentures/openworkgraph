"""Turn the day or week a question names into dates for the chronological trace.

Goal search matches words in titles, so "which file was I in yesterday?" finds
nothing by itself. English only. Days are the computer's local days.
It suggests a call; it never reads anything.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from .local_time import zone

_DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_MONTH = (r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?"
          r"|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
_DAY_MONTH = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?(?: of)? {_MONTH}\b(?:,? (\d{{4}}))?")
_MONTH_DAY = re.compile(rf"\b{_MONTH} (\d{{1,2}})(?:st|nd|rd|th)?\b(?:,? (\d{{4}}))?")
_ISO_VALUE = re.compile(r"\s*\d{4}-\d{2}-\d{2}")
_ISO = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")


def named_period(goal: str, today: date | None = None) -> tuple[date, date] | None:
    """First and last day a question names, or None when it names none that has started."""
    today = today or datetime.now().astimezone().date()
    text = " ".join(goal.lower().split())
    try:
        if iso := _ISO.search(text):
            day = date.fromisoformat(iso[0])
            return (day, day) if day <= today else None
        for pattern, day_group, month_group in ((_DAY_MONTH, 1, 2), (_MONTH_DAY, 2, 1)):
            if found := pattern.search(text):
                year = int(found[3] or today.year)
                day = date(year, _MONTHS.index(found[month_group][:3]) + 1, int(found[day_group]))
                if day > today and not found[3]:
                    day = day.replace(year=year - 1)
                return (day, day) if day <= today else None
    except ValueError:  # 31 November
        return None
    monday = today - timedelta(days=today.weekday())
    if re.search(r"\b(last|previous) week\b", text):
        return monday - timedelta(days=7), monday - timedelta(days=1)
    if "yesterday" in text:
        return today - timedelta(days=1), today - timedelta(days=1)
    if re.search(r"\b(today|this (morning|afternoon|evening))\b", text):
        return today, today
    for number, name in enumerate(_DAYS):
        if re.search(rf"\b{name}\b", text):
            day = today - timedelta(days=(today.weekday() - number) % 7 or 7)
            return day, day
    return (monday, today) if re.search(r"\bthis week\b", text) else None


def days_covered(since: str | None, until: str | None) -> str | None:
    """Name the weekdays a trace call asked for, so a wrongly worked out date is noticed."""
    names = []
    for value in (since, until):
        if not value:
            continue
        try:
            moment = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
        day = moment.astimezone().date() if moment.tzinfo else moment.date()
        names.append(f"{_DAYS[day.weekday()].capitalize()} {day.isoformat()}")
    if not since:
        return None
    clock = "UTC" if zone() == "UTC" else "local time"
    if not until:
        return f"from {names[0]} ({clock})"
    return f"{names[0]} ({clock})" if names[0] == names[1] else f"{names[0]} to {names[1]} ({clock})"


EMPTY_PERIOD_HINT = (
    "Nothing matched for these dates. If days_covered is not the day the question means, call again with the day in "
    "words as both since and until, for example 'Monday' or 'yesterday'. Do not work out the date yourself."
)


def day_words(since: str | None, until: str | None, today: date | None = None) -> tuple[str | None, str | None]:
    """Accept "Monday", "9 December" or "last week" as since and until. ISO dates and times, and anything that
    names no day, are passed on unchanged."""
    def resolve(value: str | None, end: int) -> str | None:
        if not value or _ISO_VALUE.match(value) or (period := named_period(value, today)) is None:
            return value
        return period[end].isoformat()
    return resolve(since, 0), resolve(until, 1)


def period_hint(goal: str, today: date | None = None) -> dict[str, object] | None:
    if (period := named_period(goal, today)) is None:
        return None
    return {
        "why": "Goal search matches words, not times. To see what happened then, make this call; "
               "its period_overview adds up the whole period. Days are " + ("UTC." if zone() == "UTC" else "local."),
        "tool": "get_workflow_trace",
        "arguments": {"since": period[0].isoformat(), "until": period[1].isoformat()},
    }
