"""The windows a goal's words were found in, and what the caller can learn from them for the next call."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from mcp_server import compact
from mcp_server.goal_windows import goal_windows, related

START = datetime(2026, 12, 1, 9, tzinfo=timezone.utc)


def _row(day, minute, title, app="Google Chrome", **extra):
    at = START + timedelta(days=day, minutes=minute)
    return {"event_id": f"{day}-{minute}", "observed_at": at.isoformat(), "app": app, "window_title": title, "event_type": "focus_span", **extra}


ROWS = [row for day in range(3) for row in (
    _row(day, 0, "Fahrzeugschwingungen.pdf - Google Chrome"), _row(day, 3, "(2) Exercise sheet - Google Chrome"), _row(day, 5, "Notes.docx", "Word"),
    _row(day, 6, "secret", "Excluded"), _row(day, 7, "Agent run", source="agent"), _row(day, 90, "News"))] + [_row(0, 4, "Seen once")]


def _around(start, end):
    return [row for row in ROWS if start <= datetime.fromisoformat(row["observed_at"]) <= end]


def test_matching_windows_and_what_was_open_beside_them():
    found = goal_windows(ROWS, lambda title: int("schwingung" in title.casefold()), _around)
    assert [(w["window_title"], w["days"], w["last"]) for w in found["matching"]] == [("Fahrzeugschwingungen.pdf", 3, "2026-12-03")]
    assert [(w["window_title"], w["occasions"]) for w in found["often_open_nearby"]] == [("Exercise sheet", 3), ("Notes.docx", 3)]


def test_no_match_asks_for_the_words_only_the_ai_can_know():
    found = goal_windows(ROWS, lambda title: 0, _around)
    assert list(found) == ["means"] and "related_words" in found["means"]


def test_related_words_are_bounded():
    assert related(None) == [] and related([" vehicle   dynamics ", "vehicle dynamics"]) == ["vehicle dynamics"]
    for wrong in (["ab"], ["x" * 61], ["word"] * 9, "word", [3]):
        with pytest.raises(ValueError, match="related_words"):
            related(wrong)


def test_the_tool_looks_up_related_words_within_the_same_limits(monkeypatch):
    asked = []

    def server(path, params=None):
        if path != "/v1/workflow-trace":
            return {}
        asked.append(params)
        query = params.get("query")
        return {"rows": [row for row in ROWS if not query or query.casefold() in row["window_title"].casefold()], "has_more": False}

    monkeypatch.setattr(compact.secure_runtime, "secure_get", server)
    monkeypatch.setattr(compact.core, "_begin", lambda name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda name, result: result)
    reply = compact.get_goal_context("Continue the vibration course", related_words=["Fahrzeugschwingungen"], scope="all", since="2026-12-01")
    assert reply["windows"]["matching"][0]["window_title"] == "Fahrzeugschwingungen.pdf"
    assert "Fahrzeugschwingungen" in reply["keywords_searched"] and reply["status"] == "possible_matches"
    assert {params["scope"] for params in asked} == {"all"}
    with pytest.raises(compact.ToolError, match="related_words"):
        compact.get_goal_context("Continue the vibration course", related_words=["no"])
