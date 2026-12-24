"""An empty current recording must not read as "it did not happen", and widening must respect permission."""
from __future__ import annotations

import types

import pytest

from mcp_server import compact
from mcp_server.history_guard import install_history_guard

RUN_STARTED = "2026-12-18T08:00:00+00:00"
OLD = [{"event_id": f"old-{n}", "observed_at": f"2026-12-{day}T10:00:00+00:00", "app": "Word", "event_type": "app_focus",
        "window_title": f"Kestrel incident timeline {n}.docx - Word", "duration_seconds": 60, "keypress_count": 0,
        "click_count": 3, "foreground_seconds": 0} for n, day in enumerate((14, 15))]
NEW = {"event_id": "new", "observed_at": "2026-12-18T09:00:00+00:00", "app": "Excel", "event_type": "app_focus",
       "window_title": "Budget.xlsx - Excel", "duration_seconds": 60}


@pytest.fixture
def owg(monkeypatch):
    """The real tools and the real permission guard over a tiny in-memory store."""
    state = {"grant": {"mode": "all_saved"}, "rows": [*OLD, NEW], "traces": []}

    def server(path, params=None):
        params = params or {}
        if path == "/v1/history/ai-access":
            return {"access": state["grant"]}
        if path == "/v1/capture/status":
            return {"run_started_at": RUN_STARTED}
        assert path == "/v1/workflow-trace"
        state["traces"].append(params)
        since = params.get("since") or (RUN_STARTED if params["scope"] == "current" else "")
        rows = [r for r in state["rows"] if since <= r["observed_at"] <= (params.get("until") or "9")
                and str(params.get("query") or "").lower() in r["window_title"].lower()]
        if params["order"] == "newest":
            rows.reverse()
        return {"rows": rows, "returned": len(rows), "total": len(rows), "has_more": False}

    guarded = types.SimpleNamespace(secure_get=server)
    install_history_guard(guarded)
    monkeypatch.setattr(compact.secure_runtime, "secure_get", guarded.secure_get)
    monkeypatch.setattr(compact.core, "_begin", lambda name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda name, result: result)
    return state


def _ids(result):
    if "examples" in result:
        return sorted({e["event_id"] for x in result["examples"] for e in x["events"]})
    return [row["event_id"] for row in result["rows"]]


def test_trace_searches_shared_history_when_the_current_recording_has_no_match(owg):
    result = compact.get_workflow_trace(query="kestrel")
    assert _ids(result) == ["old-1", "old-0"]
    assert "earlier work" in result["scope_hint"]


def test_goal_search_does_the_same_and_reports_the_scope(owg):
    result = compact.get_goal_context("Which Kestrel incident document was I writing yesterday?")
    assert _ids(result) == ["old-0", "old-1"]
    assert result["scope_used"] == "all" and "earlier work" in result["scope_hint"]
    assert "yesterday" not in {t.get("query") for t in owg["traces"]}


def test_a_match_in_the_current_recording_is_not_widened(owg):
    assert _ids(compact.get_workflow_trace(query="budget")) == ["new"]
    goal = compact.get_goal_context("Continue the budget sheet")
    assert _ids(goal) == ["new"] and goal["scope_used"] == "current"
    assert "scope_hint" not in goal
    owg["traces"].clear()
    compact.get_goal_context("budget xlsx")  # every word found: no need to look further
    assert {t["scope"] for t in owg["traces"]} == {"current"}


def test_one_shared_word_today_does_not_hide_older_work_that_shares_them_all(owg):
    owg["rows"].append({**NEW, "event_id": "weak", "window_title": "Kestrel checklist.docx - Word"})
    goal = compact.get_goal_context("Kestrel incident timeline")
    assert goal["scope_used"] == "all" and "matched more of the goal" in goal["scope_hint"]
    assert goal["examples"][0]["anchor_event_id"].startswith("old-")
    owg["grant"] = {"mode": "off"}  # not shared: only today's weaker match may be seen
    goal = compact.get_goal_context("Kestrel incident timeline")
    assert _ids(goal) == ["new", "weak"] and goal["scope_used"] == "current"


