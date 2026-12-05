"""The goal-context quality benchmark scores recall, exceptions and cost against raw retrieval."""
from __future__ import annotations

from evals.goal_context_quality import run_benchmark, scenarios, score_scenario


def test_raw_baseline_has_full_recall_and_is_the_cost_reference():
    for result in run_benchmark()["scenarios"]:
        raw = result["policies"]["raw"]
        assert raw["relevant_recall"] == 1.0 and raw["bytes_vs_raw"] == 1.0
        assert raw["exception_recall"] in (1.0, None)  # None: the scenario has no exceptions


def test_exception_drilldown_recovers_exceptions_ranking_misses_and_costs_less_than_raw():
    quotation = next(s for s in scenarios() if s["name"] == "customer_quotation")
    policies = score_scenario(quotation)["policies"]
    assert policies["goal_context"]["exception_recall"] < 1.0
    drilled = policies["goal_context_with_exception_drilldown"]
    assert drilled["exception_recall"] == 1.0 and drilled["relevant_recall"] == 1.0
    # Fixed response fields dominate on this 66-row fixture; it must still cost less than raw, and the
    # mean across scenarios less than half of raw.
    assert drilled["bytes_vs_raw"] < 1.0 and drilled["precision"] > policies["raw"]["precision"]
    assert run_benchmark()["mean_by_policy"]["goal_context_with_exception_drilldown"]["bytes_vs_raw"] < 0.5


def test_benchmark_is_deterministic_and_labels_its_limits():
    first, second = run_benchmark(), run_benchmark()
    assert first["mean_by_policy"] == second["mean_by_policy"]
    assert first["synthetic_fixtures_only"] is True
    assert "real customer data" in first["not_measured"]


def test_paging_does_not_replace_the_omitted_exception_list():
    quotation = next(s for s in scenarios() if s["name"] == "customer_quotation")
    policies = score_scenario(quotation)["policies"]
    paged = policies["goal_context_paged_until_no_more"]
    assert paged["calls"] >= 1
    assert paged["exception_recall"] < policies["goal_context_with_exception_drilldown"]["exception_recall"]


