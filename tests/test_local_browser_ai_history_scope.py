"""Exact local browser-AI history fences and coverage, including live authorization."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
from random import Random
import sqlite3

import pytest

from server import local_browser_ai_runs as module

BASE = datetime(2026, 10, 14, 10, tzinfo=timezone.utc)
ALL = {"mode": "all_saved"}
OFF = {"mode": "off"}
REF = "owg:r:" + "a" * 32
META = {"agent_provider": "chatgpt", "agent_run_id": "web-abcdef1234567890"}


def stamp(us, offset=0):
    return (BASE + timedelta(microseconds=us)).astimezone(timezone(timedelta(minutes=offset))).isoformat()


def row(label, us, *, offset=0, action="run_started", source="browser_extension", metadata=None):
    return label, stamp(us, offset), source, "session", "browser_agent_" + action, json.dumps(META if metadata is None else metadata)


def database(rows):
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE events(id INTEGER PRIMARY KEY,event_id TEXT,observed_at TEXT,source TEXT,session_id TEXT,event_type TEXT,metadata_json TEXT)")
    db.executemany("INSERT INTO events(event_id,observed_at,source,session_id,event_type,metadata_json) VALUES(?,?,?,?,?,?)", rows)
    return db


def read(db, lease=ALL, **kwargs):
    return module.local_web_ai_runs(db, lease=lease, run_started_at=kwargs.pop("run_started_at", None), **kwargs)


def test_current_run_start_is_exact_and_excludes_pregrant_start():
    with database([row("outside", -1, offset=60), row("finish", 1, action="run_finished")]) as db:
        result = read(db, OFF, run_started_at=stamp(0))
    assert result["executions"] == []
    assert result["evidence_rows_considered"] == 1
    assert result["history_access_limited"] is True


def test_selected_range_upper_bound_is_exclusive_before_scan_budget():
    with database([row("start", 0), row("finish", 99, offset=-300, action="run_finished"),
                   row("excluded", 100, action="run_cancelled"), row("later", 200, action="error")]) as db:
        result = read(db, {"mode": "selected_range", "since": stamp(0), "until": stamp(100)}, evidence_limit=2)
    run, = result["executions"]
    assert run["steps"] == ["run_started", "run_finished"]
    assert run["outcome_status"] == "unknown"
    assert result["evidence_rows_considered"] == 2
    assert result["evidence_scan_truncated"] is False
    assert result["evidence_limit_reached"] is True


def test_requested_since_never_expands_selected_or_current_grant(monkeypatch):
    captured = []
    monkeypatch.setattr(module, "browser_ai_agent_runs", lambda rows: captured.extend(rows) or [])
    with database([row("earlier", -1), row("selected", 50), row("gap", 150),
                   row("current", 200), row("foreign", 250, source="agent")]) as db:
        result = read(db, {"mode": "selected_range", "since": stamp(0), "until": stamp(100)},
                      run_started_at=stamp(200), since=stamp(25))
    assert [r["event_id"] for r in captured] == ["selected", "current"]
    assert result["evidence_rows_considered"] == 2


@pytest.mark.parametrize("lease", [OFF, {"mode": "unknown"}, {"mode": "selected_range", "since": "invalid", "until": stamp(1)}])
def test_no_grant_and_no_current_run_do_not_query(lease):
    class NoQuery:
        def execute(self, *args):
            pytest.fail("unauthorized SQL")
        def create_function(self, *args, **kwargs):
            pass
    assert read(NoQuery(), lease)["executions"] == []


@pytest.mark.parametrize("since", ["", "invalid", "2026-10-14T10:00:00"])
def test_invalid_requested_since_is_not_silently_removed(since):
    with database([row("start", 0)]) as db:
        with pytest.raises(ValueError, match="timezone-aware"):
            read(db, since=since)


def test_exact_order_uses_microseconds_before_rowid_and_reports_scan_truncation(monkeypatch):
    captured = []
    monkeypatch.setattr(module, "browser_ai_agent_runs", lambda rows: captured.extend(rows) or [])
    with database([row("latest", 2), row("old", 0), row("middle", 1)]) as db:
        result = read(db, evidence_limit=2)
    assert [r["event_id"] for r in captured] == ["middle", "latest"]
    assert result["evidence_scan_truncated"] is True
    assert result["evidence_is_complete_history"] is False


def test_malformed_metadata_does_not_create_run_or_abort_projection():
    invalid = [
        ("duplicate", stamp(0), "browser_extension", "session", "browser_agent_run_started",
         '{"agent_provider":"claude","agent_provider":"chatgpt","agent_run_id":"web-abcdef1234567890"}'),
        ("deep", stamp(1), "browser_extension", "session", "browser_agent_run_started", "[" * 2000 + "0" + "]" * 2000),
    ]
    with database(invalid + [row("valid", 2)]) as db:
        result = read(db)
    run, = result["executions"]
    assert run["observed_event_count"] == 1
    assert result["evidence_rows_invalid_metadata"] == 2
    assert result["evidence_rows_considered"] == 3


def test_distinct_run_cap_disclosed_separately_from_raw_scan():
    rows = [row(str(i), i, metadata={**META, "agent_run_id": f"web-{i:016x}"}) for i in range(10)]
    with database(rows) as db:
        result = read(db, limit=2)
    assert result["returned"] == 2
    assert result["agent_execution_count_considered"] == 10
    assert result["agent_executions_omitted_by_limit"] == 8
    assert result["evidence_scan_truncated"] is False


def test_randomized_grant_and_requested_bounds_match_exact_datetime_oracle(monkeypatch):
    rng = Random(1794)
    for _ in range(100):
        records = [(i, rng.randrange(-5000, 5000)) for i in range(200)]
        a, b = sorted(rng.sample(range(-5000, 5000), 2))
        current = rng.randrange(-5000, 5000)
        since = rng.randrange(-5000, 5000)
        cap = rng.randrange(1, 50)
        captured = []
        monkeypatch.setattr(module, "browser_ai_agent_runs", lambda rows: captured.extend(rows) or [])
        rows = [row(str(i), us, offset=rng.choice([-300, 0, 60, 330])) for i, us in records]
        eligible = sorted((us, i) for i, us in records if (a <= us < b or us >= current) and us >= since)
        with database(rows) as db:
            result = read(db, {"mode": "selected_range", "since": stamp(a), "until": stamp(b)},
                          run_started_at=stamp(current), since=stamp(since), evidence_limit=cap)
        assert [r["event_id"] for r in captured] == [str(i) for _, i in eligible[-cap:]]
        assert result["evidence_scan_truncated"] is (len(eligible) > cap)


@pytest.mark.parametrize("change", ["none", "revoke", "delete", "restart"])
def test_browser_route_revalidates_live_grant_after_projection(monkeypatch, change):
    from fastapi import HTTPException, Request
    from server import agent_execution_trace_routes as route, db
    from shared import history_policy

    request = Request({"type": "http", "method": "GET", "path": "/v1/browser-ai-runs",
                       "headers": [(b"x-openworkgraph-context", b"ai")]})
    state = {"grant": ALL, "generation": 1}
    monkeypatch.setattr(history_policy, "ai_history_snapshot", lambda: (dict(state["grant"]), state["generation"]))
    monkeypatch.setenv("WORKFLOW_OBSERVER_RUN_STARTED_AT", stamp(0))
    monkeypatch.setattr(route, "_require_agent_report_read", lambda request: None)

    @contextmanager
    def connect():
        conn = database([row("valid", 1)])
        try:
            yield conn
        finally:
            conn.close()

    monkeypatch.setattr(db, "connect", connect)
    original = module.browser_ai_agent_runs

    def project(rows):
        if change == "revoke":
            state["grant"] = OFF
        elif change == "delete":
            state["generation"] += 1
        elif change == "restart":
            monkeypatch.setenv("WORKFLOW_OBSERVER_RUN_STARTED_AT", stamp(2))
        return original(rows)

    monkeypatch.setattr(module, "browser_ai_agent_runs", project)
    if change == "none":
        response = route.get_local_browser_ai_runs(request)
        assert response.headers["Cache-Control"] == "no-store"
        result = json.loads(response.body)
        assert result["returned"] == 1
    else:
        with pytest.raises(HTTPException) as exc:
            route.get_local_browser_ai_runs(request)
        assert exc.value.status_code == 403