def test_a_guessed_moment_says_which_history_was_searched_instead(owg):
    guess = {"since": "2026-12-18T16:00:00+00:00", "until": "2026-12-18T16:30:00+00:00"}
    assert "from any time" in compact.get_goal_context("Budget", **guess)["outside_dates"]["means"]
    owg["grant"] = {"mode": "off"}
    assert "current recording" in compact.get_goal_context("Budget", **guess)["outside_dates"]["means"]


def test_a_day_shown_in_order_is_not_called_no_match(owg):
    result = compact.get_goal_context("start of the day", since="2026-12-18", until="2026-12-18")
    assert result["day_timeline"]["days"] and result["status"] == "see_days_shown"
    assert "say that it is not known" in result["status_means"] and "no_relevant_match_means" not in result
    empty = compact.get_goal_context("start of the day", since="2026-12-10", until="2026-12-10")
    assert empty["status"] == "no_recorded_evidence" or empty["status"] == "no_relevant_match"


@pytest.mark.parametrize("call", [
    lambda: compact.get_workflow_trace(query="kestrel"),
    lambda: compact.get_goal_context("Kestrel incident timeline"),
])
def test_history_that_is_not_shared_stays_hidden_and_the_answer_says_so(owg, call):
    owg["grant"] = {"mode": "off"}
    result = call()
    assert _ids(result) == []
    assert "has not shared saved history" in result["scope_hint"]
    assert "Kestrel" not in str(result)
    assert all(t["since"] >= RUN_STARTED for t in owg["traces"])


def test_only_the_shared_range_is_searched(owg):
    owg["grant"] = {"mode": "selected_range", "since": "2026-12-15T00:00:00+00:00", "until": "2026-12-16T00:00:00+00:00"}
    assert _ids(compact.get_workflow_trace(query="kestrel")) == ["old-1"]
    assert _ids(compact.get_goal_context("Kestrel incident timeline")) == ["old-1"]


def test_a_requested_period_is_never_replaced_by_another(owg):
    result = compact.get_workflow_trace(since="2026-12-16", until="2026-12-16", query="kestrel")
    assert _ids(result) == [] and "scope_hint" not in result
    assert compact.get_goal_context("Kestrel incident timeline", since="2026-12-16")["scope_used"] == "current"


def test_no_match_anywhere_is_not_presented_as_proof(owg):
    assert "does not show the work did not happen" in compact.get_workflow_trace(query="brightwater")["scope_hint"].replace("\n", " ")


def test_compact_rows_leave_out_only_zero_counters(owg):
    row = compact.get_workflow_trace(query="kestrel")["rows"][0]
    assert row["click_count"] == 3 and row["duration_seconds"] == 60
    assert not {"keypress_count", "foreground_seconds"} & set(row)
    assert compact.get_workflow_trace(query="kestrel", detail="rich")["rows"][0]["keypress_count"] == 0


def test_a_run_that_has_recorded_nothing_yet_still_searches_shared_history(owg):
    owg["rows"] = OLD  # OWG was just started
    result = compact.get_goal_context("Kestrel incident timeline")
    assert _ids(result) == ["old-0", "old-1"] and result["scope_used"] == "all"
    owg["grant"] = {"mode": "off"}
    result = compact.get_goal_context("Kestrel incident timeline")
    assert _ids(result) == [] and result["status"] == "no_recorded_evidence"
    assert "has not shared saved history" in result["scope_hint"] and "Kestrel" not in str(result["examples"])


def test_words_about_syncing_are_only_for_the_hosted_service(owg):
    owg["rows"] = []
    assert "synced" not in str(compact.get_goal_context("Kestrel incident timeline"))
