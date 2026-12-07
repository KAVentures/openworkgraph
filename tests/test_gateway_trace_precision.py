"""Hosted evidence retrieval preserves microsecond chronology on SQLite."""
import pytest

from gateway.auth import Principal
from gateway.db import GatewayDB
from gateway.query import _encode_cursor, workflow_trace


def test_gateway_trace_and_recent_rows_keep_microsecond_order_and_bounds(tmp_path):
    db = GatewayDB('sqlite:///' + str(tmp_path / 'gateway.db'))
    db.init()
    owner = Principal('device', 'device', 'org', 'alice', 'device', frozenset())
    # Event IDs oppose chronology, and two equivalent timestamps use different offsets.
    items = [('z', '2026-10-08T10:00:00+02:00'),
             ('a', '2026-10-08T08:00:00.000001Z'),
             ('m', '2026-10-08T08:00:00Z'),
             ('b', '2026-10-08T08:00:00.000002Z')]
    db.insert_events(owner, [{'event_id': event_id, 'observed_at': when,
                              'event_type': 'focus_span', 'app': 'Test'}
                             for event_id, when in items])
    for matcher in (None, lambda row: True):
        cursor, seen = None, []
        while True:
            page = workflow_trace(db, organization_id='org', actor_id='alice',
                                  cursor=cursor, limit=1, row_matcher=matcher)
            seen.extend(row['event_id'] for row in page['rows'])
            if not page['has_more']:
                break
            cursor = page['next_cursor']
        assert seen == ['m', 'z', 'a', 'b']
    narrowed = workflow_trace(db, organization_id='org', actor_id='alice',
                              since='2026-10-08T08:00:00.000001Z',
                              until='2026-10-08T08:00:00.000001Z')
    assert [row['event_id'] for row in narrowed['rows']] == ['a']
    assert [row['event_id'] for row in db.recent_rows(organization_id='org', actor_id='alice', limit=3)] == ['z', 'a', 'b']
    assert [row['event_id'] for row in db.recent_rows(organization_id='org', actor_id='alice',
        since='2026-10-08T08:00:00.000001Z')] == ['a', 'b']
    old = _encode_cursor({'snapshot_until': '2026-11-01T00:00:00Z',
                          'after_at': '2026-10-08T08:00:00Z', 'after_event_id': 'z'})
    with pytest.raises(ValueError, match='restart pagination'):
        workflow_trace(db, organization_id='org', cursor=old)


def test_paginated_mixed_offsets_match_independent_datetime_order(tmp_path):
    from datetime import datetime, timedelta, timezone
    import random
    rng = random.Random(261205)
    db = GatewayDB('sqlite:///' + str(tmp_path / 'mixed.db'))
    db.init()
    owner = Principal('device', 'device', 'org', 'alice', 'device', frozenset())
    base = datetime(2026, 10, 8, tzinfo=timezone.utc)
    records = []
    for i in range(90):
        moment = base + timedelta(microseconds=rng.randrange(2000))
        offset = timezone(timedelta(hours=rng.choice([-5, 0, 2, 5])))
        records.append((f'{89-i:03}', moment.astimezone(offset)))
    db.insert_events(owner, [{'event_id': key, 'observed_at': instant.isoformat(),
                              'event_type': 'focus_span'} for key, instant in records])
    expected = [key for key, _ in sorted(records, key=lambda row: (row[1], row[0]))]
    seen, cursor = [], None
    while True:
        page = workflow_trace(db, organization_id='org', actor_id='alice', cursor=cursor, limit=7)
        seen.extend(row['event_id'] for row in page['rows'])
        if not page['has_more']:
            break
        cursor = page['next_cursor']
    assert seen == expected


def test_time_bound_does_not_claim_to_freeze_late_arrivals(tmp_path):
    from gateway.plugin_redaction import project
    db = GatewayDB('sqlite:///' + str(tmp_path / 'late.db'))
    db.init()
    owner = Principal('device', 'device', 'org', 'alice', 'device', frozenset())
    def event(key, second):
        return {'event_id': key, 'observed_at': f'2026-10-08T08:00:0{second}Z',
                'event_type': 'focus_span'}
    db.insert_events(owner, [event('first', 2), event('last', 4)])
    first = workflow_trace(db, organization_id='org', actor_id='alice', limit=1)
    assert first['pagination_contract']['database_snapshot'] is False
    db.insert_events(owner, [event('late', 1)])
    second = workflow_trace(db, organization_id='org', actor_id='alice',
                            cursor=first['next_cursor'], limit=1)
    assert [row['event_id'] for row in second['rows']] == ['last']
    public = project(second, secret='synthetic-key', principal='alice')
    assert public['pagination_contract']['late_arrivals_before_cursor_may_be_missed'] is True
    assert public['pagination_contract']['database_snapshot'] is False


