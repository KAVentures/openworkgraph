"""Compact agent handoff projection does not invent or hide parent visibility."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from mcp_server.continuity import _agent_relations, _agent_summary


def run(i, **extra):
    when = datetime(2026, 10, 14, tzinfo=timezone.utc) + timedelta(minutes=i)
    return {"execution_id": f"execution:{i:016x}", "started_at": when.isoformat(), **extra}


@pytest.mark.parametrize("parent", [None, "execution:", "execution:0000000000000001", " execution:parent", 12, "execution:" + "x" * 201])
def test_invalid_or_self_parent_does_not_create_navigation(parent):
    summary = _agent_summary(run(1, parent_execution_id=parent, parent_link_status="unique_observed_handoff"))
    assert summary["parent_link_status"] == "not_established"
    assert "parent_execution_id" not in summary


@pytest.mark.parametrize("status", ["ambiguous_handoff", "cyclic_handoff", "not_established"])
def test_uncertain_parent_status_never_carries_a_parent_id(status):
    summary = _agent_summary(run(1, parent_execution_id=run(0)["execution_id"], parent_link_status=status))
    assert summary["parent_link_status"] == status
    assert "parent_execution_id" not in summary


def test_parent_visibility_is_recomputed_after_agent_budget():
    parent = run(0, child_execution_count_observed=1000, child_execution_ids_omitted_by_limit=900)
    child = run(14, parent_execution_id=parent["execution_id"], parent_link_status="unique_observed_handoff",
                parent_execution_in_response=True)
    agents, relations, counts = _agent_relations([], {}, [parent, child, *[run(i) for i in range(1, 14)]])
    assert agents[0]["execution_id"] == child["execution_id"]
    assert agents[0]["parent_execution_id"] == parent["execution_id"]
    assert agents[0]["parent_execution_visible"] is False
    assert not relations
    assert counts["agent_runs_omitted_by_limit"] == 3
    agents, _, _ = _agent_relations([], {}, [parent, child])
    assert agents[0]["parent_execution_visible"] is True
    assert agents[1]["child_execution_count_observed"] == 1000
    assert agents[1]["child_execution_ids_omitted_by_limit"] == 900


def test_conflicting_parent_projections_are_not_reported_visible():
    parent = run(0)
    child = run(1, parent_execution_id=parent["execution_id"], parent_link_status="unique_observed_handoff")
    agents, _, counts = _agent_relations([], {}, [parent, {**parent, "outcome_status": "error"}, child])
    assert len(agents) == 1
    assert agents[0]["parent_execution_visible"] is False
    assert counts["conflicting_agent_execution_ids_excluded"] == 1


def test_malformed_child_counts_and_unbounded_child_ids_are_not_copied():
    summary = _agent_summary(run(1, child_execution_count_observed=True,
                                 child_execution_ids_omitted_by_limit=-1,
                                 child_execution_ids=["raw-private-id"] * 1000))
    assert "child_execution_count_observed" not in summary
    assert "child_execution_ids_omitted_by_limit" not in summary
    assert "child_execution_ids" not in summary
