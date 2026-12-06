"""A Web run mirrored into agent evidence must appear only once."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_browser_projection_dedup_preserves_native_codex_and_other_tabs():
    script = r'''
from mcp_server import compact
compact.core._begin = lambda *_: None
compact.core._finish = lambda _name, result: result
def native(eid, framework, time):
    return {"execution_id":eid, "started_at":time,
            "agent":{"framework":framework,"name":"test"},
            **({'local_browser_run_ref':'browser-run:'+'a'*32} if eid=='execution:legacy-web' else {}),
            "operation_counts":{"error":1} if eid=='execution:legacy-web' else {},
            "outcome_status":"unknown", "events":[]}
native_payload = {
    "executions": [
      native("execution:legacy-web", "chatgpt_web","2026-10-14T09:00:00Z"),
      native("execution:native-codex","codex","2026-10-14T09:01:00Z"),
      native("execution:other-web","chatgpt_web","2026-10-14T09:02:00Z"),
    ],
}
web_payload = {"executions":[
  {"execution_id":"execution:richer-web", "started_at":"2026-10-14T09:00:00+00:00",
   "source":"browser_ai_lifecycle", "provider":"chatgpt",
   "local_browser_run_ref":"browser-run:"+"a"*32,
   "outcome_status":"unknown","resource_refs":["owg:r:"+"a"*32]},
]}
def get(path, params=None):
    if path == "/v1/agent-execution-traces":
        return native_payload
    if path == "/v1/browser-ai-runs":
        return web_payload
    raise AssertionError(path)
compact.secure_runtime.secure_get = get
result = compact.get_agent_runs()
ids = [row["execution_id"] for row in result["executions"]]
assert "execution:legacy-web" not in ids
assert ids == ["execution:other-web","execution:native-codex","execution:richer-web"], ids
assert result["duplicate_native_web_projections_suppressed"] == 1
assert result["executions"][-1]["resource_refs"]
assert result["executions"][-1]["mirrored_native_projection"]["execution_id"] == "execution:legacy-web"
assert result["executions"][-1]["mirrored_native_projection"]["operation_counts"] == {"error":1}
web_payload["executions"] = []
legacy = compact.get_agent_runs()
assert any(row["execution_id"] == "execution:legacy-web" for row in legacy["executions"])
assert legacy["duplicate_native_web_projections_suppressed"] == 0
assert not compact._same_web_lifecycle_as_native(
  native("execution:z", "claude_code", "2026-10-14T09:00:00Z"),
  {"provider":"chatgpt","source":"browser_ai_lifecycle",
   "started_at":"2026-10-14T09:00:00Z"})
'''
    p = subprocess.run([sys.executable, "-c", script],
                       cwd=ROOT, capture_output=True, text=True, timeout=35)
    assert p.returncode == 0, p.stderr


def test_agent_run_list_orders_instants_and_reports_source_limits(monkeypatch):
    from mcp_server import compact

    monkeypatch.setattr(compact.core, "_begin", lambda _name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda _name, value: value)
    def get(path, _params=None):
        if path == "/v1/agent-execution-traces":
            return {"executions": [{"execution_id": "execution:native", "started_at": "2026-10-08T10:30:00Z",
                                     "agent": {"framework": "codex"}}], "source_limit_reached": True}
        return {"executions": [{"execution_id": "execution:web", "started_at": "2026-10-08T12:00:00+02:00",
                                 "source": "browser_ai_lifecycle", "provider": "chatgpt"}],
                "evidence_limit_reached": True}
    monkeypatch.setattr(compact.secure_runtime, "secure_get", get)
    result = compact.get_agent_runs(limit=1)
    assert [item["execution_id"] for item in result["executions"]] == ["execution:native"]
    assert result["source_limit_reached"] is True
    assert result["web_ai_lifecycle_source_limit_reached"] is True
    assert result["combined_merge_limit_applied"] is True


def test_simultaneous_or_ambiguous_browser_runs_are_never_suppressed(monkeypatch):
    from mcp_server import compact

    monkeypatch.setattr(compact.core, "_begin", lambda _name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda _name, value: value)
    ref = "browser-run:" + "a" * 32
    native = [{"execution_id": f"execution:n{i}", "started_at": "2026-10-08T10:00:00Z",
               "local_browser_run_ref": ref, "agent": {"framework": "chatgpt_web"}} for i in range(2)]
    web = [{"execution_id": "execution:web", "started_at": "2026-10-08T10:00:00Z",
            "local_browser_run_ref": ref, "source": "browser_ai_lifecycle", "provider": "chatgpt"}]
    def get(path, _params):
        return {"executions": native if path == "/v1/agent-execution-traces" else web}
    monkeypatch.setattr(compact.secure_runtime, "secure_get", get)
    result = compact.get_agent_runs()
    assert {item["execution_id"] for item in result["executions"]} == {"execution:n0", "execution:n1", "execution:web"}
    assert result["duplicate_native_web_projections_suppressed"] == 0
    del native[0]["local_browser_run_ref"]
    del native[1]["local_browser_run_ref"]
    result = compact.get_agent_runs()
    assert len(result["executions"]) == 3


def test_real_browser_and_native_projections_share_only_an_opaque_run_reference():
    from gateway.browser_ai_run_recall import browser_ai_agent_runs
    from server.agent_execution_traces import agent_execution_traces
    from server.browser_agent_projection import _agent_payload
    from server.main import BrowserEvent
    from shared.agent_evidence import agent_event_to_evidence

    run = "web-abcdef1234567890"
    at = "2026-10-08T10:00:00Z"
    payload = _agent_payload(BrowserEvent(observed_at=at, action="agent_run_started",
                             metadata={"agent_provider": "chatgpt", "agent_run_id": run}))
    native = agent_execution_traces([agent_event_to_evidence(payload)])["executions"][0]
    event = {"event_id": "browser-start", "observed_at": at, "session_id": "work-session",
             "source": "browser_extension", "event_type": "browser_agent_run_started",
             "metadata": {"agent_provider": "chatgpt", "agent_run_id": run}}
    local = browser_ai_agent_runs([event], include_local_correlation=True)[0]
    hosted = browser_ai_agent_runs([event])[0]
    assert native["local_browser_run_ref"] == local["local_browser_run_ref"]
    assert "local_browser_run_ref" not in hosted
    assert run not in str(native) and run not in str(local)


def test_agent_run_end_date_is_sent_to_both_sources(monkeypatch):
    from mcp_server import compact

    monkeypatch.setattr(compact.core, "_begin", lambda _name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda _name, value: value)
    calls = []
    monkeypatch.setattr(compact.secure_runtime, "secure_get",
                        lambda path, params: calls.append((path, params)) or {"executions": []})
    compact.get_agent_runs(since="2026-10-08T09:00:00Z", until="2026-10-08T10:00:00Z")
    assert {path for path, _ in calls} == {"/v1/agent-execution-traces", "/v1/browser-ai-runs"}
    assert all(params["since"] == "2026-10-08T09:00:00Z" and params["until"] == "2026-10-08T10:00:00Z"
               for _, params in calls)


def test_missing_agent_run_reports_browser_lookup_uncertainty(monkeypatch):
    from mcp_server import compact

    monkeypatch.setattr(compact.core, "_begin", lambda _name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda _name, value: value)
    calls = []
    def get(path, params):
        calls.append((path, params))
        if path == "/v1/agent-execution-traces":
            return {"executions": [], "source_limit_reached": True}
        raise RuntimeError("sensitive implementation detail")
    monkeypatch.setattr(compact.secure_runtime, "secure_get", get)
    result = compact.get_agent_runs(execution_id="execution:abcdef", evidence_limit=123)
    assert result["lookup_coverage"] == {
        "native_source_limit_reached": True, "browser_source_status": "unavailable",
        "browser_source_limit_reached": None, "missing_run_proves_absence": False,
    }
    assert calls[1][1]["evidence_limit"] == 123
    assert "sensitive implementation detail" not in str(result)


def test_browser_run_lookup_reports_native_and_browser_source_limits(monkeypatch):
    from mcp_server import compact

    monkeypatch.setattr(compact.core, "_begin", lambda _name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda _name, value: value)
    def get(path, _params):
        if path == "/v1/agent-execution-traces":
            return {"executions": [], "source_limit_reached": False}
        return {"executions": [{"execution_id": "execution:abcdef"}], "evidence_limit_reached": True}
    monkeypatch.setattr(compact.secure_runtime, "secure_get", get)
    result = compact.get_agent_runs(execution_id="execution:abcdef")
    assert result["lookup_coverage"] == {
        "native_source_limit_reached": False, "browser_source_status": "available",
        "browser_source_limit_reached": True, "missing_run_proves_absence": False,
    }


def test_older_browser_endpoint_cannot_silently_ignore_requested_end(monkeypatch):
    from mcp_server import compact

    monkeypatch.setattr(compact.core, "_begin", lambda _name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda _name, value: value)
    def get(path, _params):
        if path == "/v1/agent-execution-traces":
            return {"executions": [], "source_limit_reached": False}
        # Legacy servers ignored the unknown until parameter and did not
        # report the applied time window.
        return {"executions": [{"execution_id": "execution:old-server-result"}],
                "evidence_limit_reached": False}
    monkeypatch.setattr(compact.secure_runtime, "secure_get", get)
    until = "2026-10-08T10:00:00Z"
    listed = compact.get_agent_runs(until=until)
    assert listed["executions"] == [] and listed["web_ai_lifecycle_retrieval_available"] is False
    assert listed["web_ai_lifecycle_retrieval_status"] == "unsupported_time_bound"
    detail = compact.get_agent_runs(execution_id="execution:old-server-result", until=until)
    assert detail["executions"] == []
    assert detail["lookup_coverage"]["browser_source_status"] == "unsupported_time_bound"


def test_browser_end_confirmation_accepts_equivalent_offset(monkeypatch):
    from mcp_server import compact

    monkeypatch.setattr(compact.core, "_begin", lambda _name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda _name, value: value)
    def get(path, _params):
        if path == "/v1/agent-execution-traces":
            return {"executions": []}
        return {"executions": [{"execution_id": "execution:web", "started_at": "2026-10-08T09:00:00Z"}],
                "until": "2026-10-08T12:00:00+02:00", "time_bounds": "start_inclusive_end_exclusive"}
    monkeypatch.setattr(compact.secure_runtime, "secure_get", get)
    result = compact.get_agent_runs(until="2026-10-08T10:00:00Z")
    assert result["web_ai_lifecycle_retrieval_available"] is True
    assert [item["execution_id"] for item in result["executions"]] == ["execution:web"]


def test_older_browser_endpoint_cannot_silently_ignore_requested_start(monkeypatch):
    from mcp_server import compact
    monkeypatch.setattr(compact.core, '_begin', lambda *_: None)
    monkeypatch.setattr(compact.core, '_finish', lambda _name, value: value)
    def get(path, _params):
        if path == '/v1/agent-execution-traces':
            return {'executions': []}
        return {'executions': [{'execution_id':'execution:old-web'}]}
    monkeypatch.setattr(compact.secure_runtime, 'secure_get', get)
    listed = compact.get_agent_runs(since='2026-10-08T10:00:00Z')
    assert listed['executions'] == []
    assert listed['web_ai_lifecycle_retrieval_status'] == 'unsupported_time_bound'
    detail = compact.get_agent_runs(execution_id='execution:old-web', since='2026-10-08T10:00:00Z')
    assert detail['executions'] == []
    assert detail['lookup_coverage']['browser_source_status'] == 'unsupported_time_bound'


def test_browser_bounds_accept_narrower_window_but_reject_wider(monkeypatch):
    from mcp_server import compact
    monkeypatch.setattr(compact.core, '_begin', lambda *_: None)
    monkeypatch.setattr(compact.core, '_finish', lambda _name, value: value)
    payload = {'executions':[{'execution_id':'execution:web'}],
               'since':'2026-10-08T09:30:00Z', 'until':'2026-10-08T10:30:00Z',
               'time_bounds':'start_inclusive_end_exclusive'}
    monkeypatch.setattr(compact.secure_runtime, 'secure_get',
                        lambda path, _params: {'executions':[]} if path == '/v1/agent-execution-traces' else payload)
    def query():
        return compact.get_agent_runs(since='2026-10-08T09:00:00Z', until='2026-10-08T11:00:00Z')
    assert query()['web_ai_lifecycle_retrieval_available'] is True
    payload['since'] = '2026-10-08T08:59:59Z'
    assert query()['web_ai_lifecycle_retrieval_status'] == 'unsupported_time_bound'
    payload['since'] = '2026-10-08T09:30:00Z'
    payload['until'] = '2026-10-08T11:00:01Z'
    assert query()['web_ai_lifecycle_retrieval_status'] == 'unsupported_time_bound'


def test_browser_access_denial_does_not_return_stale_native_results(monkeypatch):
    import httpx
    import pytest
    from mcp_server import compact
    monkeypatch.setattr(compact.core, '_begin', lambda *_: None)
    monkeypatch.setattr(compact.core, '_finish', lambda _name, value: value)
    def get(path, _params):
        if path == '/v1/agent-execution-traces':
            return {'executions': [{'execution_id':'execution:native'}]}
        request = httpx.Request('GET', 'http://localhost/v1/browser-ai-runs')
        raise httpx.HTTPStatusError('access changed', request=request,
                                    response=httpx.Response(403, request=request))
    monkeypatch.setattr(compact.secure_runtime, 'secure_get', get)
    with pytest.raises(httpx.HTTPStatusError) as error:
        compact.get_agent_runs()
    assert error.value.response.status_code == 403
    native_empty = lambda path, params: {'executions': []} if path == '/v1/agent-execution-traces' else get(path, params)
    monkeypatch.setattr(compact.secure_runtime, 'secure_get', native_empty)
    with pytest.raises(httpx.HTTPStatusError) as error:
        compact.get_agent_runs(execution_id='execution:missing')
    assert error.value.response.status_code == 403


def test_merged_run_list_reports_each_source_result_limit_and_unknowns(monkeypatch):
    from mcp_server import compact
    monkeypatch.setattr(compact.core, '_begin', lambda *_: None)
    monkeypatch.setattr(compact.core, '_finish', lambda _name, value: value)
    native = {'executions':[{'execution_id':'execution:native'}],
              'agent_execution_count_considered':2, 'source_limit_reached':False}
    browser = {'executions':[{'execution_id':'execution:web'}], 'evidence_limit_reached':False,
               'browser_execution_count_considered':2, 'result_limit_reached':True}
    monkeypatch.setattr(compact.secure_runtime, 'secure_get',
                        lambda path, _params: native if path == '/v1/agent-execution-traces' else browser)
    result = compact.get_agent_runs(limit=2)
    assert result['combined_merge_limit_applied'] is False
    assert result['native_result_limit_reached'] is True
    assert result['web_ai_lifecycle_result_limit_reached'] is True
    assert result['run_list_limit_or_source_incomplete'] is True
    native['agent_execution_count_considered'] = 1
    browser.update(browser_execution_count_considered=1, result_limit_reached=False)
    assert compact.get_agent_runs(limit=2)['run_list_limit_or_source_incomplete'] is False
    del browser['result_limit_reached']
    result = compact.get_agent_runs(limit=2)
    assert result['web_ai_lifecycle_result_limit_reached'] is None
    assert result['run_list_limit_or_source_incomplete'] is True
