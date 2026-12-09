"""Exercise the exact proposal source query against a real SQLite database."""
import sqlite3

import pytest

from shared.local_proposal_source import (
    proposal_source_sql, require_clean_proposal_source, sqlite_proposal_instant_us,
)


@pytest.fixture
def db():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE events(event_id TEXT, observed_at TEXT, source TEXT, event_type TEXT)")
    conn.execute("CREATE INDEX idx_events_instant ON events(julianday(observed_at), event_id)")
    conn.create_function("owg_proposal_instant_us", 1, sqlite_proposal_instant_us, deterministic=True)
    try:
        yield conn
    finally:
        conn.close()


def insert(db, entries):
    db.executemany("INSERT INTO events VALUES (?, ?, ?, ?)",
                   [(rid, stamp, "desktop", "focus_span") for rid, stamp in entries])


def select(db, since, until, limit=100):
    sql, params = proposal_source_sql(since=since, until=until, limit=limit)
    return [dict(row) for row in db.execute(sql, params)]


def test_exact_window_recovers_valid_rows_at_both_rounded_boundaries(db, monkeypatch):
    from shared import evidence_deletion
    monkeypatch.setattr(evidence_deletion, "read_state", lambda: {"intervals": []})
    start = "2026-01-01T10:00:00.000400Z"
    end = "2026-01-01T11:00:00.000400Z"
    insert(db, [("before", "2026-01-01T10:00:00.000399Z"), ("start", start),
                ("inside", "2026-01-01T11:00:00.000399Z"), ("end", end),
                ("after", "2026-01-01T11:00:00.000401Z")])
    selected = select(db, start, end)
    assert [row["event_id"] for row in selected] == ["inside", "start"]
    require_clean_proposal_source(selected, since=start, until=end)
    assert [row["event_id"] for row in select(db, start, end, 1)] == ["inside"]


def test_limit_is_applied_after_exact_filter_and_order(db):
    start = "2026-01-01T10:00:00.000100Z"
    end = "2026-01-01T10:00:00.000400Z"
    insert(db, [("z-older", start), ("a-newer", "2026-01-01T10:00:00.000300Z"),
                ("z-outside", end), ("zz-outside", "2026-01-01T10:00:00.000450Z")])
    assert [row["event_id"] for row in select(db, start, end, 1)] == ["a-newer"]
    assert [row["event_id"] for row in select(db, start, end, 2)] == ["a-newer", "z-older"]


def test_equivalent_offsets_and_tie_breaks(db):
    insert(db, [("a", "2026-01-01T10:00:00.000400Z"),
                ("b", "2026-01-01T11:00:00.000400+01:00"),
                ("c", "2026-01-01T05:30:00.000400-04:30"),
                ("before", "2026-01-01T10:59:59.999999+01:00")])
    selected = select(db, "2026-01-01T10:00:00.000400Z", None)
    assert [row["event_id"] for row in selected] == ["c", "b", "a"]


def test_upper_only_window_and_malformed_rows(db):
    insert(db, [("good", "2026-01-01T10:00:00.000399Z"),
                ("naive", "2026-01-01T10:00:00"), ("invalid", "bad"),
                ("end", "2026-01-01T10:00:00.000400Z")])
    assert [row["event_id"] for row in select(db, None, "2026-01-01T10:00:00.000400Z")] == ["good"]


def test_agent_filter_and_coarse_index(db):
    db.executemany("INSERT INTO events VALUES (?, ?, ?, ?)", [
        ("desktop", "2026-01-01T10:00:00Z", "desktop", "focus_span"),
        ("agent", "2026-01-01T10:00:00Z", "agent", "run_started"),
        ("legacy", "2026-01-01T10:00:00Z", "desktop", "agent_run_started"),
    ])
    sql, params = proposal_source_sql(since="2026-01-01T09:00:00Z",
                                      until="2026-01-01T11:00:00Z", limit=10, agent_only=True)
    assert [row["event_id"] for row in db.execute(sql, params)] == ["legacy", "agent"]
    plan = " ".join(str(row[3]) for row in db.execute("EXPLAIN QUERY PLAN " + sql, params))
    assert "idx_events_instant" in plan and "SEARCH" in plan


@pytest.mark.parametrize("since,until,limit", [
    (None, None, 10), ("bad", None, 10), ("2026-01-01T10:00:00Z", "2026-01-01T09:00:00Z", 10),
    ("2026-01-01T10:00:00Z", None, 0), ("2026-01-01T10:00:00Z", None, 100001),
])
def test_invalid_query_controls(since, until, limit):
    with pytest.raises(ValueError):
        proposal_source_sql(since=since, until=until, limit=limit)
