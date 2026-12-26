"""A number that names one thing, such as an order, leads goal search to that thing; years and amounts do not."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from gateway.goal_context import build_goal_context
from gateway.goal_numbers import goal_numbers, numbers_in
from mcp_server import compact

START = datetime(2026, 12, 1, 9, tzinfo=timezone.utc)


@pytest.mark.parametrize("goal, numbers, said", [
    ("Why did order 7139 go from delivery to pick-up?", ["7139"], ["7139"]),
    ("Order 7139: why was it cancelled?", ["7139"], ["7139"]),
    ("Were invoices 455, 456 and 457 paid?", ["455", "456", "457"], ["455", "456", "457"]),
    ("Varför ändrades offert nr 912?", ["912"], ["912"]),
    ("Was ist mit Rechnung 3420 passiert?", ["3420"], ["3420"]),
    ("Follow up ticket #4412", ["4412"], ["4412"]),
    ("What happened with 7139?", ["7139"], []),  # may be anything, so nothing is claimed about it
    ("Order 300 valves from Dahl", [], []),
    ("Send 1500 flyers to the office", [], []),
    ("Pay invoice 500 kr", [], []),
    ("Which invoices 2025 are open?", [], []),
    ("What did I do in 2025?", [], []),
    ("Budget of 11,200 for order handling", [], []),
    ("What did I do on 2026-12-01 at 10:300?", [], []),
])
def test_which_numbers_name_something(goal, numbers, said):
    assert goal_numbers(goal) == (numbers, said)


@pytest.mark.parametrize("title, named", [
    ("Order 7139 Corell - Varuflow", True), ("SO7139", True), ("invoice_7139.pdf", True), ("INV-2026-7139", True),
    ("Order 17139", False), ("Order 71390", False), ("7139.50 kr", False), ("7,139", False), ("a7139f", False), (None, False)])
def test_a_title_names_the_whole_number(title, named):
    assert numbers_in(["7139"], title) == ({"7139"} if named else set())


def _row(n, minute, title, session="s"):
    return {"event_id": f"e{n}", "observed_at": (START + timedelta(minutes=minute)).isoformat(), "app": "Google Chrome",
            "window_title": title, "event_type": "browser_submit", "duration_seconds": 0, "source": "desktop",
            "session_id": session, "metadata": {}}


# One old order, looked up twice on one day, and many newer ones whose titles share more words with the question.
ROWS = [_row(1, 0, "Order 7139 Corell"), _row(2, 60, "Order 7139 Corell"),
        *(_row(n, n * 1440, f"Order {7200 + n} delivery to pick-up", f"s{n}") for n in range(3, 12))]


def test_the_thing_itself_comes_first_even_against_newer_work_with_more_shared_words():
    goal = "Why did order 7139 go from delivery to pick-up?"
    found = build_goal_context(goal, ROWS, numbers=goal_numbers(goal)[0])
    titles = [example["events"][0]["window_title"] for example in found["examples"]]
    assert [title == "Order 7139 Corell" for title in titles] == [True, True, False, False]
    assert found["examples"][0]["relevance"]["matched_goal_words"][0] == "7139"
    assert "7139" in found["examples"][2]["relevance"]["unmatched_goal_words"]


def test_a_number_alone_is_enough_to_find_it():
    found = build_goal_context("7139", ROWS, numbers=["7139"])
    assert found["status"] == "possible_matches" and found["returned"] == 2
    assert build_goal_context("7139", ROWS)["status"] == "insufficient_goal_terms"  # the hosted service is unchanged


@pytest.fixture
def service(monkeypatch):
    """The current recording holds the newer orders; the old one is in shared history."""
    asked = []

    def get(path, params=None):
        if path != "/v1/workflow-trace":
            return {}
        asked.append(params)
        query = str(params.get("query") or "").casefold()
        rows = [row for row in (ROWS[2:] if params.get("scope") == "current" else ROWS)
                if all(word in row["window_title"].casefold() for word in query.split())]
        limit = int(params["limit"])
        return {"rows": rows[::-1][:limit], "has_more": len(rows) > limit, "next_cursor": None}

    monkeypatch.setattr(compact.secure_runtime, "secure_get", get)
    monkeypatch.setattr(compact.core, "_begin", lambda name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda name, result: result)
    return asked


def test_goal_search_looks_the_number_up_and_reaches_shared_history_for_it(service):
    reply = compact.get_goal_context("Why did order 7139 go from delivery to pick-up?", event_limit=4)
    assert reply["scope_used"] == "all" and reply["examples"][0]["events"][0]["window_title"] == "Order 7139 Corell"
    assert reply["windows"]["matching"][0]["window_title"] == "Order 7139 Corell"
    assert reply["keywords_searched"][0] == "7139" and "name_check" not in reply
    assert any(params.get("query") == "7139" for params in service)


def test_goal_search_says_when_the_number_is_not_recorded(service):
    reply = compact.get_goal_context("Why was order 9999 cancelled?", scope="all")
    assert reply["name_check"]["not_found"] == ["9999"] and next(iter(reply)) == "name_check"
    assert "name_check" not in compact.get_goal_context("What happened with 9999?", scope="all")


def test_a_number_can_come_from_related_words(service):
    reply = compact.get_goal_context("Continue the Corell job", related_words=["7139"], scope="all")
    assert reply["examples"][0]["events"][0]["window_title"] == "Order 7139 Corell"


def test_a_goal_without_a_number_asks_and_answers_as_before(service):
    reply = compact.get_goal_context("How do I change an order to pick-up in 2026?", scope="all")
    assert "2026" not in reply["keywords_searched"] and not any("2026" in str(params.get("query")) for params in service)
