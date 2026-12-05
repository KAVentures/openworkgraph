"""Bounded record and workflow evidence use the same instant precision as traces."""
import json
import sqlite3

from server import db, procedural_memory, record_graph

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
    monkeypatch.setattr(db, "DB_PATH", path)
    since, until = "2026-10-08T10:00:00.000150Z", "2026-10-08T10:00:00.000250Z"
    record = record_graph._record_rows(REF, since=since, until=until, limit=1)
    assert [row["event_id"] for row in record] == ["inside"]
    workflow = procedural_memory.load_recent_evidence(since=since, until=until, limit=1)
    assert [row["event_id"] for row in workflow] == ["inside"]
    newest = procedural_memory.load_recent_evidence(limit=2)
    assert [row["event_id"] for row in newest] == ["inside", "after"]
