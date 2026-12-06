"""Agent trace reads apply history bounds before their evidence limit."""
import sqlite3
from types import SimpleNamespace

from server import agent_execution_trace_routes as routes, ai_access, ai_history_window, db


def test_agent_trace_applies_selected_range_before_source_limit(tmp_path, monkeypatch):
    path = tmp_path / "events.db"
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, event_id TEXT, observed_at TEXT, "
                           "source TEXT, event_type TEXT, metadata_json TEXT)")
        connection.executemany("INSERT INTO events VALUES (?,?,?,?,?,?)", [
            (1, "inside", "2026-10-08T09:30:00Z", "agent", "agent_run_started", "{}"),
            (2, "at-end", "2026-10-08T10:00:00Z", "agent", "agent_run_started", "{}"),
            (3, "newer", "2026-10-08T11:00:00Z", "agent", "agent_run_started", "{}"),
        ])
    monkeypatch.setattr(db, "DB_PATH", path)
    monkeypatch.setattr(routes, "_require_agent_report_read", lambda _request: None)
    monkeypatch.setattr(ai_access, "ai_access_enabled", lambda: True)
    monkeypatch.setattr(ai_history_window, "history_generation", lambda: 1)
    monkeypatch.setattr(ai_history_window, "active_ai_history_access", lambda: {
        "mode": "selected_range", "since": "2026-10-08T09:00:00Z", "until": "2026-10-08T10:00:00Z"})
    captured = []
    monkeypatch.setattr(routes, "agent_execution_traces", lambda rows, **_kw: captured.extend(rows) or {"executions": []})
    monkeypatch.setattr(routes, "enrich_agent_execution_payload", lambda payload, _rows: payload)
    request = SimpleNamespace(headers={"X-OpenWorkGraph-Context": "ai"})
    result = routes.get_agent_execution_traces(request, evidence_limit=1)
    assert [row["event_id"] for row in captured] == ["inside"]
    assert result["evidence_rows_considered"] == 1
    assert result["source_limit_reached"] is True and result["source_event_limit"] == 1
    assert result["until"] == "2026-10-08T10:00:00.000000Z"


def test_browser_agent_runs_recheck_grant_after_read(tmp_path, monkeypatch):
    import json
    import pytest
    from fastapi import HTTPException
    from server import local_browser_ai_runs
    from shared import history_policy

    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    monkeypatch.setenv("WORKFLOW_OBSERVER_RUN_STARTED_AT", "2026-10-08T08:00:00Z")
    (tmp_path / "capture_control.json").write_text(json.dumps({"run_started_at": "2026-10-08T09:00:00Z", "generation": 1}))
    monkeypatch.setattr(db, "connect", lambda: sqlite3.connect(":memory:"))
    monkeypatch.setattr(routes, "_require_agent_report_read", lambda _request: None)
    monkeypatch.setattr(ai_access, "ai_access_enabled", lambda: True)
    monkeypatch.setattr(history_policy, "history_generation", lambda: 1)
    lease = {"mode": "all_saved"}
    monkeypatch.setattr(history_policy, "active_ai_history_access", lambda: dict(lease))
    def revoke(*_args, **_kwargs):
        lease["mode"] = "off"
        return {"executions": ["must-not-return"]}
    monkeypatch.setattr(local_browser_ai_runs, "local_web_ai_runs", revoke)
    request = SimpleNamespace(headers={"X-OpenWorkGraph-Context": "ai"})
    with pytest.raises(HTTPException) as error:
        routes.get_local_browser_ai_runs(request)
    assert error.value.status_code == 403
