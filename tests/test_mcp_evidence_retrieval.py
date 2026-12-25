"""What an AI reads through the MCP evidence tools: every event once, no silent cuts, rare failures findable.

The tools and the trace query are the real ones over a temporary database; only the HTTP hop between them is left
out. The last test starts the real service and a real MCP client on a short synthetic history.
"""
from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta

import pytest

from mcp_server import compact
from server import db
from server.mcp_trace import workflow_trace
from shared.exception_hint import STEMS, looks_exceptional

START = datetime(2026, 9, 1, 8, tzinfo=UTC)
WINDOW = {"scope": "all", "since": "2026-08-01T00:00:00Z", "until": "2026-12-01T00:00:00Z"}


def _event(event_id, title, minute=0, *, app="Microsoft Word", kind="screen_click", session="s", **metadata):
    return {"event_id": event_id, "observed_at": (START + timedelta(minutes=minute)).isoformat(), "device_id": "d",
            "session_id": session, "source": "agent" if kind.startswith("agent_") else "desktop", "app": app,
            "window_title": title, "event_type": kind, "duration_seconds": 0, "metadata": metadata}


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()

    def service(path, params=None):
        assert path == "/v1/workflow-trace"
        return workflow_trace(**params)

    monkeypatch.setattr(compact.secure_runtime, "secure_get", service)
    monkeypatch.setattr(compact.core, "_begin", lambda name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda name, result: result)
    return db.insert_events


def _pages(order, *, limit=7, after_first=None, **extra):
    page = workflow_trace(**WINDOW, order=order, limit=limit, **extra)
    pages = [page]
    if after_first:
        after_first()
    while page["has_more"]:
        page = workflow_trace(**WINDOW, order=order, limit=limit, cursor=page["next_cursor"])
        pages.append(page)
    return pages


