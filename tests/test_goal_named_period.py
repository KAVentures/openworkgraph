from __future__ import annotations

from datetime import date

import pytest

from mcp_server.goal_period import day_words, days_covered, named_period, period_hint

TODAY = date(2026, 12, 18)  # a Friday


@pytest.mark.parametrize("goal, first, last", [
    ("Which file was I in at three o'clock yesterday afternoon?", "2026-12-17", "2026-12-17"),
    ("What did I open this morning?", "2026-12-18", "2026-12-18"),
    ("What did I do on Wednesday 9 December?", "2026-12-09", "2026-12-09"),
    ("What did I do on December 9th, 2025?", "2025-12-09", "2025-12-09"),
    ("What did I do on 2026-12-01?", "2026-12-01", "2026-12-01"),
    ("What did I do on 24 December?", "2025-12-24", "2025-12-24"),
    ("What did I start after the review on Monday?", "2026-12-14", "2026-12-14"),
    ("What did I do on Friday?", "2026-12-11", "2026-12-11"),
    ("Which cost plan did I look at last week?", "2026-12-07", "2026-12-13"),
    ("What have I done this week?", "2026-12-14", "2026-12-18"),
])
def test_a_named_time_becomes_dates(goal, first, last):
    assert named_period(goal, TODAY) == (date.fromisoformat(first), date.fromisoformat(last))


@pytest.mark.parametrize("goal", [
    "Prepare the supplier audit", "Plan for 2027-01-05", "What about 31 November?",
    "Prepare 24 December 2026",
])
def test_no_time_that_has_started_gives_no_hint(goal):
    assert period_hint(goal, TODAY) is None


@pytest.mark.parametrize("since, until, expected", [
    ("2026-12-12", "2026-12-12", "Saturday 2026-12-12 (UTC)"),
    ("2026-12-14", "2026-12-18", "Monday 2026-12-14 to Friday 2026-12-18 (UTC)"),
    ("2026-12-13T23:30:00-02:00", "2026-12-14T09:00:00Z", "Monday 2026-12-14 (UTC)"),
    ("2026-12-14", None, "from Monday 2026-12-14 (UTC)"),
    (None, "2026-12-14", None),
    ("last Monday", None, None),
])
def test_a_reply_names_the_weekdays_it_covers(since, until, expected):
    assert days_covered(since, until) == expected


@pytest.mark.parametrize("since, until, expected", [
    ("Monday", "Monday", ("2026-12-14", "2026-12-14")),
    ("yesterday", "today", ("2026-12-17", "2026-12-18")),
    ("last week", "last week", ("2026-12-07", "2026-12-13")),
    ("9 December", "9 December", ("2026-12-09", "2026-12-09")),
    ("9 December 2026", "9th of December", ("2026-12-09", "2026-12-09")),
    ("12:00", "Aldgrove clinic intro call", ("12:00", "Aldgrove clinic intro call")),
    ("Monday", None, ("2026-12-14", None)),
    ("2026-12-12", "2026-12-12T09:00:00Z", ("2026-12-12", "2026-12-12T09:00:00Z")),
    ("whenever", "", ("whenever", "")),
])
def test_days_can_be_given_in_words(since, until, expected):
    assert day_words(since, until, TODAY) == expected


def test_goal_search_shows_a_named_day_or_week(monkeypatch):
    from mcp_server import compact

    monkeypatch.setattr(compact.core, "_begin", lambda _name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda _name, value: value)
    monkeypatch.setattr(compact.secure_runtime, "secure_get",
                        lambda path, params=None: {"rows": [], "has_more": False})
    found = compact.get_goal_context("Which file was I in yesterday?", scope="all")
    assert list(found)[:2] == ["days_covered", "day_timeline"] and found["day_timeline"]["days"] == []
    assert "Nothing was recorded" in found["day_timeline"]["means"] and "named_period" not in found
    week = compact.get_goal_context("Which cost plan did I look at last week?", scope="all")
    assert "Monday" in week["days_covered"] and "Nothing was recorded" in week["day_timeline"]["means"]
    given = compact.get_goal_context("Which file did I use?", since="yesterday", until="yesterday")
    assert list(given)[:2] == ["days_covered", "day_timeline"]  # a day given as dates is answered like a named one
    assert "named_period" not in compact.get_goal_context("Which file was I in yesterday?", since="2026-12-01")
    assert "named_period" not in compact.get_goal_context("Prepare the supplier audit")


def test_no_tool_text_holds_a_real_date_a_model_could_copy():
    # A small model answered "this morning" by asking for the example date in the tool's own description.
    import asyncio
    import json
    import re

    from mcp_server import compact

    dated = re.compile(r"\b20\d\d-\d\d-\d\d|\b\d{1,2} (?:January|February|March|April|May|June|July|August|"
                       r"September|October|November|December)\b")
    tools = asyncio.run(compact.mcp.list_tools())
    assert "get_workflow_trace" in {tool.name for tool in tools}
    assert not {tool.name: found for tool in tools
                if (found := dated.findall(json.dumps(tool.model_dump(mode="json"), ensure_ascii=False)))}
