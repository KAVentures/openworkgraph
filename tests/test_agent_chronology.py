"""Actor isolation and UTC chronology for derived agent evidence."""
from server.agent_execution_traces import _dedupe_events
from server.agent_workflows import _ts, stitch_agent_workflows
from server.context_execution_linkage import _agent_groups


def event(event_id, actor, observed_at, kind):
    return {
        'event_id': event_id, 'actor_id': actor, 'source': 'agent',
        'event_type': f'agent_{kind}', 'observed_at': observed_at,
        'metadata': {'trace': {'run_id': 'same-run'}, 'status': 'success'},
    }


def test_runs_with_equal_ids_stay_separate_by_actor():
    events = [event('a-start', 'alice', '2026-01-01T10:00:00+02:00', 'run_started'),
              event('b-start', 'bob', '2026-01-01T08:01:00Z', 'run_started'),
              event('a-end', 'alice', '2026-01-01T08:02:00Z', 'run_finished'),
              event('b-end', 'bob', '2026-01-01T08:03:00Z', 'run_finished')]
    links = stitch_agent_workflows(events)
    assert len(links) == 2
    by_actor = {item['agent_actor_id']: item for item in links}
    assert by_actor['alice']['agent_finished_at'] == '2026-01-01T08:02:00Z'
    assert by_actor['bob']['agent_finished_at'] == '2026-01-01T08:03:00Z'


def test_agent_groups_and_deduplication_use_instants_not_offset_text():
    events = [event('later', 'alice', '2026-01-01T08:02:00Z', 'tool_call'),
              event('early', 'alice', '2026-01-01T10:00:00+02:00', 'tool_call'),
              event('middle', 'alice', '2026-01-01T08:01:00', 'tool_call')]
    assert [row['event_id'] for row in _agent_groups(events)[0]] == ['early', 'middle', 'later']
    assert [row['event_id'] for row in _dedupe_events(events)] == ['early', 'middle', 'later']
    assert _ts('2026-01-01T08:01:00') == _ts('2026-01-01T08:01:00Z')


def test_cross_sensor_deduplication_is_scoped_to_trace():
    from server.context_execution_linkage import _dedupe_cross_sensor_events

    def tool(key, trace_id, sensor, run='run'):
        value = event(key, 'alice', '2026-01-01T08:00:00Z', 'tool_call')
        value['sensor_id'] = sensor
        value['metadata']['operation'] = 'tool_call'
        value['metadata']['trace'] = {'run_id': run, 'trace_id': trace_id, 'span_id': 'same-span'}
        return value

    rows = [tool('native', 'trace-a', 'agent:native-session:claude'),
            tool('hook', 'trace-a', 'agent:hook', run='prompt-turn'),
            tool('other-trace', 'trace-b', 'agent:hook')]
    result = _dedupe_cross_sensor_events(rows)
    assert [row['event_id'] for row in result] == ['hook', 'other-trace']
    assert [row['event_id'] for row in _dedupe_events(rows)] == ['hook', 'other-trace']
    # Without a trace or session there is no evidence the spans are the same.
    for row in rows:
        row['metadata']['trace'].pop('trace_id')
    assert len(_dedupe_cross_sensor_events(rows)) == 3
