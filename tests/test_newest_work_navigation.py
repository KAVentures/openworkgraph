"""Recent-first OWG navigation must not invert the legacy canonical trace.

Synthetic 900-event history deliberately buries an old agreement behind many
newer work events. No real user evidence or saved history is loaded.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

from server import mcp_trace


def _make_db(tmp_path):
    path = tmp_path / "events.db"
    with sqlite3.connect(path) as con:
        con.execute("""CREATE TABLE events (
            id INTEGER PRIMARY KEY, event_id TEXT, observed_at TEXT,
            app TEXT, window_title TEXT, event_type TEXT, duration_seconds REAL,
            source TEXT, session_id TEXT, metadata_json TEXT
        )""")
        base = datetime(2026, 10, 8, tzinfo=timezone.utc)
        rows = [
            (i + 1, f"event-{i:04d}", (base + timedelta(seconds=30 * i)).isoformat(),
             "Oneflow" if i == 10 else "Gmail",
             "Samarbetsavtal Oneflow" if i == 10 else "Inbox noise",
             "focus_span", 30.0, "desktop", "session-1", "{}")
            for i in range(900)
        ]
        con.executemany("INSERT INTO events VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
    def connect():
        c = sqlite3.connect(path)
        c.row_factory = sqlite3.Row
        return c
    return connect


def test_trace_oldest_default_and_newest_cursor_have_no_skips(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_trace, "connect", _make_db(tmp_path))
    legacy = mcp_trace.workflow_trace(scope="all", limit=5)
    assert legacy["rows"][0]["event_id"] == "event-0000"
    assert legacy["order"] == "oldest"
    assert legacy["rows"][-1]["event_id"] == "event-0004"

    newest = mcp_trace.workflow_trace(scope="all", limit=5, order="newest")
    assert newest["rows"][0]["event_id"] == "event-0899"
    assert newest["rows"][-1]["event_id"] == "event-0895"
    assert newest["next_cursor"]
    next_page = mcp_trace.workflow_trace(scope="all", cursor=newest["next_cursor"],
                                         limit=5, order="newest")
    assert [x["event_id"] for x in next_page["rows"]] == [
        f"event-{n:04d}" for n in range(894, 889, -1)
    ]
    assert set(x["event_id"] for x in newest["rows"]).isdisjoint(
        x["event_id"] for x in next_page["rows"]
    )


def test_current_trace_clamps_dates_and_rejects_scope_or_run_changes(tmp_path, monkeypatch):
    import pytest
    connect = _make_db(tmp_path)
    monkeypatch.setattr(mcp_trace, 'connect', connect)
    state_dir = tmp_path / 'capture'
    state_dir.mkdir()
    state = state_dir / 'capture_control.json'
    monkeypatch.setenv('WORKFLOW_OBSERVER_DATA', str(state_dir))
    monkeypatch.setenv('WORKFLOW_OBSERVER_RUN_STARTED_AT', '2026-10-08T00:00:00Z')
    state.write_text(json.dumps({'run_started_at': '2026-10-08T00:01:00Z', 'generation': 1}))
    first = mcp_trace.workflow_trace(scope='current', since='2026-10-08T00:00:00Z', limit=1)
    assert first['rows'][0]['event_id'] == 'event-0002'
    assert first['since'] == '2026-10-08T00:01:00Z'
    following = mcp_trace.workflow_trace(cursor=first['next_cursor'], limit=1)
    assert following['scope'] == 'current' and following['rows'][0]['event_id'] == 'event-0003'
    with pytest.raises(ValueError, match='scope; restart pagination'):
        mcp_trace.workflow_trace(scope='all', cursor=first['next_cursor'])
    old_history = mcp_trace.workflow_trace(scope='all', limit=1)
    with pytest.raises(ValueError, match='scope; restart pagination'):
        mcp_trace.workflow_trace(scope='current', cursor=old_history['next_cursor'])
    assert mcp_trace.workflow_trace(cursor=old_history['next_cursor'], limit=1)['scope'] == 'all'
    state.write_text(json.dumps({'run_started_at': '2026-10-08T00:01:00Z', 'generation': 2}))
    with pytest.raises(ValueError, match='boundary changed; restart pagination'):
        mcp_trace.workflow_trace(cursor=first['next_cursor'])
    state.write_text(json.dumps({'run_started_at': '2026-10-08T00:02:00Z', 'generation': 3}))
    with pytest.raises(ValueError, match='boundary changed; restart pagination'):
        mcp_trace.workflow_trace(cursor=first['next_cursor'])
    assert mcp_trace.workflow_trace(scope='current', limit=1)['rows'][0]['event_id'] == 'event-0004'
    state.write_text('{invalid')
    with pytest.raises(ValueError, match='boundary unavailable'):
        mcp_trace.workflow_trace(scope='current')
    state.unlink()
    monkeypatch.delenv('WORKFLOW_OBSERVER_RUN_STARTED_AT')
    with pytest.raises(ValueError, match='boundary unavailable'):
        mcp_trace.workflow_trace(scope='current')
    assert mcp_trace.workflow_trace(scope='all', limit=1)['rows']


def test_newest_search_finds_old_oneflow_goal_even_after_900_events(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_trace, "connect", _make_db(tmp_path))
    oldest = mcp_trace.workflow_trace(scope="all", limit=50, order="newest")
    assert all("Samarbetsavtal" not in row["window_title"] for row in oldest["rows"])
    relevant = mcp_trace.workflow_trace(scope="all", limit=50,
                                        query="Oneflow", order="newest")
    assert [x["event_id"] for x in relevant["rows"]] == ["event-0010"]
    assert relevant["query_applied"] is True


def test_search_completeness_uses_effective_cursor_filters_and_page_scope(tmp_path, monkeypatch):
    from mcp_server import compact
    monkeypatch.setattr(mcp_trace, "connect", _make_db(tmp_path))
    monkeypatch.setattr(compact.core, "_begin", lambda _name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda _name, value: value)
    monkeypatch.setattr(compact.secure_runtime, "secure_get",
                        lambda _path, params: mcp_trace.workflow_trace(**params))
    first = compact.search_work(query="Inbox", scope="all", limit=500)
    assert first["completeness"]["state"] == "partial_more_pages"
    cursor = first["completeness"]["next_cursor"]
    import pytest
    with pytest.raises(ValueError, match='scope; restart pagination'):
        compact.search_work(query="wrong", scope="current", limit=500, cursor=cursor)
    final = compact.search_work(query="wrong", limit=500, cursor=cursor)
    assert final["query"] is None and final["query_source"] == "cursor"
    assert final['match_fields']['basis'] == 'cursor_query_not_available'
    assert final["completeness"]["state"] == "final_page_prior_pages_required"
    assert final["completeness"]["window"]["scope"] == "all"
    assert final["completeness"]["matching"] == "lexical"
    assert final["completeness"]["total_matches"] == 899
    assert len(first["trace"]["rows"]) + len(final["trace"]["rows"]) == 899
    assert final["completeness"]["window"]["snapshot_until"] == first["trace"]["snapshot_until"]
    assert final['trace']['pagination_contract']['database_snapshot'] is False
    compact_page = compact.get_workflow_trace(scope='all', limit=1)
    assert compact_page['pagination_contract']['late_arrivals_before_cursor_may_be_missed'] is True
    narrowed = compact.search_work(scope="all", cursor=cursor, limit=500,
                                   since="2026-10-08T04:11:00+00:00")
    assert narrowed["completeness"]["window"]["since"] == "2026-10-08T04:11:00+00:00"
    assert narrowed["completeness"]["state"] == "final_page_prior_pages_required"
    assert narrowed["trace"]["rows"][0]["observed_at"] >= "2026-10-08T04:11:00+00:00"

    empty = compact.search_work(query="missing", scope="all")
    assert empty["completeness"]["state"] == "no_lexical_match_in_window"
    query_free = compact.search_work(scope="all", limit=500)
    assert query_free["completeness"]["state"] == "partial_more_pages"
    assert query_free["completeness"]["matching"] == "none_query_free_page"


def test_local_trace_pages_by_instant_across_timestamp_encodings(tmp_path, monkeypatch):
    import pytest
    connect = _make_db(tmp_path)
    with connect() as db:
        db.execute("DELETE FROM events")
        # IDs deliberately disagree with textual timestamp order and two rows
        # denote the same instant using different offsets.
        rows = [(1, 'a', '2026-10-08T10:00:00+02:00'),
                (2, 'b', '2026-10-08T08:00:00Z'),
                (3, 'c', '2026-10-08T07:59:59Z'),
                (4, 'd', '2026-10-08T08:00:01+00:00'),
                (5, 'e', '2026-10-08T08:00:00.000001Z')]
        db.executemany("INSERT INTO events VALUES (?,?,?,'App','Title','focus_span',1,'desktop','s','{}')", rows)
    monkeypatch.setattr(mcp_trace, "connect", connect)
    for token_mode in (False, True):
        monkeypatch.setattr(mcp_trace, "_redacted_token_query", lambda _query: token_mode)
        monkeypatch.setattr(mcp_trace, "_matches_redacted_token", lambda _row, _query: True)
        for order, expected in (("oldest", ['c', 'a', 'b', 'e', 'd']), ("newest", ['d', 'e', 'b', 'a', 'c'])):
            found, cursor = [], None
            while True:
                page = mcp_trace.workflow_trace(scope="all", query="PERSON_ABCD" if token_mode else None,
                                                order=order, limit=1, cursor=cursor)
                found.extend(row['event_id'] for row in page['rows'])
                if not page['has_more']:
                    break
                cursor = page['next_cursor']
            assert found == expected
    legacy = mcp_trace._encode_cursor({'snapshot_until': '2026-11-01T00:00:00Z',
                                      'after_at': '2026-10-08T08:00:00Z', 'after_id': 2})
    for cursor in (legacy, 'invalid'):
        with pytest.raises(ValueError, match='restart pagination'):
            mcp_trace.workflow_trace(scope='all', cursor=cursor)


def test_trace_coarse_time_bounds_can_use_existing_instant_index(tmp_path):
    connect = _make_db(tmp_path)
    with connect() as db:
        db.execute('CREATE INDEX idx_events_instant ON events(julianday(observed_at), event_id)')
        mcp_trace._install_trace_instant(db)
        clauses, params = mcp_trace._filter_clauses(snapshot_until='2026-10-09T00:00:00Z',
            since='2026-10-08T00:00:00Z', until=None, query=None, app_name=None, session_id=None)
        plan = db.execute('EXPLAIN QUERY PLAN SELECT * FROM events WHERE ' + ' AND '.join(clauses), params).fetchall()
        assert any('idx_events_instant' in str(tuple(row)) for row in plan)


def test_local_cursor_excludes_late_appends_in_both_matching_modes(tmp_path, monkeypatch):
    import pytest
    connect = _make_db(tmp_path)
    with connect() as db:
        db.execute('DELETE FROM events')
        db.executemany("INSERT INTO events VALUES (?,?,?,'App','Title','focus_span',1,'desktop','s','{}')",
                       [(1, 'first', '2026-10-08T08:00:02Z'),
                        (2, 'last', '2026-10-08T08:00:04Z')])
    monkeypatch.setattr(mcp_trace, 'connect', connect)
    for token_mode in (False, True):
        monkeypatch.setattr(mcp_trace, '_redacted_token_query', lambda _q: token_mode)
        monkeypatch.setattr(mcp_trace, '_matches_redacted_token', lambda _row, _q: True)
        first = mcp_trace.workflow_trace(scope='all', query='PERSON_ABCD' if token_mode else None, limit=1)
        assert first['pagination_contract']['later_appends_excluded_when_cursor_unchanged'] is True
        watermark = mcp_trace._decode_cursor(first['next_cursor'])['max_event_row_id']
        with connect() as db:
            db.executemany("INSERT INTO events VALUES (?,?,?,'App','Title','focus_span',1,'desktop','s','{}')",
                           [(watermark + 1, 'late_before_' + str(token_mode), '2026-10-08T08:00:01Z'),
                            (watermark + 2, 'late_after_' + str(token_mode), '2026-10-08T08:00:03Z')])
        second = mcp_trace.workflow_trace(scope='all', cursor=first['next_cursor'], limit=20)
        assert not {'late_before_' + str(token_mode), 'late_after_' + str(token_mode)} & {
            row['event_id'] for row in second['rows']}
        assert second['total'] == first['total']
        fresh = mcp_trace.workflow_trace(scope='all', query='PERSON_ABCD' if token_mode else None, limit=20)
        assert {'late_before_' + str(token_mode), 'late_after_' + str(token_mode)} <= {
            row['event_id'] for row in fresh['rows']}
        # Remove new rows before testing the other matching mode.
        with connect() as db:
            db.execute('DELETE FROM events WHERE id > ?', (watermark,))
        legacy = mcp_trace._decode_cursor(first['next_cursor'])
        legacy['version'] = 2
        with pytest.raises(ValueError, match='restart pagination'):
            mcp_trace.workflow_trace(scope='all', cursor=mcp_trace._encode_cursor(legacy))


def test_local_lexical_search_treats_sql_wildcards_as_literals(tmp_path, monkeypatch):
    connect = _make_db(tmp_path)
    with connect() as db:
        db.execute('DELETE FROM events')
        rows = [(1, 'literal1', 'INV_42'), (2, 'wildcard', 'INVX42'),
                (3, 'literal2', 'INV_42 duplicate'), (4, 'special', 'urgent!_%'),
                (5, 'other', 'urgent!Xany')]
        db.executemany("INSERT INTO events VALUES (?,?,?,'App',?,'focus_span',1,'desktop','s','{}')",
            [(i, key, f'2026-10-08T08:00:0{i}Z', title) for i, key, title in rows])
    monkeypatch.setattr(mcp_trace, 'connect', connect)
    first = mcp_trace.workflow_trace(scope='all', query='INV_42', limit=1)
    assert first['total'] == 2 and [row['event_id'] for row in first['rows']] == ['literal1']
    second = mcp_trace.workflow_trace(scope='all', cursor=first['next_cursor'], limit=1)
    assert [row['event_id'] for row in second['rows']] == ['literal2']
    assert [row['event_id'] for row in mcp_trace.workflow_trace(scope='all', query='urgent!_%')['rows']] == ['special']
    assert [row['event_id'] for row in mcp_trace.workflow_trace(scope='all', query='%')['rows']] == ['special']


def test_local_unicode_casefold_search_and_app_filter(tmp_path, monkeypatch):
    connect = _make_db(tmp_path)
    with connect() as db:
        db.execute('DELETE FROM events')
        rows = [(1, 'swedish', 'ÅTGÄRDER', 'ÖVERLÄMNING_42'),
                (2, 'similar', 'ÅTGÄRDER', 'överlämningX42'),
                (3, 'german', 'Other', 'Straße')]
        db.executemany("INSERT INTO events VALUES (?,?,?,?,?,'focus_span',1,'desktop','s','{}')",
            [(i, key, f'2026-10-08T08:00:0{i}Z', app, title) for i, key, app, title in rows])
    monkeypatch.setattr(mcp_trace, 'connect', connect)
    page = mcp_trace.workflow_trace(scope='all', query='överlämning_42', app_name='åtgärder')
    assert [row['event_id'] for row in page['rows']] == ['swedish']
    assert [row['event_id'] for row in mcp_trace.workflow_trace(scope='all', query='STRASSE')['rows']] == ['german']


def test_redacted_ai_search_does_not_filter_on_hidden_raw_names(tmp_path, monkeypatch):
    from server import ai_context
    connect = _make_db(tmp_path)
    with connect() as db:
        db.execute('DELETE FROM events')
        db.executemany("INSERT INTO events VALUES (?,?,? ,?,?,'focus_span',1,'desktop','s','{}')",
            [(1, 'hidden', '2026-10-08T08:00:01Z', 'Anna Svensson', 'Contract for Anna Svensson'),
             (2, 'other', '2026-10-08T08:00:02Z', 'Chrome', 'open invoice'),
             (3, 'personal', '2026-10-08T08:00:03Z', 'WhatsApp', 'personal secret'),
             (4, 'private', '2026-10-08T08:00:04Z', 'Chrome', 'private secret - InPrivate')])
        db.execute("UPDATE events SET session_id='personal-session' WHERE event_id='personal'")
    monkeypatch.setattr(mcp_trace, 'connect', connect)
    monkeypatch.setattr(ai_context, 'ai_request_active', lambda: True)
    monkeypatch.setattr(ai_context, 'effective_detail', lambda: {'detail_level': 'redacted'})
    monkeypatch.setattr(ai_context, 'user_settings', lambda: {})
    def redact(value, _settings):
        import json
        return json.loads(json.dumps(value).replace('Anna Svensson', 'PERSON_TOKEN'))
    monkeypatch.setattr(ai_context, 'redact_contextually', redact)
    hidden = mcp_trace.workflow_trace(scope='all', query='anna')
    absent = mcp_trace.workflow_trace(scope='all', query='notpresent')
    assert hidden['rows'] == absent['rows'] == []
    assert hidden['search_coverage']['candidate_rows_scanned'] == absent['search_coverage']['candidate_rows_scanned'] == 4
    assert hidden['query_mode'] == 'redacted_visible'
    assert mcp_trace.workflow_trace(scope='all', app_name='Anna Svensson')['rows'] == []
    assert mcp_trace.workflow_trace(scope='all', query='personal secret')['rows'] == []
    assert mcp_trace.workflow_trace(scope='all', query='private secret')['rows'] == []
    assert mcp_trace.workflow_trace(scope='all', session_id='personal-session')['rows'] == []
    assert [row['event_id'] for row in mcp_trace.workflow_trace(scope='all', query='PERSON_TOKEN')['rows']] == ['hidden']
    import pytest
    def failed_projection(*_args):
        raise RuntimeError('private diagnostic must not escape')
    monkeypatch.setattr(ai_context, 'redact_contextually', failed_projection)
    with pytest.raises(ValueError, match='AI evidence search unavailable'):
        mcp_trace.workflow_trace(scope='all', query='anna')
    monkeypatch.setattr(ai_context, 'effective_detail', lambda: {'detail_level': 'full'})
    assert [row['event_id'] for row in mcp_trace.workflow_trace(scope='all', query='anna')['rows']] == ['hidden']
    assert mcp_trace.workflow_trace(scope='all', query='personal secret')['rows'] == []
    assert mcp_trace.workflow_trace(scope='all', query='private secret')['rows'] == []
    assert mcp_trace.workflow_trace(scope='all', session_id='personal-session')['rows'] == []


def test_redacted_ai_search_continues_after_empty_bounded_scan(tmp_path, monkeypatch):
    from server import ai_context
    connect = _make_db(tmp_path)
    with connect() as db:
        db.execute('DELETE FROM events')
        db.executemany("INSERT INTO events VALUES (?,?,?,'App',?,'focus_span',1,'desktop','s','{}')",
            [(i + 1, f'e{i}', (datetime(2026, 10, 8, tzinfo=timezone.utc) + timedelta(seconds=i)).isoformat(),
              'open needle' if i == 2001 else 'noise') for i in range(2002)])
    monkeypatch.setattr(mcp_trace, 'connect', connect)
    monkeypatch.setattr(ai_context, 'ai_request_active', lambda: True)
    monkeypatch.setattr(ai_context, 'effective_detail', lambda: {'detail_level': 'redacted'})
    monkeypatch.setattr(ai_context, 'user_settings', lambda: {})
    monkeypatch.setattr(ai_context, 'redact_contextually', lambda value, _settings: value)
    first = mcp_trace.workflow_trace(scope='all', query='needle', limit=10)
    assert first['rows'] == [] and first['has_more'] and first['total'] is None
    assert first['search_coverage']['scan_limit_reached'] is True
    second = mcp_trace.workflow_trace(scope='all', cursor=first['next_cursor'], limit=10)
    assert [row['event_id'] for row in second['rows']] == ['e2001']
    assert not second['has_more'] and second['total'] is None


def test_mcp_goal_finds_older_agreement_and_keeps_history_guard():
    code = r'''
from mcp_server import compact
from mcp.server.mcpserver.exceptions import ToolError
calls=[]
compact.core._begin=lambda *_: None
compact.core._finish=lambda _name, data: data
def fake_get(path, params=None):
    assert path == "/v1/workflow-trace"
    calls.append(dict(params or {}))
    if params.get("scope") == "all" and denied:
        raise ToolError("saved history permission denied")
    if params.get("query") in ("Samarbetsavtal", "oneflow"):
        return {"rows":[{"event_id":"old-contract",
          "observed_at":"2026-10-09T06:00:00Z",
          "window_title":"Samarbetsavtal Oneflow", "app":"Oneflow",
          "event_type":"focus_span", "source":"desktop",
          "session_id":"s1"}], "has_more":False}
    return {"rows":[{"event_id":f"noise-{i}",
      "observed_at":"2026-10-14T09:00:00Z",
      "window_title":"Gmail inbox", "app":"Gmail",
      "event_type":"focus_span", "source":"desktop",
      "session_id":"s2"} for i in range(400)],"has_more":True}
compact.secure_runtime.secure_get=fake_get
denied=False
answer=compact.get_goal_context("Samarbetsavtal Oneflow", scope="all")
assert answer["status"] == "possible_matches", answer
assert answer["examples"][0]["anchor_event_id"] == "old-contract"
assert calls[0]["order"] == "newest" and "query" not in calls[0]
assert len([call for call in calls if call.get("query")]) <= 4
assert any(call["order"] == "oldest" and "query" not in call and call.get("since")
           and call.get("until") for call in calls)
denied=True
try:
    compact.get_goal_context("Samarbetsavtal Oneflow", scope="all")
    raise AssertionError("history denial was ignored")
except ToolError:
    pass
'''
    root = Path(__file__).resolve().parents[1]
    run = subprocess.run([sys.executable, "-c", code], cwd=root,
                         capture_output=True, text=True, timeout=35)
    assert run.returncode == 0, run.stderr
