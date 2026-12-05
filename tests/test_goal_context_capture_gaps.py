"""Goal context says where the considered evidence is silent, so an AI does not read a gap as absent work."""
from __future__ import annotations

from gateway.goal_context import _capture_gaps, build_goal_context
from tests.test_goal_context import event


def test_capture_gaps_list_longest_silences_first():
    rows = [event("a", "Customer quotation", minute=-600), event("b", "Salesforce", minute=-590),
            event("c", "Quotation sent", minute=-300), event("d", "Quotation approved", minute=0)]
    gaps = _capture_gaps(rows)
    assert gaps["gaps_total"] == 2
    assert [g["seconds"] for g in gaps["gaps"]] == [290 * 60.0, 300 * 60.0][::-1]
    assert gaps["silent_seconds_total"] == 590 * 60.0 and not gaps["truncated"]
    assert gaps["inspect_via"]["omit_query"] is True


def test_capture_gaps_are_bounded_and_safe_on_sparse_input():
    assert _capture_gaps([])["gaps_total"] == 0
    rows = [event(f"e{i}", "x", minute=-180 * i) for i in range(15)]
    gaps = _capture_gaps(rows, limit=3)
    assert gaps["gaps_total"] == 14 and len(gaps["gaps"]) == 3 and gaps["truncated"]


def test_goal_context_reports_capture_gaps_without_titles():
    rows = [event("q", "Secret customer quotation", minute=-400), event("r", "Quotation approved", minute=0)]
    gaps = build_goal_context("Prepare a customer quotation", rows)["coverage"]["capture_gaps"]
    assert gaps["gaps_total"] == 1 and "Secret" not in repr(gaps)