def test_gateway_lexical_search_treats_sql_wildcards_as_literals(tmp_path):
    db = GatewayDB('sqlite:///' + str(tmp_path / 'literal.db'))
    db.init()
    owner = Principal('device', 'device', 'org', 'alice', 'device', frozenset())
    titles = [('literal1', 'INV_42'), ('wildcard', 'INVX42'), ('literal2', 'INV_42 duplicate'),
              ('special', 'urgent!_%'), ('other', 'urgent!Xany')]
    db.insert_events(owner, [{'event_id': key, 'observed_at': f'2026-10-08T08:00:0{i}Z',
        'event_type': 'focus_span', 'window_title': title} for i, (key, title) in enumerate(titles)])
    first = workflow_trace(db, organization_id='org', actor_id='alice', query='INV_42', limit=1)
    assert [row['event_id'] for row in first['rows']] == ['literal1']
    second = workflow_trace(db, organization_id='org', actor_id='alice', cursor=first['next_cursor'], limit=1)
    assert [row['event_id'] for row in second['rows']] == ['literal2']
    assert [row['event_id'] for row in workflow_trace(db, organization_id='org', actor_id='alice', query='urgent!_%')['rows']] == ['special']
    assert [row['event_id'] for row in workflow_trace(db, organization_id='org', actor_id='alice', query='%')['rows']] == ['special']


def test_gateway_sqlite_unicode_casefold_respects_actor_scope(tmp_path):
    db = GatewayDB('sqlite:///' + str(tmp_path / 'unicode.db'))
    db.init()
    alice = Principal('device', 'device', 'org', 'alice', 'device', frozenset())
    bob = Principal('device', 'device', 'org', 'bob', 'device', frozenset())
    def event(key, title):
        return {'event_id': key, 'observed_at': '2026-10-08T08:00:00Z',
                'event_type': 'focus_span', 'window_title': title}
    db.insert_events(alice, [event('swedish', 'ÖVERLÄMNING_42'), event('similar', 'ÖVERLÄMNINGX42'),
                             event('german', 'Straße')])
    db.insert_events(bob, [event('foreign', 'ÖVERLÄMNING_42')])
    page = workflow_trace(db, organization_id='org', actor_id='alice', query='överlämning_42')
    assert [row['event_id'] for row in page['rows']] == ['swedish']
    assert [row['event_id'] for row in workflow_trace(db, organization_id='org', actor_id='alice', query='STRASSE')['rows']] == ['german']


def test_trace_index_narrows_exact_instant_work_and_preserves_legacy_formats(tmp_path, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from gateway import db as gateway_db
    from gateway.auth import Principal

    db = gateway_db.GatewayDB(f"sqlite:///{tmp_path / 'indexed.db'}")
    db.init()
    principal = Principal('token', 'device', 'org', 'actor', 'device', frozenset())
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    db.insert_events(principal, [
        {'event_id': f'event-{i:04}', 'observed_at': (base + timedelta(seconds=i)).isoformat()}
        for i in range(3000)
    ])
    original = gateway_db.trace_instant_microseconds
    calls = []
    def counted(value):
        calls.append(value)
        return original(value)
    monkeypatch.setattr(gateway_db, 'trace_instant_microseconds', counted)
    page = db.trace_rows(organization_id='org', actor_id='actor',
        after_at=(base + timedelta(seconds=2900)).isoformat(), after_event_id='event-2900',
        until=(base + timedelta(seconds=2999)).isoformat(), limit=5)
    assert [row['event_id'] for row in page] == [f'event-{i:04}' for i in range(2901, 2906)]
    assert len(calls) < 400  # The exact parser does not inspect the whole history.

    # Python accepts basic ISO dates which SQLite's date parser cannot index.
    # Their presence triggers exact ordering instead of dropping those rows.
    db.insert_events(principal, [{'event_id': 'basic', 'observed_at': '20260101T004821+0000'}])
    page = db.trace_rows(organization_id='org', actor_id='actor',
        after_at=(base + timedelta(seconds=2900)).isoformat(), after_event_id='event-2900',
        until=(base + timedelta(seconds=2903)).isoformat(), limit=10)
    assert [row['event_id'] for row in page] == ['basic', 'event-2901', 'event-2902', 'event-2903']
