"""Goal context says where the considered evidence is silent, so an AI does not read a gap as absent work."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from gateway.goal_context import _capture_gaps, build_goal_context
from tests.test_goal_context import event


def test_capture_gaps_list_longest_silences_first():
    now = datetime.now(timezone.utc)
    rows = [event("a", "Customer quotation", minute=-600, now=now), event("b", "Salesforce", minute=-590, now=now),
            event("c", "Quotation sent", minute=-300, now=now), event("d", "Quotation approved", minute=0, now=now)]
    gaps = _capture_gaps(rows)
    assert gaps["gaps_total"] == 2
    # All rows share a clock origin; the tolerance also covers numerical rounding.
    assert [g["seconds"] for g in gaps["gaps"]] == pytest.approx([300 * 60.0, 290 * 60.0], abs=1)
    assert gaps["silent_seconds_total"] == pytest.approx(590 * 60.0, abs=1) and not gaps["truncated"]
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


def test_query_free_trace_page_reports_its_capture_gaps(monkeypatch):
    from mcp_server import compact

    monkeypatch.setattr(compact.core, "_begin", lambda _name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda _name, value: value)
    rows = [{"event_id": "a", "observed_at": "2026-09-30T08:00:00Z", "app": "Chrome", "event_type": "focus_span"},
            {"event_id": "b", "observed_at": "2026-09-30T13:00:00Z", "app": "Chrome", "event_type": "focus_span"}]
    monkeypatch.setattr(compact.secure_runtime, "secure_get",
                        lambda _path, _params=None: {"rows": rows, "returned": 2, "has_more": False})
    page = compact.get_workflow_trace(scope="all")
    assert page["capture_gaps"]["gaps"][0]["seconds"] == 5 * 3600
    assert "capture_gaps" not in compact.get_workflow_trace(scope="all", query="invoice")


def test_gaps_in_a_capped_sample_are_flagged_as_possible_artifacts():
    rows = [event("q", "Customer quotation", minute=-400), event("r", "Quotation approved", minute=0)]
    full = build_goal_context("Prepare a customer quotation", rows)["coverage"]["capture_gaps"]
    capped = build_goal_context("Prepare a customer quotation", rows,
                                source_limit_reached=True)["coverage"]["capture_gaps"]
    assert full["gaps_may_be_sampling_artifacts"] is False
    assert capped["gaps_may_be_sampling_artifacts"] is True and capped["considered_rows_are_a_sample"] is True
