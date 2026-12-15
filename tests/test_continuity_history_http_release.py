"""HTTP contracts for the three continuity evidence release paths."""
from __future__ import annotations

from contextlib import contextmanager
import json
import sqlite3

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

AT = "2026-10-14T10:00:00Z"
REF = "owg:r:" + "a" * 32
AI = {"X-OpenWorkGraph-Context": "ai"}


@pytest.fixture
def service(monkeypatch):
    from server import agent_execution_trace_routes as agent, context_pulse_routes as pulse, db
    from server import continuity_history_response as release
    from shared import history_policy

    state = {"grant": {"mode": "all_saved"}, "generation": 1, "reads": 0}
    monkeypatch.setenv("WORKFLOW_OBSERVER_RUN_STARTED_AT", "2026-10-14T09:00:00Z")

    def snapshot():
        state["reads"] += 1
        return dict(state["grant"]), state["generation"]

    monkeypatch.setattr(history_policy, "ai_history_snapshot", snapshot)
    monkeypatch.setattr(pulse, "ai_history_snapshot", snapshot)
    monkeypatch.setattr(agent, "_require_agent_report_read", lambda request: None)

    @contextmanager
    def connect():
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.execute("CREATE TABLE events(id INTEGER PRIMARY KEY,event_id TEXT,observed_at TEXT,source TEXT,session_id TEXT,event_type TEXT,metadata_json TEXT)")
        conn.executemany("INSERT INTO events(event_id,observed_at,source,session_id,event_type,metadata_json) VALUES(?,?,?,?,?,?)", [
            ("reference", AT, "browser_extension", "s", "focus_span",
             json.dumps({"resource_reference": {"resource_ref": REF}})),
            ("native", AT, "agent", "s", "agent_tool_call", "{}"),
            ("browser", AT, "browser_extension", "s", "browser_agent_run_started",
             json.dumps({"agent_provider": "chatgpt", "agent_run_id": "web-abcdef1234567890"})),
        ])
        try:
            yield conn
        finally:
            conn.close()

    monkeypatch.setattr(db, "connect", connect)
    monkeypatch.setattr(db, "_row_to_event", lambda row: dict(row))
    monkeypatch.setattr(agent, "agent_execution_traces",
                        lambda raw, **kw: {"executions": [{"execution_id": "execution:0123456789abcdef"}] if raw else []})
    monkeypatch.setattr(agent, "enrich_agent_execution_payload", lambda payload, raw: payload)
    monkeypatch.setattr(agent, "load_recent_evidence", lambda **kw: [{"event_id": "dashboard"}])
    app = FastAPI()
    app.include_router(agent.router)
    app.add_api_route("/v1/continuity-references", pulse.get_continuity_references,
                      methods=["GET"], response_model=dict)
    with TestClient(app) as client:
        yield client, state, release


@pytest.mark.parametrize("endpoint", ["/v1/continuity-references", "/v1/agent-execution-traces", "/v1/browser-ai-runs"])
@pytest.mark.parametrize("change", ["none", "revoke", "delete", "restart"])
def test_http_release_rechecks_atomic_policy_after_render(service, monkeypatch, endpoint, change):
    client, state, release = service
    original = release.JSONResponse

    class DuringRender(original):
        def render(self, payload):
            content = super().render(payload)
            if change == "revoke":
                state["grant"] = {"mode": "off"}
            elif change == "delete":
                state["generation"] += 1
            elif change == "restart":
                monkeypatch.setenv("WORKFLOW_OBSERVER_RUN_STARTED_AT", "2026-10-14T11:00:00Z")
            return content

    monkeypatch.setattr(release, "JSONResponse", DuringRender)
    result = client.get(endpoint, headers=AI)
    assert state["reads"] == 2
    if change == "none":
        assert result.status_code == 200
        assert result.headers["Cache-Control"] == "no-store"
        if endpoint == "/v1/continuity-references":
            assert result.json()["recent_evidence"][0]["event_id"] == "reference"
        else:
            assert len(result.json()["executions"]) == 1
    else:
        assert result.status_code == 403
        assert result.json()["detail"].startswith("History access changed")
        assert REF not in result.text
        assert "execution:" not in result.text


def test_dashboard_native_trace_contract_is_unchanged(service):
    client, state, _ = service
    response = client.get("/v1/agent-execution-traces")
    assert response.status_code == 200
    assert response.json()["evidence_rows_considered"] == 1
    assert state["reads"] == 0


@pytest.mark.parametrize("endpoint", ["/v1/continuity-references", "/v1/browser-ai-runs"])
def test_reference_and_browser_routes_still_require_ai_context(service, endpoint):
    client, state, _ = service
    response = client.get(endpoint)
    assert response.status_code == 403
    assert state["reads"] == 0
