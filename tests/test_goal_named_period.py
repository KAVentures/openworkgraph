from __future__ import annotations

from datetime import date

import pytest

from mcp_server.goal_period import named_period, period_hint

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


def test_goal_search_offers_the_call_only_when_no_dates_were_given(monkeypatch):
    from mcp_server import compact

    reads = []
    monkeypatch.setattr(compact.core, "_begin", lambda _name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda _name, value: value)
    monkeypatch.setattr(compact.secure_runtime, "secure_get",
                        lambda path, params=None: reads.append((path, params)) or {"rows": [], "has_more": False})
    found = compact.get_goal_context("Which file was I in yesterday?", scope="all")
    assert next(iter(found)) == "named_period" and found["named_period"]["tool"] == "get_workflow_trace"
    assert all(not (params or {}).get("since") for _path, params in reads)
    assert "named_period" not in compact.get_goal_context("Which file was I in yesterday?", since="2026-12-01")
    assert "named_period" not in compact.get_goal_context("Prepare the supplier audit")