@pytest.mark.parametrize("order", ["oldest", "newest"])
def test_rows_stored_behind_the_reader_are_counted_and_never_silently_missing(store, order):
    store([_event(f"e{n}", "Plan", n // 10) for n in range(30)])  # ten rows share each timestamp

    def sync():
        store([_event("early", "Plan", -5), _event("late", "Plan", 60), _event("same-time", "Plan", 1)])

    pages = _pages(order, after_first=sync)
    seen = [row["event_id"] for page in pages for row in page["rows"]]
    missed = {"early", "late", "same-time"} - set(seen)
    assert len(seen) == len(set(seen)) and {f"e{n}" for n in range(30)} <= set(seen)
    assert missed == {"early" if order == "oldest" else "late"}
    assert pages[0]["rows_added_behind_cursor"] == 0
    assert pages[-1]["rows_added_behind_cursor"] == 1
    # The same in the exception list, which pages over rows it checks one by one.
    store([_event(f"f{n}", "Upload failed", n) for n in range(9)])
    pages = _pages(order, limit=4, exceptions_only=True, after_first=lambda: store(
        [_event("f-behind", "Upload failed", -9 if order == "oldest" else 90), _event("f-ahead", "Upload failed", 4)]))
    assert pages[-1]["rows_added_behind_cursor"] == 1
    assert len([row for page in pages for row in page["rows"]]) == 10


def test_the_compact_tools_say_when_rows_were_added_behind_the_reader(store):
    store([_event(f"e{n}", f"Plan {n}", n) for n in range(6)])
    trace = compact.get_workflow_trace(**WINDOW, limit=3)
    search = compact.search_work("Plan", limit=3, order="oldest", **WINDOW)
    newest = compact.search_work("Plan", limit=3, **WINDOW)
    assert "rows_added_behind_cursor" not in trace
    store([_event("early", "Plan early", -5)])
    trace = compact.get_workflow_trace(**WINDOW, cursor=trace["next_cursor"], limit=9)
    assert trace["has_more"] is False and trace["rows_added_behind_cursor"] == 1
    search = compact.search_work("Plan", cursor=search["completeness"]["next_cursor"], limit=9, **WINDOW)
    assert search["completeness"]["state"] == "partial_rows_added_while_paging"
    # Newest first, the same row lies ahead of the reader and is simply found.
    newest = compact.search_work("Plan", cursor=newest["completeness"]["next_cursor"], limit=9, **WINDOW)
    assert newest["completeness"]["state"] == "all_lexical_matches_in_window"
    assert "early" in [row["event_id"] for row in newest["trace"]["rows"]]


def test_a_cursor_from_before_an_update_still_works(store):
    from server.mcp_trace import _decode_cursor, _encode_cursor

    store([_event(f"e{n}", "Plan", n) for n in range(5)])
    state = _decode_cursor(workflow_trace(**WINDOW, limit=2)["next_cursor"])
    state.pop("rows_read")
    page = workflow_trace(**WINDOW, limit=9, cursor=_encode_cursor(state))
    assert [row["event_id"] for row in page["rows"]] == ["e2", "e3", "e4"] and page["rows_added_behind_cursor"] == 0


def test_every_word_must_occur_but_not_side_by_side(store):
    store([_event("a", "Supplier invoice from Northwind"), _event("b", "Northwind price list", 1),
           _event("c", "Invoice template", 2), _event("d", "Invoice Northwind", 3, app="SAP GUI")])

    def ids(query):
        return [row["event_id"] for row in workflow_trace(**WINDOW, query=query)["rows"]]

    assert ids("Northwind invoice") == ["a", "d"] and ids("sap northwind") == ["d"]
    assert ids('"Invoice Northwind"') == ["d"] and ids("\u201cinvoice from\u201d northwind") == ["a"]
    assert ids('""') == [], "a query without words must not become the whole history"
    assert ids(" ".join(["invoice"] * 20 + ["Kestrel"])) == [], "a word past the bound is not ignored"
    found = compact.search_work("Northwind invoice", **WINDOW)
    assert found["completeness"]["total_matches"] == 2
    assert found["completeness"]["every_one_of_these_must_occur"] == ["Northwind", "invoice"]


def test_one_search_finds_any_of_several_words(store, monkeypatch):
    from server.mcp_trace import MAX_ALTERNATIVES, too_many_alternatives

    store([_event("a", "Rechnung Northwind"), _event("b", "Invoice Kestrel", 1), _event("c", "Price list | Northwind", 2),
           _event("d", "Go OR no go", 3)])

    def ids(query):
        return [row["event_id"] for row in workflow_trace(**WINDOW, query=query)["rows"]]

    assert ids("invoice|rechnung") == ids("invoice OR rechnung") == ["a", "b"]
    assert ids("invoice|rechnung northwind") == ["a"] and ids('"price list"|kestrel') == ["b", "c"]
    assert ids("list | northwind") == ["c"] and ids('"go or no"') == ids('"go OR no"') == ["d"]
    assert ids('"invoice|rechnung"') == [], "quoted, it is that text"
    assert not too_many_alternatives("|".join(["a"] * MAX_ALTERNATIVES)) and too_many_alternatives("|".join(["a"] * 200))
    assert ids("|".join([f"word{n}" for n in range(MAX_ALTERNATIVES - 1)] + ["kestrel"])) == ["b"]
    found = compact.search_work("invoice|rechnung", **WINDOW)
    assert found["completeness"]["total_matches"] == 2 and "name_check" not in found
    lines = compact.get_workflow_trace(**WINDOW, detail="plain", query="invoice|rechnung")["recording"]
    assert len(lines) == 3 and "Rechnung Northwind" in lines[1] and "Invoice Kestrel" in lines[2]


def test_search_shows_the_newest_match_first_and_a_cursor_keeps_its_order(store):
    store([_event(f"e{n}", f"Plan {n}", n) for n in range(4)])

    def ids(found):
        return [row["event_id"] for row in found["trace"]["rows"]]

    first = compact.search_work("Plan", limit=3, **WINDOW)
    assert ids(first) == ["e3", "e2", "e1"]
    assert ids(compact.search_work("Plan", limit=3, cursor=first["trace"]["next_cursor"], **WINDOW)) == ["e0"]
    first = compact.search_work("Plan", limit=3, order="oldest", **WINDOW)
    assert ids(first) == ["e0", "e1", "e2"]
    assert ids(compact.search_work("Plan", limit=3, cursor=first["trace"]["next_cursor"], **WINDOW)) == ["e3"]


def test_percent_and_underscore_are_characters_not_wildcards(store):
    store([_event("a", "Budget_2026 100% done"), _event("b", "Budget 2026 1000 rows", 1)])
    assert [row["event_id"] for row in workflow_trace(**WINDOW, query="budget_2026")["rows"]] == ["a"]
    assert [row["event_id"] for row in workflow_trace(**WINDOW, query="100%")["rows"]] == ["a"]


def test_a_redacted_name_can_be_searched_together_with_other_words(store, monkeypatch):
    from server import mcp_trace

    store([_event("a", "Invoice for the client"), _event("b", "Contract for the client", 1), _event("c", "Invoice", 2)])
    monkeypatch.setattr(mcp_trace, "_redacted_token_query", lambda word: word == "PERSON_AB12CD")
    monkeypatch.setattr(mcp_trace, "_matches_redacted_token", lambda row, token: "client" in row["window_title"])
    page = workflow_trace(**WINDOW, query="PERSON_AB12CD invoice")
    assert [row["event_id"] for row in page["rows"]] == ["a"] and page["query_mode"] == "redacted_token"


FAILURES = [
    _event("title", "Payment rejected - Fortnox", 1),
    _event("button", "Orders", 2, target={"role": "button", "label": "Undo"}),
    _event("kind", "", 3, app="Codex", kind="agent_run_failed", source="agent"),
    _event("status", "", 4, app="Claude Code", kind="agent_tool_call", source="agent", operation="tool_call",
           status="error"),
    _event("swedish", "Betalningen misslyckades", 5),
]


def test_exceptions_only_lists_every_marked_row_and_nothing_else(store):
    ordinary = [_event("ok", "", 6, app="Claude Code", kind="agent_tool_call", source="agent", status="success"),
                _event("word", "Unfailing Reverie timesheet", 7),
                _event("in-metadata", "Notes", 8, capture={"error_reporting": "on"})]
    store([*FAILURES, *ordinary])
    page = compact.get_workflow_trace(**WINDOW, exceptions_only=True)
    assert [row["event_id"] for row in page["rows"]] == [row["event_id"] for row in FAILURES]
    assert page["exceptions_only"] is True and page["total"] == 5
    assert "period_overview" not in page and "capture_gaps" not in page
    assert next(row for row in page["rows"] if row["event_id"] == "status")["status"] == "error"
    every = compact.get_workflow_trace(**WINDOW)["page_budget"]
    assert every["exception_like_event_ids"] == [row["event_id"] for row in FAILURES]
    assert every["exception_like_event_ids_truncated"] is False


@pytest.mark.parametrize("words", [
    "Error", "errors", "FAILED", "failures", "rejection", "exceptions", "cancelled", "Cancellation", "denied",
    "declined", "timeout", "timed out", "times out", "time-out", "bounced", "undo", "reverted", "misslyckad",
    "avvisades", "nekad", "avbruten", "Avbröts", "felmeddelande", "export_failed"])
def test_the_database_prefilter_covers_every_marked_word(words):
    assert looks_exceptional({"window_title": f"x {words} y"})
    assert any(stem in words.casefold() for stem in STEMS)


def test_an_older_service_that_ignores_the_filter_is_not_presented_as_a_list_of_exceptions(store, monkeypatch):
    store([_event("a", "Plan")])
    monkeypatch.setattr(compact.secure_runtime, "secure_get", lambda _path, params: {
        **workflow_trace(**{k: v for k, v in params.items() if k != "exceptions_only"}), "exceptions_only": None})
    with pytest.raises(compact.ToolError, match="newer OpenWorkGraph"):
        compact.get_workflow_trace(**WINDOW, exceptions_only=True)


def _long_history(store):
    """An old case for one customer and old failures, buried under months of the same words."""
    store([_event("old", "Contract renewal Kestrel.docx - Word", 0, session="old"), *FAILURES])
    store([_event(f"new{n}", f"Contract renewal customer {n} - Oneflow", 600 + n, app="Google Chrome", session=f"n{n}",
                  page={"hostname": "app.oneflow.com", "title": f"Contract renewal customer {n}"}) for n in range(500)])


def test_one_old_case_is_found_by_its_name_among_many_newer_ones(store):
    _long_history(store)
    found = compact.get_goal_context("How did we renew the customer contract with Kestrel?", **WINDOW)
    assert found["examples"][0]["anchor_event_id"] == "old"
    assert found["keywords_searched"][0] == "kestrel"
    assert not set(found["keywords_searched"]) & set(found["keywords_not_searched"])


def test_goal_context_lists_old_failures_that_share_no_word_with_the_goal(store):
    _long_history(store)
    budget = compact.get_goal_context("Renew a customer contract", **WINDOW)["context_budget"]
    assert {row["event_id"] for row in budget["omitted_exception_like_rows"]} == {row["event_id"] for row in FAILURES}
    assert budget["exception_search_complete"] is True and budget["exception_like_rows_in_window"] == 5
    via = dict(budget["more_omitted_exceptions_via"])
    listed = getattr(compact, via.pop("tool"))(**via)
    assert {row["event_id"] for row in listed["rows"]} == {row["event_id"] for row in FAILURES}


def test_a_goal_answer_from_a_cut_sample_never_claims_its_exception_list_is_complete():
    from gateway.goal_context import build_goal_context

    rows = [{**_event("a", "Contract draft"), "metadata": {}}]
    assert build_goal_context("Renew a contract", rows)["context_budget"]["exception_search_complete"] is True
    cut = build_goal_context("Renew a contract", rows, source_limit_reached=True)
    assert cut["context_budget"]["exception_search_complete"] is False


def test_more_exceptions_than_a_page_names_are_declared_and_a_merged_visit_is_named_once(store):
    store([_event(f"v{n}", "Upload failed - Drive", n) for n in range(5)])
    budget = compact.get_workflow_trace(**WINDOW)["page_budget"]
    assert budget["exception_like_event_ids"] == ["v0"]
    store([_event(f"x{n}", f"Upload failed {n}", 100 + n) for n in range(60)])
    budget = compact.get_workflow_trace(**WINDOW, limit=200)["page_budget"]
    assert len(budget["exception_like_event_ids"]) == 50 and budget["exception_like_event_ids_truncated"] is True


def test_a_visit_that_went_on_after_it_was_read_is_not_lost_as_seen(store):
    store([_event(f"v{n}", "Budget.xlsx", n) for n in range(3)])
    [visit] = compact.search_work("Budget", **WINDOW)["trace"]["rows"]
    store([_event(f"v{n}", "Budget.xlsx", n) for n in range(3, 9)])
    again = compact.search_work("Budget", seen_event_ids=[visit["event_id"]], **WINDOW)["deduplication"]
    assert again["rows_omitted_as_seen"] == 1
    assert again["newest_seen_visit"]["event_id"] == "v0"
    assert again["newest_seen_visit"]["until"] > visit["until"] and again["newest_seen_visit"]["rows_merged"] == 9


def _evidence_tool(build):
    """The registered tool over the real bundle builder."""
    from types import SimpleNamespace

    from mcp_server.workflow_evidence_tools import register_workflow_evidence_tools

    tools = {}

    def keep(**_kwargs):
        return lambda function: tools.setdefault(function.__name__, function)

    server = SimpleNamespace(tool=keep, prompt=keep, resource=lambda _uri: lambda function: function)
    register_workflow_evidence_tools(server, SimpleNamespace(
        authorize_tool=lambda name: None, secure_get=lambda _path, params: build(**params),
        core=SimpleNamespace(_finish=lambda name, result: result)))
    return tools["get_workflow_evidence"]


def test_a_busy_day_keeps_its_timeline_however_many_clicks_it_had(store):
    def span(n, title, minute):
        return {**_event(f"span{n}", title, minute, kind="focus_span"), "duration_seconds": 1500}

    store([span(n, f"File {n}.docx", 30 * n) for n in range(10)])
    store([_event(f"c{n}", f"File {n // 600}.docx", 30 * (n // 600) + (n % 600) / 30) for n in range(6000)])
    store([_event(f"a{n}", "AI agent edited A", 400 + n / 100, app="AI agent", kind="agent_tool_call")
           for n in range(1500)])
    store([_event("failed", "Upload failed", 299)])
    day = {"since": "2026-09-01T00:00:00Z", "until": "2026-09-01T23:59:59Z", "scope": "all"}
    reply = compact.get_workflow_trace(**day)
    stretches = reply["day_timeline"]["days"][0]["in_order"]
    assert [s["window_title"] for s in stretches if "minutes" in s] == [f"File {n}.docx" for n in range(10)]
    assert stretches[-1]["by_ai_agent"] is True and len(stretches) == 11
    assert reply["period_overview"]["covers_whole_period"] is True
    assert reply["page_budget"]["exception_like_event_ids"] == ["failed"]
    assert len(json.dumps(reply)) < 9_000


def test_a_guessed_moment_does_not_hide_the_match(store):
    store([{**_event("call", "Halden landlord call", 60, kind="focus_span"), "duration_seconds": 1800},
           {**_event("next", "Budget.xlsx", 95, kind="focus_span"), "duration_seconds": 1800}])
    moment = "2026-09-20T16:30:00Z"
    reply = compact.get_goal_context("Halden landlord call", scope="all", since=moment, until=moment)
    assert reply["outside_dates"]["since"] == moment and reply["examples"][0]["anchor_event_id"] == "call"
    assert "Budget.xlsx" in json.dumps(reply.get("around_best_match")), list(reply)
    # A whole day is a real question: the answer is that day, not work from another one.
    day = compact.get_goal_context("Halden landlord call", scope="all", since="2026-09-02", until="2026-09-02")
    assert "outside_dates" not in day and day["examples"] == [] and day["day_timeline"]["days"] == []


def test_a_timeline_read_keeps_its_filter_while_paging(store):
    store([{**_event(f"e{n}", "Plan", n, kind=("focus_span", "screen_click")[n % 2]), "duration_seconds": 60 * (1 - n % 2)}
           for n in range(20)])
    first = workflow_trace(**WINDOW, only="time", limit=6)
    second = workflow_trace(**WINDOW, limit=6, cursor=first["next_cursor"])
    ids = [row["event_id"] for page in (first, second) for row in page["rows"]]
    assert ids == [f"e{n}" for n in range(0, 20, 2)] and second["only"] == "time" and first["total"] == 10
    with pytest.raises(ValueError):
        workflow_trace(only="anything")


def test_runs_and_failures_cut_from_an_evidence_bundle_are_named(store):
    from server.workflow_evidence import build_workflow_evidence, list_workflow_evidence_candidates

    for run in range(4):
        store([_event(f"r{run}-{n}", title, run * 600 + n, app=app, session=f"run{run}")
               for n, (app, title) in enumerate([("SAP GUI", "Enter invoice"), ("Microsoft Excel", "Match order"),
                                                 ("Microsoft Outlook", "Approval"), ("SAP GUI", "Posting failed")])])
    families = list_workflow_evidence_candidates()
    ids = list(dict.fromkeys(i for row in families["candidate_clusters"] for i in row["execution_ids"]))
    assert len(ids) >= 3
    bundle = _evidence_tool(build_workflow_evidence)(execution_ids=",".join(ids), max_runs=2, max_events_per_run=1)
    assert bundle["requested_executions_not_returned"] == ids[2:]
    cut = [run for run in bundle["canonical_evidence"] if run["events_truncated"]]
    assert cut and any(run.get("exception_like_events_not_returned") for run in cut)
    whole = _evidence_tool(build_workflow_evidence)(execution_ids=",".join(ids), max_runs=25)
    assert "requested_executions_not_returned" not in whole
    assert not any("exception_like_events_not_returned" in run for run in whole["canonical_evidence"])


def test_repeated_workflow_candidates_say_what_they_leave_out(monkeypatch):
    cluster = {"candidate_cluster_id": "c", "execution_count": 12, "core_steps": [f"step {n}" for n in range(12)],
               "execution_ids": [f"execution:{n:016x}" for n in range(12)], "observed_variations": []}
    answer = {"candidate_clusters": [cluster] * 100, "families": [{"family_key": f"f{n}"} for n in range(30)]}
    monkeypatch.setattr(compact.secure_runtime, "secure_get", lambda _path, _params=None: answer)
    monkeypatch.setattr(compact.core, "_begin", lambda name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda name, result: result)
    found = compact.find_repeated_workflows()
    first = found["candidate_clusters"][0]
    assert first["execution_ids_truncated"] is True and first["core_steps_truncated"] is True
    assert "variations_truncated" not in first
    assert found["candidate_limit_reached"] is True


def test_the_overview_asks_only_for_the_tasks_it_shows(store):
    from server.main import get_candidate_tasks

    store([{**_event(f"t{n}", f"Report {n // 4}", n * 3, app=("SAP GUI", "Microsoft Excel")[n % 2],
                     kind="focus_span", session=f"s{n // 8}", foreground_seconds=90), "duration_seconds": 90}
           for n in range(48)])
    everything, newest = get_candidate_tasks(scope="all"), get_candidate_tasks(scope="all", newest=3)
    assert newest["tasks"] == everything["tasks"][:3] and newest["patterns"] == everything["patterns"][:3]
    assert newest["tasks_total"] == len(everything["tasks"]) > 3
    assert "factual_context" in everything and "factual_context" not in newest


def test_a_real_client_reads_a_synthetic_history_without_silent_loss():
    from evals.mcp_evidence_quality import run

    report = asyncio.run(run(days=4))
    assert report["raw_trace"]["missing"] == report["raw_trace"]["repeated"] == 0
    assert report["compact_trace"]["recorded_rows_covered"] == report["events"]
    assert report["compact_trace"]["exceptions_marked"] == report["exceptions_only_trace"]["recall"] == 1.0
    assert report["compact_trace"]["handoffs_visible"] == 1.0
    assert report["compact_trace"]["bytes_vs_raw"] < 0.4
    late = report["paging_while_events_arrive"]
    assert late["stored_missing"] == late["repeated"] == 0
    assert not late["late_missed"] or late["late_missed_declared"]
    assert all(row["events_covered"] == row["events_with_every_word"] for row in report["search_work"].values())
    assert report["goal_context"]["one_old_case"]["found"] is True
    assert json.dumps(report) and report["synthetic_only"] is True
