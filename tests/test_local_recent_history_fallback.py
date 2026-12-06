"""Current-work fallback must respect explicit saved-history grants."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SCRIPT = r'''
from mcp_server import compact
calls = []
mode = "off"

def fake_get(path, params=None):
    if path == "/v1/workflow-trace":
        calls.append(params or {})
        if len(calls) >= 3:
            return {"rows": [{
                "event_id": "yesterday", "observed_at": "2026-10-12T12:00:00Z",
                "app": "Google Docs", "event_type": "focus_span",
            }]}
        return {"rows": []}
    if path == "/v1/history/ai-access":
        return {"access": {
            "mode": mode,
            "since": "2026-10-12T00:00:00Z" if mode == "selected_range" else None,
            "until": "2026-10-13T00:00:00Z" if mode == "selected_range" else None,
        }}
    if path == "/v1/context-pulse":
        return {"recent_evidence": []}
    if path == "/v1/tasks":
        return {"tasks": [], "patterns": []}
    if path == "/v1/semantic-activity":
        return {"events": []}
    raise AssertionError((path, params))

compact.secure_runtime.secure_get = fake_get
compact.core._begin = lambda _name: None
compact.core._finish = lambda _name, data: data

for mode in ("off", "selected_range", "all_saved"):
    calls.clear()
    result = compact.get_current_work_context()
    if mode == "off":
        assert len(calls) == 2, calls
        assert result["scope_used"] == "current"
        assert "History" in result["scope_hint"]
        assert not result["trace"]["rows"]
    else:
        assert len(calls) == 3, (mode, calls)
        assert calls[-1]["scope"] == "all"
        if mode == "selected_range":
            assert calls[-1]["since"] == "2026-10-12T00:00:00Z"
        assert result["scope_used"] == "authorized_saved_history"
        assert result["trace"]["rows"], result
        assert result["previous_work_trace"]["included_in_primary_trace"] is True
        assert result["previous_work_trace"]["rows"] == []
'''

def test_current_work_history_fallback_requires_explicit_grant():
    # The compact MCP tool installs runtime wrappers, so exercise it in its
    # own process instead of mutating the singleton app during pytest collection.
    child = subprocess.run(
        [sys.executable, "-c", SCRIPT],
        cwd=ROOT, text=True, capture_output=True, timeout=30,
    )
    assert child.returncode == 0, child.stderr


def test_current_work_continues_fallback_cursor_without_changing_scope():
    script = r'''
from mcp_server import compact
calls = []
def get(path, params=None):
    params = params or {}
    if path == '/v1/workflow-trace':
        calls.append(params)
        if params.get('cursor'):
            assert 'scope' not in params, params
            return {'scope':'all', 'rows':[{'event_id':'older'}], 'returned':1,
                    'has_more':False, 'next_cursor':None}
        if params.get('scope') == 'current':
            return {'scope':'current', 'rows':[]}
        if 'until' not in params:
            return {'scope':'all', 'rows':[]}
        return {'scope':'all', 'rows':[{'event_id':'old'}], 'returned':1,
                'has_more':True, 'next_cursor':'saved-cursor'}
    if path == '/v1/history/ai-access':
        return {'access':{'mode':'all_saved'}}
    if path == '/v1/context-pulse':
        return {'recent_evidence':[]}
    if path == '/v1/tasks':
        return {'tasks':[], 'patterns':[]}
    if path == '/v1/semantic-activity':
        return {'events':[]}
    raise RuntimeError('unavailable optional source')
compact.secure_runtime.secure_get = get
compact.core._begin = lambda *_: None
compact.core._finish = lambda _name, value: value
first = compact.get_current_work_context(limit=1)
assert first['trace']['next_cursor'] == 'saved-cursor'
second = compact.get_current_work_context(limit=1, cursor=first['trace']['next_cursor'])
assert second['trace']['rows'][0]['event_id'] == 'older'
assert second['scope_used'] == 'authorized_saved_history'
assert second['previous_work_access'] == 'unknown'
'''
    child = subprocess.run([sys.executable, "-c", script], cwd=ROOT, text=True,
                           capture_output=True, timeout=30)
    assert child.returncode == 0, child.stderr


def test_unavailable_recording_boundary_still_allows_granted_history():
    script = r'''
import httpx
from mcp_server import compact
calls = []
def error(status, detail):
    request = httpx.Request('GET', 'http://localhost/v1/workflow-trace')
    response = httpx.Response(status, json={'detail':detail}, request=request)
    return httpx.HTTPStatusError('failed', request=request, response=response)
def get(path, params=None):
    params = params or {}
    if path == '/v1/workflow-trace':
        calls.append(params)
        if params.get('scope') == 'current':
            raise error(409, 'Current recording boundary is unavailable; start a recording or request authorized saved history')
        if 'until' not in params:
            return {'scope':'all', 'rows':[]}
        return {'scope':'all', 'rows':[{'event_id':'previous'}], 'returned':1}
    if path == '/v1/history/ai-access':
        return {'access':{'mode':'selected_range', 'since':'2026-10-01T00:00:00Z', 'until':'2026-10-15T00:00:00Z'}}
    if path == '/v1/context-pulse':
        return {'recent_evidence':[]}
    if path == '/v1/tasks':
        return {'tasks':[], 'patterns':[]}
    if path == '/v1/semantic-activity':
        return {'events':[]}
    raise RuntimeError('unavailable optional source')
compact.secure_runtime.secure_get = get
compact.core._begin = lambda *_: None
compact.core._finish = lambda _name, value: value
result = compact.get_current_work_context()
assert result['current_session_source_status'] == 'recording_boundary_unavailable'
assert result['scope_used'] == 'authorized_saved_history'
assert result['trace']['rows'][0]['event_id'] == 'previous'
assert calls[-1]['since'] == '2026-10-01T00:00:00Z'
# Authentication failures and unrelated conflicts must not trigger fallback.
for status, detail in ((403, 'AI access denied'), (409, 'another conflict')):
    def fail(*_args, **_kwargs):
        raise error(status, detail)
    compact.secure_runtime.secure_get = fail
    try:
        compact.get_current_work_context()
        raise AssertionError('unexpected fallback')
    except httpx.HTTPStatusError as exc:
        assert exc.response.status_code == status
'''
    child = subprocess.run([sys.executable, "-c", script], cwd=ROOT, text=True,
                           capture_output=True, timeout=30)
    assert child.returncode == 0, child.stderr


def test_current_work_supplements_nonempty_recent_resources_with_reference_tail():
    script = r'''
from mcp_server import compact
compact.core._begin = lambda *_: None
compact.core._finish = lambda _name, value: value
ref_a = 'owg:r:' + 'a' * 32
ref_b = 'owg:r:' + 'b' * 32
def row(eid, at, ref):
    return {'event_id':eid, 'observed_at':at, 'metadata':{'resource_reference':{
        'resource_ref':ref, 'provider':'github', 'resource_kind':'issue'}}}
recent = row('recent', '2026-10-14T10:00:00Z', ref_a)
older = row('older', '2026-10-13T10:00:00Z', ref_b)
calls = []
def get(path, params=None):
    calls.append((path, params or {}))
    if path == '/v1/workflow-trace':
        return {'rows':[recent], 'scope':'current'}
    if path == '/v1/history/ai-access':
        return {'access':{'mode':'off'}}
    if path == '/v1/context-pulse':
        return {'recent_evidence':[recent]}
    if path == '/v1/continuity-references':
        return {'recent_evidence':[recent, older], 'source_rows_scanned':2,
                'older_references_may_be_omitted':False}
    if path == '/v1/agent-execution-traces':
        return {'executions':[]}
    if path == '/v1/tasks':
        return {'tasks':[], 'patterns':[]}
    if path == '/v1/semantic-activity':
        return {'events':[]}
    if path == '/v1/work-resumption':
        return {'candidates':[]}
    raise AssertionError(path)
compact.secure_runtime.secure_get = get
result = compact.get_current_work_context()
context = result['continuity_context']
assert any(path == '/v1/continuity-references' for path, _params in calls)
agent_params = next(params for path, params in calls if path == '/v1/agent-execution-traces')
assert agent_params['since'] == '2026-10-13T09:50:00+00:00'
assert {r['resource_ref'] for r in context['resources']} == {ref_a, ref_b}
assert context['coverage']['recent_evidence_rows_considered'] == 2
assert context['coverage']['reference_fallback']['source_rows_scanned'] == 2
assert context['coverage']['agent_retrieval']['status'] == 'available'
assert context['coverage']['agent_retrieval']['source_limit_reached'] is None
assert all(r['observation_count'] == 1 for r in context['resources'])
'''
    child = subprocess.run([sys.executable, '-c', script], cwd=ROOT, text=True,
                           capture_output=True, timeout=30)
    assert child.returncode == 0, child.stderr


def test_current_work_does_not_hide_agent_lookup_access_denial():
    script = r'''
import httpx
from mcp_server import compact
compact.core._begin = lambda *_: None
compact.core._finish = lambda _name, value: value
row = {'event_id':'recent', 'observed_at':'2026-10-14T10:00:00Z'}
def get(path, params=None):
    if path == '/v1/workflow-trace': return {'rows':[row]}
    if path == '/v1/history/ai-access': return {'access':{'mode':'off'}}
    if path == '/v1/context-pulse': return {'recent_evidence':[row]}
    if path == '/v1/continuity-references': return {'recent_evidence':[]}
    if path == '/v1/agent-execution-traces':
        request = httpx.Request('GET', 'http://localhost/v1/agent-execution-traces')
        raise httpx.HTTPStatusError('access changed', request=request,
                                    response=httpx.Response(403, request=request))
    raise AssertionError(path)
compact.secure_runtime.secure_get = get
try:
    compact.get_current_work_context()
    raise AssertionError('access denial was hidden')
except httpx.HTTPStatusError as exc:
    assert exc.response.status_code == 403
'''
    child = subprocess.run([sys.executable, '-c', script], cwd=ROOT, text=True,
                           capture_output=True, timeout=30)
    assert child.returncode == 0, child.stderr
