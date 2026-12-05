"""Bounded record and workflow evidence use the same instant precision as traces."""
import json
import sqlite3

from server import analytics, db, procedural_memory, record_graph

REF = "owg:r:" + "a" * 32


def test_record_and_workflow_evidence_filter_before_limit_at_microsecond_precision(tmp_path, monkeypatch):
    path = tmp_path / "events.db"
    with sqlite3.connect(path) as con:
        con.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, event_id TEXT, observed_at TEXT, "
                    "session_id TEXT, actor_id TEXT, event_type TEXT, source TEXT, metadata_json TEXT)")
        metadata = json.dumps({"resource_reference": {"resource_ref": REF, "provider": "github", "resource_kind": "pull_request", "host": "github.com"}})
        con.executemany("INSERT INTO events VALUES (?,?,?,?,?,?,?,?)", [
            (1, "before", "2026-10-08T10:00:00.000100Z", "s", "a", "focus_span", "desktop", metadata),
            (2, "inside", "2026-10-08T12:00:00.000200+02:00", "s", "a", "focus_span", "desktop", metadata),
            (3, "after", "2026-10-08T10:00:00.000300Z", "s", "a", "focus_span", "desktop", metadata),
        ])
        con.execute("CREATE TABLE normalized_events AS SELECT * FROM events")
    monkeypatch.setattr(db, "DB_PATH", path)
    since, until = "2026-10-08T10:00:00.000150Z", "2026-10-08T10:00:00.000250Z"
    record = record_graph._record_rows(REF, since=since, until=until, limit=1)
    assert [row["event_id"] for row in record] == ["inside"]
    workflow = procedural_memory.load_recent_evidence(since=since, until=until, limit=1)
    assert [row["event_id"] for row in workflow] == ["inside"]
    newest = procedural_memory.load_recent_evidence(limit=2)
    assert [row["event_id"] for row in newest] == ["inside", "after"]
    assert [row["event_id"] for row in analytics._event_rows(since=since)] == ["inside", "after"]
    assert [row["event_id"] for row in analytics._operational_event_rows(since=since)] == ["inside", "after"]


def test_current_export_window_uses_durable_boundary_and_fails_closed(tmp_path, monkeypatch):
    import pytest
    from server.export_window import selection

    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    monkeypatch.setenv("WORKFLOW_OBSERVER_RUN_STARTED_AT", "2026-10-08T08:00:00Z")
    state = tmp_path / "capture_control.json"
    state.write_text(json.dumps({"run_started_at": "2026-10-08T09:00:00Z", "generation": 2}))
    assert selection("current")["since"] == "2026-10-08T09:00:00Z"
    state.write_text("invalid")
    with pytest.raises(ValueError, match="boundary is unavailable"):
        selection("current")
    assert selection("all")["since"] is None


def test_export_analysis_clips_spans_at_microsecond_precision():
    from server.export_window import analysis_rows

    events = [{"observed_at": "2026-10-08T10:00:00.000100Z", "duration_seconds": 0.001}]
    clipped = analysis_rows(events, "2026-10-08T10:00:00.000250Z")
    assert clipped[0]["duration_seconds"] == 0.00015
    assert events[0]["duration_seconds"] == 0.001
