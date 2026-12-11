"""Bounded structural trace response and handoff integration contracts."""
from __future__ import annotations

from server import agent_execution_traces as trace, human_agent_join, outcome_tracker


def event(i, operation, span, *, family="agent:family", org="org"):
    return {
        "execution_id": f"execution:{i:016x}", "observed_family_key": family,
        "organization_id": org, "actor_id": f"actor-{i}",
        "metadata": {"operation": operation, "trace": {"trace_id": "trace", "span_id": span}},
    }


def install(monkeypatch, groups):
    calls = []
    monkeypatch.setattr(trace, "_agent_groups", lambda raw: groups)
    monkeypatch.setattr(trace, "_dedupe_events", lambda events: events)
    monkeypatch.setattr(trace, "_one_execution", lambda events: {"execution_id": events[0]["execution_id"]})
    monkeypatch.setattr(trace, "_run_material", lambda events: events[0]["execution_id"])
    monkeypatch.setattr(human_agent_join, "human_context", lambda groups, raw: {})
    monkeypatch.setattr(outcome_tracker, "delivery_outcomes", lambda materials, **kwargs: {})

    def one(events, **kwargs):
        calls.append(events[0]["execution_id"])
        return {key: events[0][key] for key in ("execution_id", "observed_family_key")}

    monkeypatch.setattr(trace, "_one_trace", one)
    return calls


def test_unfiltered_response_materializes_only_selected_runs(monkeypatch):
    groups = [[event(i, "tool_call", f"span-{i}")] for i in range(1000)]
    calls = install(monkeypatch, groups)
    result = trace.agent_execution_traces([], limit=12)
    assert len(calls) == 12
    assert result["agent_execution_count_considered"] == 1000
    assert result["agent_executions_omitted_by_limit"] == 988
    assert [run["execution_id"] for run in result["executions"]] == calls


def test_filtered_response_preserves_matching_count_and_order(monkeypatch):
    groups = [[event(i, "tool_call", f"span-{i}", family="agent:match" if i % 2 else "agent:other")]
              for i in range(20)]
    install(monkeypatch, groups)
    result = trace.agent_execution_traces([], family_key="agent:match", limit=3)
    assert result["agent_execution_count_considered"] == 10
    assert result["agent_executions_omitted_by_limit"] == 7
    assert [run["execution_id"] for run in result["executions"]] == [f"execution:{i:016x}" for i in (1, 3, 5)]
    result = trace.agent_execution_traces([], execution_id="execution:0000000000000013", limit=1)
    assert result["agent_execution_count_considered"] == 1
    assert result["executions"][0]["execution_id"] == "execution:0000000000000013"


def test_parent_child_references_and_omissions_are_explicit(monkeypatch):
    # A parent can hand off to many children; keep only bounded navigation IDs.
    parent = [event(0, "handoff", f"span-{i}") for i in range(105)]
    children = [[event(i + 1, "run_started", f"span-{i}")] for i in range(105)]
    install(monkeypatch, [parent, *children])
    result = trace.agent_execution_traces([], limit=2)
    parent_run, child_run = result["executions"]
    assert parent_run["child_execution_count_observed"] == 105
    assert len(parent_run["child_execution_ids"]) == 100
    assert parent_run["child_execution_ids_omitted_by_limit"] == 5
    assert child_run["parent_execution_id"] == parent_run["execution_id"]
    assert child_run["parent_link_status"] == "unique_observed_handoff"
    assert child_run["parent_execution_in_response"] is True
    assert result["handoff_linkage_coverage"]["unique_parent_links_in_scanned_groups"] == 105
    result = trace.agent_execution_traces([], execution_id=child_run["execution_id"])
    child, = result["executions"]
    assert child["parent_execution_id"] == parent_run["execution_id"]
    assert child["parent_execution_in_response"] is False


def test_ambiguous_handoff_is_visible_as_uncertainty_not_parent(monkeypatch):
    install(monkeypatch, [[event(0, "handoff", "span")], [event(1, "handoff", "span")],
                          [event(2, "run_started", "span")]])
    result = trace.agent_execution_traces([])
    child = result["executions"][2]
    assert child["parent_execution_id"] is None
    assert child["parent_link_status"] == "ambiguous_handoff"
    assert result["handoff_linkage_coverage"]["ambiguous_parent_links_excluded"] == 1
    assert all(not run["child_execution_ids"] for run in result["executions"])


def test_link_endpoint_ids_use_same_deduplicated_rows_as_trace_projection(monkeypatch):
    parent = [event(0, "handoff", "span"), event(3, "tool_call", "other")]
    child = [event(1, "run_started", "span"), event(4, "tool_call", "another")]
    install(monkeypatch, [parent, child])
    monkeypatch.setattr(trace, "_dedupe_events", lambda events: events[1:])
    links = trace._parent_child_links([parent, child])
    assert links[0]["children"] == ["execution:0000000000000004"]
    assert links[1]["parent"] == "execution:0000000000000003"
