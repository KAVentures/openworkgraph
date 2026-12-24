"""An AI asking about one day gets the day in order, on the person's clock."""
from __future__ import annotations

import os
import time
from datetime import UTC, datetime, timedelta

import pytest

from mcp_server.day_timeline import day_timeline, days_summary
from mcp_server.goal_period import days_covered, named_period
from mcp_server.local_time import bound, localize, on_local_clock

START = datetime(2026, 12, 16, 9, 0, tzinfo=UTC)


@pytest.fixture
def stockholm(monkeypatch):
    if not hasattr(time, "tzset"):
        pytest.skip("this system cannot change its time zone for one process")
    before = os.environ.get("TZ")
    monkeypatch.setenv("TZ", "Europe/Stockholm")
    time.tzset()
    yield
    monkeypatch.undo()
    assert os.environ.get("TZ") == before
    time.tzset()


def row(minute: float, title: str, seconds: float, *, app: str = "Word", source: str = "desktop",
        kind: str = "focus_span") -> dict:
    at = START + timedelta(minutes=minute)
    return {"event_id": f"{minute}-{title}", "observed_at": at.isoformat(), "app": app, "window_title": title,
            "duration_seconds": seconds, "source": source, "event_type": kind}


def entries(rows: list[dict]) -> list[dict]:
    (day,) = day_timeline(rows, complete=True)["days"]
    return day["in_order"]


def test_a_glance_is_named_inside_the_work_it_interrupted():
    first, second = entries([row(0, "Plan.docx", 600), row(10, "Inbox", 40, app="Outlook"),
                             row(10.7, "Plan.docx", 600), row(25, "Budget.xlsx", 900, app="Excel")])
    assert (first["window_title"], first["minutes"]) == ("Plan.docx", 20)
    assert first["glanced_at"] == [{"window_title": "Inbox"}]
    assert second["window_title"] == "Budget.xlsx" and "glanced_at" not in second


def test_the_same_file_after_other_work_is_a_new_stretch():
    titles = [e["window_title"] for e in entries([row(0, "Plan.docx", 600), row(10, "Budget.xlsx", 600, app="Excel"),
                                                  row(20, "Plan.docx", 600)])]
    assert titles == ["Plan.docx", "Budget.xlsx", "Plan.docx"]


def test_brief_visits_between_other_work_are_not_lost():
    middle = entries([row(0, "Plan.docx", 600), row(10, "Inbox", 40, app="Outlook"),
                      row(11, "Budget.xlsx", 600, app="Excel")])[1]
    assert middle["brief_visits"] == [{"window_title": "Inbox"}]


def test_agent_work_is_marked_and_claims_no_minutes():
    last = entries([row(0, "Plan.docx", 600),
                    row(20, "AI agent edited Plan.docx", 0, app="AI agent", source="agent", kind="agent_tool_call")])[-1]
    assert last["by_ai_agent"] is True and "minutes" not in last


def test_around_a_moment_keeps_only_what_is_next_to_it():
    rows = [row(10 * n, f"File {n}.docx", 600) for n in range(20)]
    near = day_timeline(rows, complete=True, around=START + timedelta(minutes=101))
    names = [e["window_title"] for e in near["days"][0]["in_order"]]
    assert names == [f"File {n}.docx" for n in range(7, 16)]


def test_an_unread_or_long_period_gets_no_timeline():
    rows = [row(0, "Plan.docx", 600)]
    assert day_timeline(rows, complete=False) is None
    assert day_timeline([row(1440 * day, "Plan.docx", 600) for day in range(3)], complete=True) is None
    assert day_timeline([], complete=True) is None


def test_a_submitted_form_is_named_in_the_stretch_it_happened_in():
    sent = row(5, "Renewal reply", 0, app="Chrome", kind="browser_submit")
    first, second = entries([row(0, "Renewal request", 600, app="Chrome"), {**sent, "target_label": "Send"},
                             row(30, "Plan.docx", 600)])
    assert first["submitted"] == [{"window_title": "Renewal reply", "target_label": "Send"}]
    assert "submitted" not in second
    [alone] = entries([sent])
    assert alone["submitted"][0]["target_label"] == "a form"


def test_a_week_is_summed_up_per_day():
    rows = [row(1440 * day, f"File {day}.docx", 600) for day in range(5)]
    rows += [row(1440 + 20, "Budget.xlsx", 3000, app="Excel"), row(1440 + 80, "Inbox", 30, app="Outlook"),
             row(1440 + 90, "AI agent edited B", 0, app="AI agent", source="agent", kind="agent_tool_call")]
    week = days_summary(rows, complete=True)
    assert [day["day"][:3] for day in week["days"]] == ["Wed", "Thu", "Fri", "Sat", "Sun"]
    thursday = week["days"][1]
    assert [(t["window_title"], t["minutes"]) for t in thursday["in_order_of_first_use"]] == [
        ("File 1.docx", 10), ("Budget.xlsx", 50)]
    assert thursday["other_titles"] == 1 and thursday["by_ai_agent"] == [{"window_title": "AI agent edited B"}]
    assert days_summary(rows, complete=False) is None and days_summary(rows[:2], complete=True) is None


def test_the_day_and_the_times_are_the_persons_own(stockholm):
    late = row(14 * 60 + 30, "Plan.docx", 600)  # 23:30 UTC on the 16th
    (day,) = day_timeline([late], complete=True)["days"]
    assert day["day"] == "Thursday 2026-12-17"
    assert day["in_order"][0]["from"] == "00:30"


def test_dates_and_times_without_a_zone_mean_local_time(stockholm):
    assert bound("2026-12-16") == "2026-12-15T23:00:00+00:00"
    assert bound("2026-12-16", end=True) == "2026-12-16T22:59:59.999999+00:00"
    assert bound("2026-07-01T15:00") == "2026-07-01T13:00:00+00:00"  # summer time
    assert bound("2026-12-16T15:00:00Z") == "2026-12-16T15:00:00Z"
    assert bound("not a date") == "not a date" and bound(None) is None
    assert days_covered("2026-12-16", "2026-12-16") == "Wednesday 2026-12-16 (local time)"


def test_replies_carry_local_times_with_their_offset(stockholm):
    reply = on_local_clock({"rows": [{"observed_at": "2026-12-16T09:05:00Z", "window_title": "2026-12-16T09:05:00Z"}]})
    assert reply["rows"][0] == {"observed_at": "2026-12-16T10:05:00+01:00", "window_title": "2026-12-16T09:05:00Z"}
    assert "local time" in reply["clock"]
    assert localize({"until": "2026-12-16"}) == {"until": "2026-12-16"}


def test_today_is_the_local_day(stockholm):
    today = datetime.now().astimezone().date()
    assert named_period("what did I do today?") == (today, today)


def test_utc_computers_see_no_change(monkeypatch):
    if not hasattr(time, "tzset"):
        pytest.skip("this system cannot change its time zone for one process")
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    reply = {"observed_at": "2026-12-16T09:05:00Z"}
    assert on_local_clock(reply) is reply
    assert bound("2026-12-16", end=True) == "2026-12-16"
    monkeypatch.undo()
    time.tzset()