def test_benchmark_counts_full_response_and_reports_the_page_cap():
    import json

    from evals.goal_context_quality import _event
    from gateway.goal_context import build_goal_context

    rows = [_event(str(i), "Customer quotation", i * 30, session_id=str(i)) for i in range(30)]
    scenario = {"name": "long", "goal": "customer quotation", "rows": rows,
                "relevant": {r["event_id"] for r in rows}, "exceptions": set()}
    policies = score_scenario(scenario, max_examples=1)["policies"]
    response = build_goal_context(scenario["goal"], rows, max_examples=1)
    actual_bytes = len(json.dumps(response, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8"))
    assert policies["goal_context"]["payload_bytes"] == actual_bytes
    paged = policies["goal_context_paged_until_no_more"]
    assert paged["calls"] == paged["call_limit"] == 10
    assert paged["traversal_complete"] is False
    assert paged["relevant_recall"] < 1


def test_one_busy_session_does_not_hide_the_other_sessions():
    busy = next(s for s in scenarios() if s["name"] == "one_busy_session")
    assert score_scenario(busy)["policies"]["goal_context"]["relevant_session_coverage"] == 1.0


def test_owner_labelled_scenarios_run_and_bad_labels_are_rejected(tmp_path):
    import json

    import pytest

    from evals.goal_context_quality import load_labelled_scenarios

    rows = [{"event_id": "x1", "observed_at": "2026-09-30T12:00:00+00:00", "app": "SAP", "event_type": "screen_click",
             "window_title": "Supplier invoice approval", "session_id": "s1"},
            {"event_id": "x2", "observed_at": "2026-09-30T12:01:00+00:00", "app": "SAP", "event_type": "screen_click",
             "window_title": "Weather", "session_id": "s1"}]
    good = tmp_path / "labels.json"
    good.write_text(json.dumps([{"name": "mine", "goal": "Approve a supplier invoice", "rows": rows,
                                 "relevant": ["x1"], "exceptions": []}]))
    report = run_benchmark(load_labelled_scenarios(str(good)))
    assert report["owner_labelled"] is True and report["synthetic_fixtures_only"] is False
    assert report["scenarios"][0]["policies"]["goal_context"]["relevant_recall"] == 1.0
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps([{"name": "typo", "goal": "Approve invoice", "rows": rows, "relevant": ["nope"]}]))
    with pytest.raises(ValueError, match="not in its rows"):
        load_labelled_scenarios(str(bad))


def test_labels_template_from_trace_pages_needs_owner_marking(tmp_path):
    import json

    import pytest

    from evals.goal_context_labels_template import build_template
    from evals.goal_context_quality import load_labelled_scenarios

    page = {"rows": [
        {"event_id": "x1", "observed_at": "2026-09-30T12:00:00+00:00", "app": "SAP", "event_type": "screen_click",
         "window_title": "Supplier invoice approval", "session_id": "s1", "metadata": {"secret": "drop me"}},
        {"event_id": "x2", "observed_at": "2026-09-30T12:01:00+00:00", "app": "SAP", "event_type": "screen_click",
         "window_title": "Invoice payment failed", "session_id": "s1"}]}
    template = build_template("Approve a supplier invoice", [page, {"trace": page}])
    scenario = template[0]
    assert [r["event_id"] for r in scenario["rows"]] == ["x1", "x2"]  # deduplicated across pages
    assert "metadata" not in scenario["rows"][0]
    assert scenario["relevant"] == [] and "x1" in scenario["suggested_relevant"]
    assert scenario["suggested_exceptions"] == ["x2"]
    path = tmp_path / "labels.json"
    path.write_text(json.dumps(template))
    with pytest.raises(ValueError, match="marks no relevant"):
        load_labelled_scenarios(str(path))
    scenario["relevant"] = ["x1"]
    path.write_text(json.dumps(template))
    assert load_labelled_scenarios(str(path))[0]["relevant"] == {"x1"}


def test_all_fields_baseline_is_the_largest_and_complete():
    from evals.goal_context_quality import run_benchmark
    means = run_benchmark()["mean_by_policy"]
    assert means["raw_all_fields"]["relevant_recall"] == 1.0 and means["raw_all_fields"]["bytes_vs_raw"] > 1.0
    for name in ("goal_context", "goal_context_with_exception_drilldown", "goal_context_paged_until_no_more"):
        assert means[name]["bytes_vs_raw_all_fields"] < means[name]["bytes_vs_raw"]


def test_template_reports_unverified_input_coverage_and_rejects_conflicts(tmp_path):
    import json
    import pytest
    from evals.goal_context_labels_template import build_template
    from evals.goal_context_quality import load_labelled_scenarios

    row = {"event_id": "x", "observed_at": "2026-09-30T12:00:00Z",
           "app": "SAP", "window_title": "Invoice approval"}
    template = build_template("Approve invoice", [
        {"rows": [row, {"window_title": "no ID"}], "has_more": True},
        [row],
    ])
    coverage = template[0]["input_page_coverage"]
    assert coverage == {"pages_supplied": 2, "pages_reporting_more": 1,
                        "pages_without_pagination_metadata": 1, "duplicate_rows": 1,
                        "rows_missing_identity_or_timestamp": 1, "page_sequence_verified": False,
                        "history_completeness_verified": False}
    template[0]["relevant"] = ["x"]
    path = tmp_path / "labels.json"
    path.write_text(json.dumps(template))
    report = run_benchmark(load_labelled_scenarios(str(path)))["scenarios"][0]
    assert report["declared_input_page_coverage"] == coverage
    assert report["baseline_scope"] == "supplied_rows_only_not_verified_complete_history"
    with pytest.raises(ValueError, match="conflicting trace rows"):
        build_template("Approve invoice", [[row], [dict(row, window_title="different")]])


def test_label_loader_rejects_ambiguous_evidence(tmp_path):
    import json
    import pytest
    from evals.goal_context_quality import load_labelled_scenarios

    row = {"event_id": "x", "observed_at": "2026-09-30T12:00:00Z"}
    scenario = {"goal": "Approve invoice", "rows": [row], "relevant": ["x"], "exceptions": []}
    path = tmp_path / "labels.json"
    for changed in (dict(scenario, rows=[row, row]),
                    dict(scenario, rows=[dict(row, observed_at="2026-09-30T12:00:00")]),
                    dict(scenario, relevant="x")):
        path.write_text(json.dumps([changed]))
        with pytest.raises(ValueError):
            load_labelled_scenarios(str(path))


def test_missing_sessions_are_not_counted_as_a_shared_session():
    rows = [{"event_id": "x", "observed_at": "2026-09-30T12:00:00Z",
             "window_title": "Invoice approval"}]
    scenario = {"name": "no session", "goal": "Approve invoice", "rows": rows,
                "relevant": {"x"}, "exceptions": set()}
    raw = score_scenario(scenario)["policies"]["raw"]
    assert raw["relevant_session_coverage"] is None
    assert raw["relevant_rows_without_session_id"] == 1
