"""Continuity views respect the durable recording boundary on every read."""
import json
import sqlite3
from types import SimpleNamespace

from server import agent_execution_trace_routes, context_pulse_routes


def _request():
    return SimpleNamespace(headers={"X-OpenWorkGraph-Context": "ai"})


def test_pulse_uses_durable_boundary_and_normalizes_timestamp_encodings(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    monkeypatch.setenv("WORKFLOW_OBSERVER_RUN_STARTED_AT", "2026-10-08T08:00:00Z")
    state = tmp_path / "capture_control.json"
    state.write_text(json.dumps({"run_started_at": "2026-10-08T10:00:00+02:00", "generation": 1}))
    monkeypatch.setattr(context_pulse_routes, "active_ai_history_access", lambda: {"mode": "off"})
    result = {"recent_evidence": [{"event_id": "old", "observed_at": "2026-10-08T07:59:59Z"},
                                  {"event_id": "current", "observed_at": "2026-10-08T08:01:00"}],
              "findings": [{"id": "aggregate"}]}
    context_pulse_routes._ai_history_filter(result, _request())
    assert [row["event_id"] for row in result["recent_evidence"]] == ["current"]
    assert result["findings"] == []
    state.write_text(json.dumps({"run_started_at": "2026-10-08T09:00:00Z", "generation": 2}))
    result = {"recent_evidence": [{"event_id": "previous", "observed_at": "2026-10-08T08:30:00Z"}],
              "findings": []}
    context_pulse_routes._ai_history_filter(result, _request())
    assert result["recent_evidence"] == []
    state.write_text("invalid")
    result = {"recent_evidence": [{"event_id": "unknown", "observed_at": "2026-10-08T10:00:00Z"}]}
    context_pulse_routes._ai_history_filter(result, _request())
    assert result["recent_evidence"] == []


def test_continuity_and_browser_routes_use_validated_current_start(tmp_path, monkeypatch):
    from server import db, local_browser_ai_runs, recent_resource_references, work_resumption

    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    monkeypatch.setenv("WORKFLOW_OBSERVER_RUN_STARTED_AT", "2026-10-08T08:00:00Z")
    state = tmp_path / "capture_control.json"
    state.write_text(json.dumps({"run_started_at": "2026-10-08T09:00:00Z", "generation": 2}))
    monkeypatch.setattr(db, "connect", lambda: sqlite3.connect(":memory:"))
    monkeypatch.setattr(context_pulse_routes, "active_ai_history_access", lambda: {"mode": "off"})
    monkeypatch.setattr(agent_execution_trace_routes, "_require_agent_report_read", lambda _request: None)
    monkeypatch.setattr(recent_resource_references, "reference_tail", lambda _conn, **kw: kw)
    monkeypatch.setattr(work_resumption, "resumption_candidates", lambda _conn, **kw: kw)
    monkeypatch.setattr(local_browser_ai_runs, "local_web_ai_runs", lambda _conn, **kw: kw)
    from shared import history_policy
    monkeypatch.setattr(history_policy, "active_ai_history_access", lambda: {"mode": "off"})
    for read in (context_pulse_routes.get_continuity_references,
                 context_pulse_routes.get_work_resumption,
                 agent_execution_trace_routes.get_local_browser_ai_runs):
        assert read(_request())["run_started_at"] == "2026-10-08T09:00:00Z"
        state.write_text("invalid")
        assert read(_request())["run_started_at"] is None
        state.write_text(json.dumps({"run_started_at": "2026-10-08T09:00:00Z", "generation": 2}))
