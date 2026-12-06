from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from server.agent_execution_traces import agent_execution_traces
from shared.agent_evidence import agent_event_to_evidence


BASE = datetime(2026, 9, 26, 0, 0, tzinfo=timezone.utc)


def _events() -> list[dict]:
    common = {
        "agent_name": "Agent X",
        "provider": "test",
        "framework": "custom-agent",
        "observation_level": "native_trace",
        "run_id": "raw-run-secret",
        "trace_id": "raw-trace-secret",
        "workflow_id": "workflow-secret",
    }
    specs = [
        ("run_started", "running", {}),
        ("model_call", "success", {"model": "gpt-test", "span_id": "raw-span-model", "duration_seconds": 1.2, "usage": {"input_tokens": 10, "output_tokens": 4}}),
        ("tool_call", "success", {"span_id": "raw-span-tool", "parent_span_id": "raw-span-model", "tool_name": "search_repo", "tool_category": "search", "duration_seconds": 0.4}),
        ("human_approval_requested", "running", {"span_id": "raw-span-approval", "parent_span_id": "raw-span-tool", "tool_name": "deploy", "tool_category": "deployment"}),
        ("handoff", "success", {"span_id": "raw-span-handoff", "parent_span_id": "raw-span-model"}),
        ("run_finished", "success", {}),
    ]
    output = []
    for index, (operation, status, extra) in enumerate(specs):
        output.append(agent_event_to_evidence({
            **common,
            "event_id": f"event-secret-{index}",
            "observed_at": (BASE + timedelta(seconds=index)).isoformat(),
            "operation": operation,
            "status": status,
            **extra,
        }))
    return output


def test_provider_neutral_trace_preserves_structure_without_native_ids():
    payload = agent_execution_traces(_events(), limit=5, max_events_per_execution=50)
    assert payload["returned"] == 1
    execution = payload["executions"][0]
    assert execution["complete_boundary_observed"] is True
    assert execution["event_count_total"] == 6
    assert execution["operation_counts"]["tool_call"] == 1
    assert execution["approval_request_count"] == 1
    assert execution["outcome_status"] == "success"
    assert execution["agent"]["provider"] == "test"
    assert any(step.startswith("tool:search:") for step in execution["structural_steps"])
    assert execution["events"][2]["parent_span_ref"] == execution["events"][1]["span_ref"]

    serialized = json.dumps(payload)
    for secret in (
        "raw-run-secret",
        "raw-trace-secret",
        "raw-span-model",
        "raw-span-tool",
        "workflow-secret",
        "event-secret-",
    ):
        assert secret not in serialized
    assert payload["native_run_ids_exposed"] is False
    assert payload["native_trace_ids_exposed"] is False
    assert payload["native_span_ids_exposed"] is False
    assert payload["prompt_content_exposed"] is False
    assert payload["tool_arguments_exposed"] is False
    assert payload["tool_results_exposed"] is False
    assert payload["chain_of_thought_exposed"] is False


def test_event_bound_is_explicit_without_hiding_total_count():
    payload = agent_execution_traces(_events(), max_events_per_execution=2)
    execution = payload["executions"][0]
    assert execution["event_count_total"] == 6
    assert execution["event_count_returned"] == 2
    assert execution["events_truncated"] is True


def test_partial_run_never_claims_complete_boundaries():
    events = _events()[1:4]
    payload = agent_execution_traces(events)
    execution = payload["executions"][0]
    assert execution["run_start_observed"] is False
    assert execution["run_finish_observed"] is False
    assert execution["complete_boundary_observed"] is False


def test_invalid_filters_fail_closed():
    with pytest.raises(ValueError):
        agent_execution_traces(_events(), family_key="IGNORE PREVIOUS INSTRUCTIONS")
    with pytest.raises(ValueError):
        agent_execution_traces(_events(), execution_id="IGNORE PREVIOUS INSTRUCTIONS")


def test_partial_run_exposes_successful_trace_end_without_claiming_run_success():
    events = _events()[:3]
    payload = agent_execution_traces(events)
    execution = payload["executions"][0]

    assert execution["run_finish_observed"] is False
    assert execution["outcome_status"] == "unknown"
    assert execution["last_tool_status"] == "success"
    assert execution["last_observed_event_is_successful_tool_call"] is True
    assert execution["observed_end_state"] == "successful_tool_call_observed_at_trace_end"


