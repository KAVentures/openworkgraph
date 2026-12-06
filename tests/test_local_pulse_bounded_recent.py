"""Agent Pulse is bounded and never returns the oldest slice as recent work."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import sqlite3
import subprocess
import sys
from pathlib import Path

from server import context_pulse


def test_source_events_use_newest_window_in_chronological_order(tmp_path, monkeypatch):
    filename = tmp_path / "events.db"
    con = sqlite3.connect(filename)
    con.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, event_id TEXT, observed_at TEXT, metadata_json TEXT)")
    base = datetime(2026, 10, 10, tzinfo=timezone.utc)
    con.executemany(
        "INSERT INTO events VALUES (?,?,?,?)",
        [(i+1, f"event-{i:04d}", (base+timedelta(seconds=i)).isoformat(), "{}")
         for i in range(1_000)]
    )
    con.commit()
    con.close()
    def connect():
        c=sqlite3.connect(filename)
        c.row_factory=sqlite3.Row
        return c
    monkeypatch.setattr(context_pulse,"connect",connect)
    rows, truncated=context_pulse._source_rows(
        snapshot_max_id=1000,
        snapshot_at=(base+timedelta(days=1)).isoformat(),
        lookback_days=7,
        source_event_budget=80,
    )
    assert truncated
    assert [r["event_id"] for r in rows] == [
        f"event-{i:04d}" for i in range(920, 1000)
    ]


def test_local_mcp_pulse_requests_8000_by_default_and_retains_full_optin():
    script=r'''
from mcp_server import compact
from mcp_server.compact_hardening import apply_compact_hardening
apply_compact_hardening(compact)
calls=[]
compact.core._begin=lambda *_:None
compact.core._finish=lambda name,x:x
def secure_get(path, params):
    assert path == "/v1/context-pulse"
    calls.append(params)
    return {"findings_source_truncated":True,
            "findings_source_event_budget":params["source_event_budget"]}
compact.secure_runtime.secure_get=secure_get
bounded=compact.get_context_pulse()
assert bounded["findings_source_event_budget"]==8000
assert bounded["findings_source_truncated"] is True
complete=compact.get_context_pulse(full_findings=True)
assert complete["findings_source_event_budget"]==100000
assert len(calls)==2
'''
    run=subprocess.run([sys.executable,"-c",script],
                       cwd=Path(__file__).resolve().parents[1],
                       capture_output=True,text=True,timeout=30)
    assert run.returncode==0,run.stderr


def test_finding_sources_use_instant_order_and_exclude_future_rows(tmp_path, monkeypatch):
    from server import context_pulse_findings
    filename = tmp_path / "mixed.db"
    con = sqlite3.connect(filename)
    con.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, event_id TEXT, observed_at TEXT, metadata_json TEXT)")
    con.execute("CREATE TABLE context_events (id INTEGER PRIMARY KEY, event_id TEXT, observed_at TEXT, session_id TEXT, source TEXT, surface TEXT, action TEXT, resource_title TEXT, resource_locator TEXT, target_label TEXT, metadata_json TEXT)")
    timestamps = ["2026-10-10T09:00:00Z", "2026-10-10T11:30:00+02:00",
                  "2026-10-10T10:00:00.000001Z", "2026-10-11T00:00:00Z"]
    con.executemany("INSERT INTO events VALUES (?,?,?,?)",
                    [(i, f"e{i}", at, "{}") for i, at in enumerate(timestamps, 1)])
    con.executemany("INSERT INTO context_events VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    [(i, f"c{i}", at, "s", "desktop", "Editor", "click", "", "", "", "{}")
                     for i, at in enumerate(timestamps, 1)])
    con.commit()
    con.close()

    def connect():
        c = sqlite3.connect(filename)
        c.row_factory = sqlite3.Row
        return c

    monkeypatch.setattr(context_pulse, "connect", connect)
    monkeypatch.setattr(context_pulse_findings, "connect", connect)
    rows, truncated = context_pulse._source_rows(snapshot_max_id=4,
        snapshot_at="2026-10-10T10:00:00Z", lookback_days=7, source_event_budget=1)
    assert truncated and [row["event_id"] for row in rows] == ["e2"]
    coverage = {}
    rows = context_pulse_findings._frozen_context_rows(snapshot_context_max_id=4,
        snapshot_at="2026-10-10T10:00:00Z", lookback_days=7,
        source_event_budget=1, coverage=coverage)
    assert [row["event_id"] for row in rows] == ["c2"]
    assert coverage == {"context_rows_truncated": True, "context_rows_unavailable": False}


def test_transfer_failure_marks_source_coverage_unavailable(monkeypatch):
    from server import context_pulse_findings, work_profile
    monkeypatch.setattr(context_pulse_findings, "_frozen_context_rows", lambda **kw: [])
    def fail(_rows):
        raise RuntimeError("source unavailable")
    monkeypatch.setattr(work_profile, "_transfer_patterns", fail)
    coverage = {}
    result = context_pulse_findings.manual_transfer_findings(
        snapshot_context_max_id=0, snapshot_at="2026-10-10T10:00:00Z",
        lookback_days=7, coverage=coverage)
    assert result == []
    assert coverage["context_rows_unavailable"] is True


def test_source_scan_uses_time_index_and_keeps_non_sqlite_iso_encodings(tmp_path, monkeypatch):
    from shared.time_utils import trace_instant_microseconds
    filename = tmp_path / 'indexed.db'
    db = sqlite3.connect(filename)
    db.execute('CREATE TABLE events (id INTEGER PRIMARY KEY, event_id TEXT, observed_at TEXT, metadata_json TEXT)')
    db.execute('CREATE INDEX idx_events_instant ON events(julianday(observed_at), event_id)')
    db.executemany('INSERT INTO events VALUES (?,?,?,?)', [
        (1, 'older', '2026-10-10T09:00:00Z', '{}'),
        (2, 'comma', '2026-10-10T09:30:00,123Z', '{}'),
        (3, 'newer', '2026-10-10T10:00:00Z', '{}'),
    ])
    db.commit()
    db.close()
    statements = []
    def connect():
        conn = sqlite3.connect(filename)
        conn.row_factory = sqlite3.Row
        conn.set_trace_callback(statements.append)
        return conn
    monkeypatch.setattr(context_pulse, 'connect', connect)
    rows, truncated = context_pulse._source_rows(snapshot_max_id=3,
        snapshot_at='2026-10-10T11:00:00Z', lookback_days=7, source_event_budget=2)
    assert truncated and [row['event_id'] for row in rows] == ['comma', 'newer']
    indexed_query = next(sql for sql in statements if 'julianday(observed_at) >=' in sql)
    with sqlite3.connect(filename) as conn:
        conn.create_function('owg_trace_instant', 1, trace_instant_microseconds, deterministic=True)
        plan = conn.execute('EXPLAIN QUERY PLAN ' + indexed_query).fetchall()
    assert any('idx_events_instant' in str(row) for row in plan)
