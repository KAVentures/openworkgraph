"""Goal context reports how much smaller it is than the raw evidence, and which exceptions it left out."""
from __future__ import annotations

from gateway.goal_context import CHARS_PER_TOKEN_ESTIMATE, build_goal_context, context_budget
from tests.test_goal_context import event


def _rows():
    rows = [event("quote", "Customer quotation preparation", minute=1),
            event("crm", "Salesforce record", minute=2),
            event("rejected", "Quotation rejected by approver", minute=40, session_id="s2"),
            event("failed", "Upload failed - Drive", minute=45, session_id="s3")]
    rows += [event(f"noise{i}", f"Sports weather {i}", minute=10 + i, session_id="s9") for i in range(20)]
    return rows


def test_budget_measures_sizes_citations_and_omitted_exceptions():
    rows = _rows()
    result = build_goal_context("Prepare a customer quotation", rows, max_examples=1)
    budget = result["context_budget"]
    assert budget["raw_rows"] == 24
    assert budget["raw_minimal_bytes"] > 0 and budget["answer_bytes"] > 0
    assert budget["answer_to_raw_ratio"] == round(budget["answer_bytes"] / budget["raw_minimal_bytes"], 4)
    assert budget["raw_estimated_tokens"] == -(-budget["raw_minimal_bytes"] // CHARS_PER_TOKEN_ESTIMATE)
    cited = {e["event_id"] for ex in result["examples"] for e in ex["events"]}
    assert budget["raw_rows_cited"] == len(cited)
    assert budget["raw_rows_cited_share"] == round(len(cited) / 24, 4)
    assert budget["exception_like_rows"] == 2
    omitted = {row["event_id"] for row in budget["omitted_exception_like_rows"]}
    assert omitted == {"rejected", "failed"} - cited
    assert budget["exception_like_rows_cited"] == 2 - len(omitted)
    # Newest omitted exception first.
    if len(omitted) == 2:
        assert [r["event_id"] for r in budget["omitted_exception_like_rows"]] == ["failed", "rejected"]


def test_budget_is_safe_on_empty_evidence_and_truncates():
    empty = build_goal_context("Prepare a customer quotation", [])
    assert empty["context_budget"]["raw_rows"] == 0
    assert empty["context_budget"]["raw_minimal_bytes"] == 2  # "[]"
    assert empty["context_budget"]["raw_rows_cited_share"] is None
    many = [event(f"e{i}", f"Payment failed {i}", minute=i, session_id=f"s{i}") for i in range(15)]
    budget = context_budget({"examples": []}, many, max_omitted_exceptions=10)
    assert len(budget["omitted_exception_like_rows"]) == 10 and budget["omitted_exception_like_rows_truncated"]
    assert budget["omitted_exception_like_rows_total"] == 15
    assert budget["omitted_exception_like_oldest_listed_at"] == budget["omitted_exception_like_rows"][-1]["observed_at"]
    via = budget["more_omitted_exceptions_via"]
    assert via["tool"] == "get_workflow_trace" and via["omit_query"] is True
    assert via["until"] == budget["omitted_exception_like_oldest_listed_at"]


def test_budget_does_not_echo_raw_titles():
    result = build_goal_context("Prepare a customer quotation", _rows())
    text = repr(result["context_budget"])
    assert "Quotation rejected by approver" not in text and "Upload failed" not in text


def test_exception_drilldown_cutoff_uses_instants_and_reports_undated_rows():
    rows = [
        {"event_id": "new", "observed_at": "2026-10-08T07:30:00Z", "window_title": "Upload failed"},
        {"event_id": "old", "observed_at": "2026-10-08T08:00:00+02:00", "window_title": "Upload failed"},
        {"event_id": "undated", "observed_at": "unknown", "window_title": "Upload failed"},
    ]
    budget = context_budget({"examples": []}, rows, max_omitted_exceptions=1)
    assert budget["omitted_exception_like_rows"][0]["event_id"] == "new"
    assert budget["more_omitted_exceptions_via"]["until"] == rows[0]["observed_at"]
    assert budget["undated_omitted_exception_like_rows"] == 1
    assert budget["more_omitted_exceptions_via"]["undated_rows_not_covered"] is True
    undated = context_budget({"examples": []}, [rows[-1], dict(rows[-1], event_id="undated2")],
                             max_omitted_exceptions=1)
    assert undated["more_omitted_exceptions_via"] is None
    assert undated["omitted_exception_like_oldest_listed_at"] is None


def test_compact_trace_page_reports_what_rich_would_cost(monkeypatch):
    import json

    from mcp_server import compact

    monkeypatch.setattr(compact.core, "_begin", lambda _name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda _name, value: value)
    rows = [{"event_id": f"e{i}", "observed_at": f"2026-09-30T12:00:{i:02d}Z", "app": "Chrome",
             "event_type": "focus_span", "window_title": "Secret customer title",
             "metadata": {"verbose": "x" * 500}} for i in range(10)]
    monkeypatch.setattr(compact.secure_runtime, "secure_get",
                        lambda _path, _params=None: {"rows": rows, "returned": 10, "has_more": False})
    page = compact.get_workflow_trace(scope="all")
    budget = page["page_budget"]
    assert budget["compact_row_bytes"] < budget["rich_row_bytes"]
    assert budget["compact_to_rich_ratio"] < 0.5
    # Whether compact keeps window titles depends on the platform's title policy; metadata is always rich-only.
    assert "metadata" in budget["fields_only_in_rich"]
    assert set(budget["fields_only_in_rich"]) <= {"metadata", "window_title"}
    assert "Secret customer title" not in json.dumps(budget)
    assert budget["exception_like_event_ids"] == []
    rows[3]["window_title"] = "Upload failed - Drive"
    flagged = compact.get_workflow_trace(scope="all")["page_budget"]
    assert flagged["exception_like_event_ids"] == ["e3"] and "Upload failed" not in json.dumps(flagged)
    rich = compact.get_workflow_trace(scope="all", detail="rich")
    assert "page_budget" not in rich


def test_incremental_calls_skip_seen_evidence():
    rows = [event("q1", "Customer quotation draft", minute=1, session_id="a"),
            event("q1n", "Salesforce record", minute=2, session_id="a"),
            event("q2", "Customer quotation revision", minute=30, session_id="b"),
            event("q3", "Customer quotation approved", minute=50, session_id="c")]
    first = build_goal_context("Prepare a customer quotation", rows, max_examples=1)
    got = [e["event_id"] for ex in first["examples"] for e in ex["events"]]
    assert "deduplication" not in first
    second = build_goal_context("Prepare a customer quotation", rows, max_examples=1, seen_event_ids=got)
    again = [e["event_id"] for ex in second["examples"] for e in ex["events"]]
    assert again and not set(again) & set(got)
    dedup = second["deduplication"]
    assert dedup["seen_event_ids_given"] == len(set(got)) and dedup["anchors_skipped_as_seen"] >= 1
    everything = build_goal_context("Prepare a customer quotation", rows,
                                    seen_event_ids=[r["event_id"] for r in rows])
    assert everything["examples"] == [] and everything["deduplication"]["anchors_skipped_as_seen"] == 3


def test_paging_recovers_matching_anchor_omitted_from_a_compact_window():
    rows = [event(str(i), "Supplier invoice" if i == 3 else "Invoice", minute=i, session_id="same")
            for i in range(8)]
    for row in rows:
        row["event_type"] = "screen_click"
    first = build_goal_context("Supplier invoice", rows, max_examples=1)
    seen = [item["event_id"] for example in first["examples"] for item in example["events"]]
    assert len(seen) == 7 and "7" not in seen
    more = first["more_examples"]
    assert more["has_more"] and more["matching_anchors_not_returned"] == 1
    assert more["matching_anchors_omitted_inside_example_windows"] == 1
    second = build_goal_context("Supplier invoice", rows, max_examples=1, seen_event_ids=seen)
    assert [item["event_id"] for example in second["examples"] for item in example["events"]] == ["7"]
    assert second["more_examples"]["has_more"] is False


def test_unidentified_matching_anchors_require_trace_instead_of_an_infinite_cursor():
    row = event("missing", "Supplier invoice", minute=1)
    row.pop("event_id")
    result = build_goal_context("Supplier invoice", [row], max_examples=1)
    assert not result["more_examples"]["has_more"]
    assert result["more_examples"]["matching_anchors_without_event_id"] == 1
    assert result["more_examples"]["query_free_trace_needed_for_unidentified_anchors"] is True


def test_seen_event_ids_are_bounded():
    import pytest
    with pytest.raises(ValueError):
        build_goal_context("Prepare a customer quotation", [], seen_event_ids=["x"] * 2001)
    with pytest.raises(ValueError):
        build_goal_context("Prepare a customer quotation", [], seen_event_ids=[""])


def test_search_work_says_how_complete_the_search_was(monkeypatch):
    from mcp_server import compact

    monkeypatch.setattr(compact.core, "_begin", lambda _name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda _name, value: value)
    pages = iter([
        {"rows": [{"event_id": "a"}], "has_more": True, "next_cursor": "c2", "total": 3},
        {"rows": [{"event_id": "b"}], "has_more": False, "total": 1},
        {"rows": [], "has_more": False, "total": 0},
    ])
    monkeypatch.setattr(compact.secure_runtime, "secure_get", lambda _p, _q=None: next(pages))
    first = compact.search_work(query="invoice", since="2026-01-01")["completeness"]
    assert first["state"] == "partial_more_pages" and first["next_cursor"] == "c2" and first["total_matches"] == 3
    assert first["window"]["since"] == "2026-01-01" and first["matching"] == "lexical"
    assert compact.search_work(query="invoice")["completeness"]["state"] == "all_lexical_matches_in_window"
    empty = compact.search_work(query="invoice")["completeness"]
    assert empty["state"] == "no_lexical_match_in_window"
    assert empty["complete_for_window_means_all_lexical_matches_only"] is True


def test_completeness_does_not_confuse_empty_cursor_page_with_no_matches():
    from mcp_server.compact import _search_completeness
    trace = {"rows": [], "has_more": False, "total": 8, "query_applied": True,
             "scope": "all", "since": "2026-02-01", "until": "2026-03-01"}
    result = _search_completeness(trace, query="", scope="current", since=None, until=None, cursor="bookmark")
    assert result["state"] == "final_page_prior_pages_required"
    assert result["matching"] == "lexical"
    assert result["window"]["since"] == "2026-02-01"
    assert _search_completeness({"rows": [], "has_more": False, "total": 0}, query="", scope="all",
                                since=None, until=None)["state"] == "no_rows_in_window"


def test_search_work_names_the_fields_each_hit_matched(monkeypatch):
    from mcp_server import compact

    monkeypatch.setattr(compact.core, "_begin", lambda _name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda _name, value: value)
    page = {"rows": [{"event_id": "t", "window_title": "Supplier invoice 42", "app": "SAP"},
                     {"event_id": "a", "window_title": "Inbox", "app": "Invoice Hub"},
                     {"event_id": "h", "window_title": "Inbox", "app": "Mail"}], "has_more": False, "total": 3}
    monkeypatch.setattr(compact.secure_runtime, "secure_get", lambda _p, _q=None: page)
    match = compact.search_work(query="invoice")["match_fields"]
    assert match["by_event_id"] == {"t": ["window_title"], "a": ["app"], "h": []}
    assert match["empty_means_matched_in_a_field_not_returned"] is True
    assert "Supplier" not in repr(match)


def test_examples_report_observed_cross_app_transitions_without_inferring_handoffs():
    rows = [event("a", "Customer quotation draft", minute=1, app="Microsoft Excel"),
            event("b", "Customer quotation email", minute=2, app="Microsoft Outlook"),
            event("c", "Customer quotation record", minute=3, app="Salesforce")]
    example = build_goal_context("Prepare a customer quotation", rows, max_examples=1)["examples"][0]
    transitions = example["app_transitions"]
    assert transitions["causal_handoff_inferred"] is False
    assert transitions["apps_in_order"] == ["Microsoft Excel", "Microsoft Outlook", "Salesforce"]
    assert [(m["from_event_id"], m["to_event_id"]) for m in transitions["observed"]] == [("a", "b"), ("b", "c")]
    assert transitions["observed"][0]["gap_seconds"] == 60.0


def test_examples_flag_exception_like_events_they_contain():
    rows = [event("a", "Customer quotation draft", minute=1),
            event("b", "Customer quotation rejected by approver", minute=2)]
    example = build_goal_context("Prepare a customer quotation", rows, max_examples=1)["examples"][0]
    assert example["exception_like_event_ids"] == ["b"]
    assert example["exception_detection"] == "lexical_hint_not_relevance"


def test_examples_report_which_goal_words_matched():
    rows = [event("a", "Customer quotation draft - Excel", minute=1, app="Microsoft Excel")]
    relevance = build_goal_context("Prepare a customer quotation", rows, max_examples=1)["examples"][0]["relevance"]
    assert {"customer", "quotation"} <= set(relevance["matched_goal_words"])
    assert "prepare" in relevance["unmatched_goal_words"]
    assert relevance["anchor_score"] >= 3
    assert relevance["basis"] == "lexical_overlap_not_semantic_relevance"


def test_goal_context_says_when_more_examples_exist_and_paging_reaches_them():
    rows = [event(f"q{i}", f"Customer quotation {i}", minute=i * 30, session_id=f"s{i}") for i in range(4)]
    first = build_goal_context("Prepare a customer quotation", rows, max_examples=2)
    assert first["more_examples"]["has_more"] and first["more_examples"]["matching_anchors_not_returned"] == 2
    seen = [e["event_id"] for ex in first["examples"] for e in ex["events"]]
    second = build_goal_context("Prepare a customer quotation", rows, max_examples=2, seen_event_ids=seen)
    assert second["returned"] == 2 and not second["more_examples"]["has_more"]
    assert not {e["event_id"] for ex in second["examples"] for e in ex["events"]} & set(seen)


def test_hosted_projection_keeps_new_goal_context_ids_opaque():
    from gateway.plugin_redaction import project

    rows = [event("a", "Customer quotation draft", minute=1, app="Microsoft Excel"),
            event("b", "Customer quotation rejected", minute=2, app="Microsoft Outlook")]
    result = build_goal_context("Prepare a customer quotation", rows, max_examples=1)
    safe = project(result, secret="k" * 32, principal="org|actor", detail="compact")
    example = safe["examples"][0]
    assert example["exception_like_event_ids"] == ["b"]
    assert [(m["from_event_id"], m["to_event_id"]) for m in example["app_transitions"]["observed"]] == [("a", "b")]
    bad = {"examples": [{"exception_like_event_ids": ["not an id!"]}]}
    assert project(bad, secret="k" * 32, principal="org|actor")["examples"][0]["exception_like_event_ids"] == [
        "[INVALID_REFERENCE]"]


def test_hosted_trace_page_points_at_exception_rows_without_titles():
    from gateway.plugin_redaction import project

    page = {"rows": [event("ok", "Customer record", minute=1), event("bad", "Payment failed - bank", minute=2)],
            "exception_like_event_ids": ["bad"], "exception_detection": "lexical_hint_not_relevance"}
    safe = project(page, secret="k" * 32, principal="org|actor", detail="compact")
    assert safe["exception_like_event_ids"] == ["bad"]


def test_goal_context_reports_how_representative_the_examples_are():
    rows = [event(f"q{i}", f"Customer quotation {i}", minute=i * 30, session_id=f"s{i}",
                  app="Microsoft Excel" if i % 2 else "Salesforce") for i in range(4)]
    rep = build_goal_context("Prepare a customer quotation", rows, max_examples=1)["representativeness"]
    assert rep["matching_anchors"] == 4 and rep["returned_anchors"] == 1
    assert rep["matching"]["sessions"] == 4 and rep["returned"]["sessions"] == 1
    assert rep["coverage"]["sessions"] == 0.25 and rep["coverage"]["apps"] == 0.5
    assert rep["representative_of_all_work"] is False


def test_examples_cover_other_sessions_before_repeating_one():
    rows = [event("b1", "Customer quotation", minute=0, session_id="s2"),
            event("a1", "Prepare customer quotation", minute=20, session_id="s1"),
            event("a2", "Prepare customer quotation", minute=45, session_id="s1")]
    result = build_goal_context("Prepare a customer quotation", rows, max_examples=2)
    assert {ex["anchor_event_id"] for ex in result["examples"]} >= {"b1"}
    assert result["representativeness"]["returned"]["sessions"] == 2


def test_representativeness_days_are_counted_in_utc():
    rows = [event("a", "Customer quotation", session_id="a"),
            event("b", "Customer quotation", session_id="b")]
    rows[0]["observed_at"] = "2026-10-08T23:30:00Z"
    rows[1]["observed_at"] = "2026-10-09T01:30:00+02:00"
    result = build_goal_context("Customer quotation", rows, max_examples=2)
    assert result["representativeness"]["matching"]["days"] == 1
    assert result["representativeness"]["day_timezone"] == "UTC"
def test_search_work_skips_seen_evidence(monkeypatch):
    import pytest
    from mcp_server import compact

    monkeypatch.setattr(compact.core, "_begin", lambda _name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda _name, value: value)
    rows = [{"event_id": "a", "window_title": "Invoice 1"}, {"event_id": "b", "window_title": "Invoice 2"}]
    monkeypatch.setattr(compact.secure_runtime, "secure_get",
                        lambda _p, _q=None: {"rows": rows, "returned": 2, "has_more": False})
    result = compact.search_work(query="invoice", seen_event_ids=["a"])
    assert [r["event_id"] for r in result["trace"]["rows"]] == ["b"]
    assert result["deduplication"]["rows_omitted_as_seen"] == 1
    assert "deduplication" not in compact.search_work(query="invoice")
    with pytest.raises(compact.ToolError):
        compact.search_work(query="invoice", seen_event_ids=["x"] * 2001)


def test_goal_budget_counts_recent_raw_and_example_ids_once_and_bounds_exception_drilldown():
    from gateway.goal_context import _size
    rows = [event(f"error-{i}",f"Payment failed {i}",minute=i) for i in range(15)]
    lower = rows[0]["observed_at"]
    result = {
        "examples":[{"events":[{"event_id":"error-0"},{"event_id":"error-1"},{"event_id":"not-in-source"}]}],
        "recent_raw_evidence":[{"event_id":"error-1"},{"event_id":"error-2"},{"event_id":"error-2"}],
        "coverage":{"effective_window":{"since":lower,"until":rows[-1]["observed_at"]}},
        "context_budget":{"stale":True},
    }
    budget = context_budget(result,rows,max_omitted_exceptions=3)
    assert budget["answer_bytes"] == _size({k:v for k,v in result.items() if k!="context_budget"})
    assert budget["example_evidence_ids_cited"] == 2
    assert budget["recent_raw_evidence_ids_cited"] == 2
    assert budget["raw_rows_cited"] == 3
    assert budget["raw_rows_cited_share"] == 0.2
    assert budget["exception_like_rows_cited"] == 3
    assert budget["omitted_exception_like_rows_total"] == 12
    assert budget["more_omitted_exceptions_via"]["since"] == lower
    assert budget["more_omitted_exceptions_via"]["until"] == budget["omitted_exception_like_oldest_listed_at"]
    assert budget["answer_size_basis"] == "compact_json_before_presentation_excluding_budget_metadata"


def test_goal_budget_zero_exception_display_cap_is_safe():
    rows = [event("error", "Payment failed")]
    budget = context_budget({"examples": []}, rows, max_omitted_exceptions=0)
    assert budget["omitted_exception_like_rows"] == []
    assert budget["omitted_exception_like_rows_truncated"] is True
    assert budget["omitted_exception_like_oldest_listed_at"] is None
    assert budget["more_omitted_exceptions_via"] is None
