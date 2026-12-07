"""Live grant checks around structural agent trace projection."""
from __future__ import annotations

from contextlib import contextmanager
import sqlite3

from fastapi import HTTPException, Request
import pytest


@pytest.mark.parametrize("change", ["none", "revoke", "delete", "restart"])
def test_ai_trace_revalidates_grant_after_projection(monkeypatch, change):
    from server import agent_execution_trace_routes as route, db
    from shared import history_policy

    request = Request({
        "type": "http", "method": "GET", "path": "/v1/agent-execution-traces",
        "headers": [(b"x-openworkgraph-context", b"ai")],
    })
    state = {"grant": {"mode": "all_saved"}, "generation": 1}
    monkeypatch.setattr(history_policy, "active_ai_history_access", lambda: dict(state["grant"]))
    monkeypatch.setattr(history_policy, "history_generation", lambda: state["generation"])
    monkeypatch.setenv("WORKFLOW_OBSERVER_RUN_STARTED_AT", "2026-10-14T09:00:00Z")
    monkeypatch.setattr(route, "_require_agent_report_read", lambda request: None)

    @contextmanager
    def connect():
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.execute("CREATE TABLE events(id INTEGER PRIMARY KEY, event_id TEXT, observed_at TEXT, source TEXT, event_type TEXT)")
        conn.execute("INSERT INTO events VALUES (1, 'event', '2026-10-14T10:00:00Z', 'agent', 'agent_tool_call')")
        try:
            yield conn
        finally:
            conn.close()

    monkeypatch.setattr(db, "connect", connect)
    monkeypatch.setattr(db, "_row_to_event", lambda row: dict(row))
    monkeypatch.setattr(route, "agent_execution_traces", lambda raw, **kwargs: {"executions": [], "seen": len(raw)})
    def enrich(payload, raw):
        if change == "revoke":
            state["grant"] = {"mode": "off"}
        elif change == "delete":
            state["generation"] += 1
        elif change == "restart":
            monkeypatch.setenv("WORKFLOW_OBSERVER_RUN_STARTED_AT", "2026-10-14T11:00:00Z")
        return payload
    monkeypatch.setattr(route, "enrich_agent_execution_payload", enrich)
    if change == "none":
        result = route.get_agent_execution_traces(request)
        assert result["seen"] == 1
        assert result["evidence_rows_considered"] == 1
        assert result["history_access_limited"] is False
        assert result["evidence_scan_truncated"] is False
    else:
        with pytest.raises(HTTPException) as error:
            route.get_agent_execution_traces(request)
        assert error.value.status_code == 403
        assert "History access changed" in error.value.detail


def test_ai_trace_without_grant_or_recording_does_not_read_agent_rows(monkeypatch):
    from server import agent_execution_trace_routes as route, db
    from shared import history_policy

    request = Request({
        "type": "http", "method": "GET", "path": "/v1/agent-execution-traces",
        "headers": [(b"x-openworkgraph-context", b"ai")],
    })
    monkeypatch.setattr(history_policy, "active_ai_history_access", lambda: {"mode": "off"})
    monkeypatch.setattr(history_policy, "history_generation", lambda: 1)
    monkeypatch.delenv("WORKFLOW_OBSERVER_RUN_STARTED_AT", raising=False)
    monkeypatch.setattr(route, "_require_agent_report_read", lambda request: None)

    class NoQuery:
        def execute(self, *args):
            pytest.fail("Unauthorized query was executed")
        def create_function(self, *args, **kwargs):
            pass

    @contextmanager
    def connect():
        yield NoQuery()
    monkeypatch.setattr(db, "connect", connect)
    with pytest.raises(HTTPException) as error:
        route.get_agent_execution_traces(request)
    assert error.value.status_code == 403