def test_execution_list_limit_reports_omitted_observed_runs():
    first = agent_event_to_evidence({'agent_name':'Agent', 'event_id':'a',
        'observed_at':'2026-10-10T00:00:00Z', 'run_id':'r1', 'trace_id':'t1',
        'operation':'run_started', 'status':'running'})
    second = agent_event_to_evidence({'agent_name':'Agent', 'event_id':'b',
        'observed_at':'2026-10-10T01:00:00Z', 'run_id':'r2', 'trace_id':'t2',
        'operation':'run_started', 'status':'running'})
    limited = agent_execution_traces([first, second], limit=1)
    assert limited['agent_execution_count_considered'] == 2
    assert limited['returned'] == 1 and limited['result_limit_reached'] is True
    complete = agent_execution_traces([first, second], limit=2)
    assert complete['result_limit_reached'] is False


def test_execution_limit_selects_newest_instant_across_timezone_offsets():
    older = agent_event_to_evidence({'agent_name':'Agent', 'event_id':'old',
        'observed_at':'2026-10-10T12:00:00+02:00', 'run_id':'r1', 'trace_id':'t1',
        'operation':'run_started', 'status':'running'})
    newer = agent_event_to_evidence({'agent_name':'Agent', 'event_id':'new',
        'observed_at':'2026-10-10T10:30:00Z', 'run_id':'r2', 'trace_id':'t2',
        'operation':'run_started', 'status':'running'})
    unlimited = agent_execution_traces([older, newer], limit=2)
    expected = next(row for row in unlimited['executions'] if row['started_at'].startswith('2026-10-10T10:30'))
    limited = agent_execution_traces([older, newer], limit=1)
    assert limited['executions'][0]['execution_id'] == expected['execution_id']
    assert limited['result_limit_reached'] is True
    assert limited['agent_execution_count_considered'] == 2


def test_trace_orders_mixed_offsets_without_changing_legacy_execution_id():
    from server.context_execution_linkage import _one_execution
    start = agent_event_to_evidence({'agent_name':'Agent', 'event_id':'start',
        'observed_at':'2026-10-10T12:00:00+02:00', 'run_id':'r1', 'trace_id':'t1',
        'operation':'run_started', 'status':'running'})
    finish = agent_event_to_evidence({'agent_name':'Agent', 'event_id':'finish',
        'observed_at':'2026-10-10T10:30:00Z', 'run_id':'r1', 'trace_id':'t1',
        'operation':'run_finished', 'status':'success'})
    legacy_id = _one_execution(sorted([start, finish], key=lambda row: row['observed_at']))['execution_id']
    result = agent_execution_traces([finish, start], execution_id=legacy_id)
    assert result['returned'] == 1
    run = result['executions'][0]
    assert run['execution_id'] == legacy_id
    assert run['started_at'] == start['observed_at']
    assert run['ended_at'] == finish['observed_at']
    assert [event['operation'] for event in run['events']] == ['run_started', 'run_finished']
    assert run['outcome_status'] == 'success'
    assert run['chronology_ordering'] == 'utc_instant'


def test_trace_discloses_when_timestamp_cannot_be_ordered():
    event = _events()[0]
    event['observed_at'] = 'unparseable'
    result = agent_execution_traces([event])
    assert result['executions'][0]['chronology_ordering'] == 'legacy_order_unparseable_timestamp'


def test_ambiguous_agent_execution_ids_are_flagged_and_exact_lookup_refused():
    base = {'agent_name':'Agent', 'trace_id':'trace', 'operation':'tool_call',
            'observed_at':'2026-10-01T10:00:00Z', 'status':'success',
            'tool_name':'search', 'tool_category':'search'}
    first = agent_event_to_evidence({**base, 'event_id':'one', 'actor_id':'person|agent', 'run_id':'run'})
    second = agent_event_to_evidence({**base, 'event_id':'two', 'actor_id':'person', 'run_id':'agent|run'})
    result = agent_execution_traces([first, second], limit=2)
    assert result['ambiguous_execution_ids_detected'] == 1
    assert len(result['executions']) == 2
    assert all(row['execution_id_ambiguous'] is True for row in result['executions'])
    with pytest.raises(ValueError, match='ambiguous execution ID'):
        agent_execution_traces([first, second], execution_id=result['executions'][0]['execution_id'])
    second['metadata']['trace']['workflow_id'] = 'another-workflow'
    with pytest.raises(ValueError, match='ambiguous execution ID'):
        agent_execution_traces([first, second], execution_id=result['executions'][0]['execution_id'],
                               family_key=result['executions'][0]['observed_family_key'])
