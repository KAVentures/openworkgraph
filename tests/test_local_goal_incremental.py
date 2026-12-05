"""Local goal continuation stays bound to context and current history access."""
import base64
import sqlite3
from types import SimpleNamespace

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from mcp_server import compact, goal_cursor
from mcp_server.history_guard import install_history_guard
from server import mcp_trace


def test_local_goal_pages_recheck_history_access_and_bind_cursor(tmp_path, monkeypatch):
    db_path = tmp_path / 'events.db'
    with sqlite3.connect(db_path) as db:
        db.execute('CREATE TABLE events (id INTEGER PRIMARY KEY, event_id TEXT, observed_at TEXT, '
                   'app TEXT, window_title TEXT, event_type TEXT, duration_seconds REAL, '
                   'source TEXT, session_id TEXT, metadata_json TEXT)')
        db.executemany("INSERT INTO events VALUES (?,?,?,'Chrome','prepare invoice document',"
                       "'focus_span',1,'desktop',?,'{}')", [
            (i, f'e{i}', f'2026-10-08T08:00:0{i}Z', f's{i}') for i in range(1, 4)])
    def connect():
        db = sqlite3.connect(db_path)
        db.row_factory = sqlite3.Row
        return db
    monkeypatch.setattr(mcp_trace, 'connect', connect)
    lease = {'mode': 'all_saved'}
    def get(path, params=None):
        if path == '/v1/history/ai-access':
            return {'access': dict(lease)}
        assert path == '/v1/workflow-trace'
        return mcp_trace.workflow_trace(**(params or {}))
    runtime = SimpleNamespace(secure_get=get)
    install_history_guard(runtime)
    monkeypatch.setattr(compact.secure_runtime, 'secure_get', runtime.secure_get)
    monkeypatch.setattr(compact.secure_runtime, 'ensure_api_token', lambda: 'synthetic-secret')
    monkeypatch.setattr(compact.secure_runtime, '_client_id', lambda: 'test-client')
    monkeypatch.setattr(compact.core, '_begin', lambda _name: None)
    monkeypatch.setattr(compact.core, '_detail_level', lambda: None)
    monkeypatch.setattr(compact.core, '_audit_tool', lambda *_args: None)
    first = compact.get_goal_context('prepare invoice', scope='all', incremental=True,
                                     event_limit=1, since='2026-10-08T08:00:00Z')
    assert first['examples'][0]['anchor_event_id'] == 'e1'
    assert first['more_examples']['scope'] == 'current_page_only'
    assert first['representativeness']['scope'] == 'current_page_only'
    assert first['context_budget']['incremental_wrapper_excluded_from_answer_bytes'] is True
    token = first['incremental_page']['next_cursor']
    assert token and first['incremental_page']['has_more']
    boundary = first['incremental_page']['boundary_review']['next']
    assert boundary['available'] and boundary['omit_query']
    trace = compact.get_workflow_trace(**boundary['trace_window'])
    assert {'e1', 'e2'} <= {row['event_id'] for row in trace['rows']}
    compact_page = compact.get_goal_context('prepare invoice', scope='all', incremental=True,
        event_limit=3, max_examples=1, since='2026-10-08T08:00:00Z', until='2026-10-08T08:00:04Z')
    assert compact_page['more_examples']['has_more'] and compact_page['incremental_page']['review_page_before_advancing']
    assert compact_page['more_examples']['next_call']['omit_cursor_for_first_page'] is True
    seen = [event['event_id'] for example in compact_page['examples'] for event in example['events']]
    repeated = compact.get_goal_context('prepare invoice', scope='all', incremental=True,
        event_limit=3, max_examples=1, since='2026-10-08T08:00:00Z', until='2026-10-08T08:00:04Z',
        seen_event_ids=seen)
    assert repeated['examples'] and repeated['examples'][0]['anchor_event_id'] not in seen
    page_review = compact_page['incremental_page']['boundary_review']['page']
    page_trace = compact.get_workflow_trace(**page_review['trace_window'])
    assert {row['event_id'] for row in page_trace['rows']} == {'e1', 'e2', 'e3'}
    decoded = base64.urlsafe_b64decode(token + '=' * (-len(token) % 4))
    assert b'prepare invoice' not in decoded and b'2026-10-08' not in decoded
    lease.update(mode='selected_range', since='2026-10-08T08:00:03Z', until='2026-10-08T08:00:04Z')
    second = compact.get_goal_context('prepare invoice', scope='all', incremental=True, cursor=token,
                                      event_limit=1, seen_event_ids=['e1'])
    assert second['examples'][0]['anchor_event_id'] == 'e3'
    assert second['incremental_page']['has_more'] is False
    assert second['deduplication']['seen_event_ids_given'] == 1
    assert not second['incremental_page']['boundary_review']['previous']['available']
    assert 'e2' not in str(second)
    for args in ({'goal': 'different goal', 'scope': 'all'},
                 {'goal': 'prepare invoice', 'scope': 'current'}):
        with pytest.raises(ToolError, match='restart pagination'):
            compact.get_goal_context(**args, incremental=True, cursor=token)
    with pytest.raises(ToolError, match='restart pagination'):
        compact.get_goal_context('prepare invoice', scope='all', incremental=True, cursor=token,
                                 since='2026-10-08T08:00:02Z')
    with pytest.raises(ToolError, match='incremental mode'):
        compact.get_goal_context('prepare invoice', scope='all', cursor=token)


