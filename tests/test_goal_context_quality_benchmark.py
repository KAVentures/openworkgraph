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


def test_one_busy_session_does_not_hide_the_other_sessions():
    busy = next(s for s in scenarios() if s["name"] == "one_busy_session")
    assert score_scenario(busy)["policies"]["goal_context"]["relevant_session_coverage"] == 1.0
