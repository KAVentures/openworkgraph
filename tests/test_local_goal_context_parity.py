"""Local get_goal_context stays behind the same history guard as canonical trace."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_local_goal_context_uses_authorized_raw_trace_without_new_access():
    code = r'''
from mcp_server import compact
from mcp.server.mcpserver.exceptions import ToolError
calls = []
compact.core._begin = lambda *_: None
compact.core._finish = lambda _name, result: result
def secure_get(path, params=None):
    calls.append((path, params))
    assert path == "/v1/workflow-trace"
    assert params["scope"] in ("current", "all")
    return {
        "rows": [
            {"observed_at": "2026-10-14T07:15:00Z",
             "event_id": "work-1", "source": "browser_extension",
             "session_id": "s1", "window_title": "Contract Medlink",
             "app": "Google Docs", "event_type": "browser_navigation"},
            {"observed_at": "2026-10-14T07:16:00Z",
             "event_id": "work-2", "source": "browser_extension",
             "session_id": "s1", "window_title": "Medlink contract amendment",
             "app": "Google Docs", "event_type": "browser_click"},
        ],
        "has_more": False,
    }
compact.secure_runtime.secure_get = secure_get
result = compact.get_goal_context(goal="Continue Medlink contract", scope="current")
assert result["status"] == "possible_matches", result
assert result["source"] == "authorized_local_canonical_workflow_trace"
assert result["history_access_not_bypassed"] is True
assert result["examples"][0]["anchor_event_id"] in {"work-1","work-2"}
assert calls[-1][1]["scope"] == "current"
all_result = compact.get_goal_context(
    goal="Continue Medlink contract",
    scope="all", since="2026-10-13T00:00:00Z",
)
assert all_result["scope_used"] == "all"
assert calls[-1][1]["since"] == "2026-10-13T00:00:00Z"
before = len(calls)
for bad in ("history", "week", "yesterday"):
    try:
        compact.get_goal_context(goal="Continue Medlink contract", scope=bad)
        raise AssertionError("invalid scope accepted")
    except ToolError:
        pass
assert len(calls) == before
'''
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT,
                            capture_output=True, text=True, timeout=35)
    assert result.returncode == 0, result.stderr


def test_goal_context_does_not_swallow_history_denials():
    code = r'''
from mcp_server import compact
from mcp.server.mcpserver.exceptions import ToolError
compact.core._begin = lambda *_: None
compact.secure_runtime.secure_get = lambda *_args, **_kw: (_ for _ in ()).throw(
    ToolError("Saved-history AI access is OFF.")
)
try:
    compact.get_goal_context(goal="Continue Medlink contract", scope="all")
    raise AssertionError("history denied but tool returned evidence")
except ToolError as exc:
    assert "OFF" in str(exc)
'''
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT,
                            capture_output=True, text=True, timeout=35)
    assert result.returncode == 0, result.stderr


def test_local_goal_recall_expands_older_anchor_with_query_free_context():
    code = r'''
from mcp_server import compact
from datetime import datetime
compact.core._begin = lambda *_: None
compact.core._finish = lambda _name, result: result
calls = []
anchor = {'event_id':'anchor', 'observed_at':'2026-10-14T07:15:00Z',
          'session_id':'s1', 'window_title':'Medlink contract',
          'app':'Google Docs', 'event_type':'browser_navigation'}
exception = {'event_id':'exception', 'observed_at':'2026-10-14T07:16:00Z',
             'session_id':'s1', 'window_title':'Approval rejected',
             'app':'Google Docs', 'event_type':'browser_click'}
def get(path, params=None):
    assert path == '/v1/workflow-trace'
    calls.append(params)
    if params.get('query'):
        return {'rows':[anchor] if params['query'] == 'medlink' else [], 'has_more':False}
    if params.get('order') == 'oldest':
        assert params['scope'] == 'all' and 'query' not in params
        assert datetime.fromisoformat(params['since']) >= datetime.fromisoformat('2026-10-14T07:14:00+00:00')
        assert datetime.fromisoformat(params['until']) <= datetime.fromisoformat('2026-10-14T07:17:00+00:00')
        return {'rows':[anchor,exception], 'has_more':True}
    return {'rows':[{'event_id':'recent', 'observed_at':'2026-10-15T08:00:00Z',
                     'session_id':'recent', 'window_title':'Unrelated',
                     'app':'Editor', 'event_type':'browser_click'}], 'has_more':True}
compact.secure_runtime.secure_get = get
result = compact.get_goal_context(goal='Continue Medlink contract', scope='all',
    since='2026-10-14T07:14:00+00:00', until='2026-10-14T07:17:00+00:00')
assert any(p.get('query') == 'medlink' for p in calls)
assert not any(p.get('query') == 'continue' for p in calls)
assert result['unfiltered_anchor_windows_fetched'] == 1
assert result['coverage']['source_limit_reached'] is True
assert any(e['event_id'] == 'exception' for x in result['examples'] for e in x['events'])
'''
    result = subprocess.run([sys.executable, '-c', code], cwd=ROOT,
                            capture_output=True, text=True, timeout=35)
    assert result.returncode == 0, result.stderr


def test_local_goal_optional_lookup_failure_preserves_partial_evidence_but_not_denials():
    code = r'''
import httpx
from mcp_server import compact
compact.core._begin = lambda *_: None
compact.core._finish = lambda _name, result: result
sample = {'event_id':'recent', 'observed_at':'2026-10-14T07:15:00Z',
          'session_id':'s1', 'window_title':'Medlink contract',
          'app':'Google Docs', 'event_type':'browser_navigation'}
def status_error(status):
    request = httpx.Request('GET', 'http://localhost/v1/workflow-trace')
    response = httpx.Response(status, request=request)
    return httpx.HTTPStatusError('failed', request=request, response=response)
status = 503
calls = []
def get(path, params=None):
    calls.append(params)
    if params.get('query'):
        raise status_error(status)
    return {'rows':[sample], 'has_more':False}
compact.secure_runtime.secure_get = get
result = compact.get_goal_context(goal='Continue Medlink contract')
assert result['examples'][0]['anchor_event_id'] == 'recent'
assert result['coverage']['source_limit_reached'] is True
assert result['coverage']['keyword_windows_unavailable'] == 1
assert result['coverage']['keyword_windows_not_attempted'] > 0
assert result['coverage']['optional_lookup_failure_means_partial_evidence'] is True
assert len(calls) == 2
status = 403
try:
    compact.get_goal_context(goal='Continue Medlink contract')
    raise AssertionError('access denial was hidden')
except httpx.HTTPStatusError as exc:
    assert exc.response.status_code == 403
'''
    result = subprocess.run([sys.executable, '-c', code], cwd=ROOT,
                            capture_output=True, text=True, timeout=35)
    assert result.returncode == 0, result.stderr


def test_local_goal_neighborhood_failure_reports_partial_coverage():
    code = r'''
import httpx
from mcp_server import compact
compact.core._begin = lambda *_: None
compact.core._finish = lambda _name, result: result
anchor = {'event_id':'old', 'observed_at':'2026-10-14T07:15:00Z',
          'session_id':'s1', 'window_title':'Medlink contract',
          'app':'Google Docs', 'event_type':'browser_navigation'}
def get(path, params=None):
    if params.get('query'):
        return {'rows':[anchor], 'has_more':False}
    if params.get('order') == 'oldest':
        request = httpx.Request('GET', 'http://localhost/v1/workflow-trace')
        raise httpx.HTTPStatusError('unavailable', request=request,
                                    response=httpx.Response(504, request=request))
    return {'rows':[], 'has_more':False}
compact.secure_runtime.secure_get = get
result = compact.get_goal_context(goal='Continue Medlink contract')
assert result['examples'][0]['anchor_event_id'] == 'old'
assert result['unfiltered_anchor_windows_fetched'] == 0
assert result['coverage']['unfiltered_anchor_windows_unavailable'] == 1
assert result['coverage']['source_limit_reached'] is True
'''
    result = subprocess.run([sys.executable, '-c', code], cwd=ROOT,
                            capture_output=True, text=True, timeout=35)
    assert result.returncode == 0, result.stderr