def test_local_goal_cursor_rejects_tampering_and_oversize():
    context = dict(secret='synthetic', goal='prepare invoice', scope='all', client='client')
    token = goal_cursor.seal('opaque-source', **context)
    assert goal_cursor.open_cursor(token, **context) == 'opaque-source'
    with pytest.raises(ValueError, match='restart pagination'):
        goal_cursor.open_cursor(token, **(context | {'client': 'other'}))
    altered = token[:-1] + ('A' if token[-1] != 'A' else 'B')
    with pytest.raises(ValueError, match='restart pagination'):
        goal_cursor.open_cursor(altered, **context)
    with pytest.raises(ValueError, match='size budget'):
        goal_cursor.seal('x' * 1200, **context)


def test_incremental_goal_recovers_compact_window_omission_before_advancing(tmp_path, monkeypatch):
    db_path = tmp_path / 'events.db'
    with sqlite3.connect(db_path) as db:
        db.execute('CREATE TABLE events (id INTEGER PRIMARY KEY, event_id TEXT, observed_at TEXT, '
                   'app TEXT, window_title TEXT, event_type TEXT, duration_seconds REAL, '
                   'source TEXT, session_id TEXT, metadata_json TEXT)')
        db.executemany("INSERT INTO events VALUES (?,?,?,'App',?,'screen_click',1,'desktop','s','{}')", [
            (i + 1, str(i), f'2026-10-08T08:00:0{i}Z', 'Supplier invoice' if i == 3 else 'Invoice')
            for i in range(8)])
    def connect():
        db = sqlite3.connect(db_path)
        db.row_factory = sqlite3.Row
        return db
    monkeypatch.setattr(mcp_trace, 'connect', connect)
    monkeypatch.setattr(compact.secure_runtime, 'secure_get', lambda _path, params: mcp_trace.workflow_trace(**params))
    monkeypatch.setattr(compact.secure_runtime, 'ensure_api_token', lambda: 'synthetic-secret')
    monkeypatch.setattr(compact.secure_runtime, '_client_id', lambda: 'test-client')
    monkeypatch.setattr(compact.core, '_begin', lambda _name: None)
    monkeypatch.setattr(compact.core, '_finish', lambda _name, value: value)
    first = compact.get_goal_context('Supplier invoice', scope='all', incremental=True, event_limit=8, max_examples=1)
    seen = [item['event_id'] for example in first['examples'] for item in example['events']]
    assert first['more_examples']['has_more'] and first['incremental_page']['review_page_before_advancing']
    repeated = compact.get_goal_context('Supplier invoice', scope='all', incremental=True, event_limit=8,
                                        max_examples=1, seen_event_ids=seen)
    assert [item['event_id'] for example in repeated['examples'] for item in example['events']] == ['7']
    assert not repeated['more_examples']['has_more']
