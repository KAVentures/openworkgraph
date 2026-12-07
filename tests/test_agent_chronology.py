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
