"""Server-side exact saved-history authorization of structural agent traces."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from random import Random
import sqlite3

import pytest

from server.agent_history_scope import scoped_agent_rows


BASE = datetime(2026, 10, 14, 9, tzinfo=timezone.utc)
ALL = {"mode": "all_saved"}
OFF = {"mode": "off"}


def database(rows):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE events(id INTEGER PRIMARY KEY, event_id TEXT, observed_at TEXT, source TEXT, event_type TEXT)")
    conn.executemany("INSERT INTO events(event_id, observed_at, source, event_type) VALUES (?, ?, ?, ?)", rows)
    return conn


def row(label, microseconds, *, offset=0, source="agent", event_type="agent_tool_call"):
    dt = (BASE + timedelta(microseconds=microseconds)).astimezone(timezone(timedelta(minutes=offset)))
    return label, dt.isoformat(), source, event_type


def read(conn, *, lease=ALL, run_started_at=None, since=None, until=None, limit=100):
    rows, truncated, mode = scoped_agent_rows(
        conn, lease=lease, run_started_at=run_started_at, since=since, until=until, limit=limit,
    )
    return [item["event_id"] for item in rows], truncated, mode


def test_exact_current_run_lower_bound_with_timezone_offsets():
    with database([row("outside", -1, offset=60), row("inside", 0, offset=-300),
                   row("later", 1, offset=330)]) as conn:
        assert read(conn, lease=OFF, run_started_at=BASE.isoformat()) == (
            ["inside", "later"], False, "off"
        )


def test_selected_range_upper_bound_is_exclusive_before_limit():
    end = BASE + timedelta(microseconds=100)
    lease = {"mode": "selected_range", "since": BASE.isoformat(), "until": end.isoformat()}
    with database([row("outside", -1), row("first", 0), row("last", 99, offset=60),
                   row("upper", 100), row("future", 101), row("far-future", 5000)]) as conn:
        assert read(conn, lease=lease, limit=2) == (["first", "last"], False, "selected_range")
        assert read(conn, lease=lease, limit=1) == (["last"], True, "selected_range")


def test_requested_bounds_intersect_grant_and_current_run():
    end = BASE + timedelta(microseconds=100)
    run = BASE + timedelta(microseconds=200)
    lease = {"mode": "selected_range", "since": BASE.isoformat(), "until": end.isoformat()}
    with database([row("before", -1), row("selected", 50), row("gap", 150),
                   row("current", 200), row("after-request", 301)]) as conn:
        assert read(conn, lease=lease, run_started_at=run.isoformat(),
                    since=(BASE + timedelta(microseconds=25)).isoformat(),
                    until=(BASE + timedelta(microseconds=300)).isoformat()) == (
            ["selected", "current"], False, "selected_range"
        )


def test_no_grant_and_no_current_recording_fail_closed():
    with database([row("old", 0)]) as conn:
        with pytest.raises(PermissionError):
            read(conn, lease=OFF)
        with pytest.raises(PermissionError):
            read(conn, lease={"mode": "invented"})
        with pytest.raises(PermissionError):
            read(conn, lease={"mode": "selected_range", "since": "invalid", "until": "invalid"})


@pytest.mark.parametrize("value", ["not-a-timestamp", "2026-10-14T09:00:00", "", "2026-13-01T00:00:00Z"])
@pytest.mark.parametrize("key", ["since", "until"])
def test_invalid_requested_bounds_are_never_silently_removed(value, key):
    with database([row("event", 0)]) as conn:
        with pytest.raises(ValueError, match="timezone-aware"):
            read(conn, **{key: value})


def test_reverse_range_is_empty_and_never_expanded():
    with database([row("event", 0)]) as conn:
        assert read(conn, since=(BASE + timedelta(seconds=1)).isoformat(), until=BASE.isoformat()) == (
            [], False, "all_saved"
        )


def test_legacy_agent_event_type_is_retained_and_human_events_are_not_read():
    with database([
        row("agent", 0), row("legacy", 1, source="desktop"),
        row("human", 2, source="desktop", event_type="focus_span"),
        ("naive", "2026-10-14T09:00:00", "agent", "agent_tool_call"),
    ]) as conn:
        assert read(conn) == (["agent", "legacy"], False, "all_saved")


def test_tied_timestamp_limit_is_deterministic_and_exact_capacity_is_not_truncation():
    with database([row("first", 0), row("second", 0), row("third", 0)]) as conn:
        assert read(conn, limit=3) == (["first", "second", "third"], False, "all_saved")
        assert read(conn, limit=2) == (["second", "third"], True, "all_saved")


@pytest.mark.parametrize("legacy_sqlite", [False, True])
def test_grant_and_query_fences_match_exact_datetime_oracle(monkeypatch, legacy_sqlite):
    if legacy_sqlite:
        monkeypatch.setattr(sqlite3, "sqlite_version_info", (3, 34, 0))
    rng = Random(1794)
    for _ in range(100):
        records = [(i, rng.randrange(-5000, 5000)) for i in range(200)]
        rows = [row(str(i), us, offset=rng.choice([-300, 0, 60, 330])) for i, us in records]
        a, b = sorted(rng.sample(range(-5000, 5000), 2))
        c, d = sorted(rng.sample(range(-5000, 5000), 2))
        run = rng.randrange(-5000, 5000)
        limit = rng.randrange(1, 50)
        fmt = lambda us: (BASE + timedelta(microseconds=us)).isoformat()
        lease = {"mode": "selected_range", "since": fmt(a), "until": fmt(b)}
        expected = sorted(((us, i) for i, us in records if (a <= us < b or us >= run) and c <= us < d))
        with database(rows) as conn:
            actual, truncated, mode = read(conn, lease=lease, run_started_at=fmt(run),
                                           since=fmt(c), until=fmt(d), limit=limit)
        assert actual == [str(i) for _, i in expected[-limit:]]
        assert truncated is (len(expected) > limit)
        assert mode == "selected_range"


@pytest.mark.parametrize("legacy_sqlite", [False, True])
def test_disjoint_agent_sources_do_not_duplicate_or_drop_null_source_rows(monkeypatch, legacy_sqlite):
    if legacy_sqlite:
        monkeypatch.setattr(sqlite3, "sqlite_version_info", (3, 34, 0))
    with database([
        row("agent", 0), row("legacy", 1, source="desktop"),
        row("null-source", 2, source=None),
        row("agent-custom", 3, event_type="custom"),
        row("not-agent", 4, source="desktop", event_type="agentXtool_call"),
    ]) as conn:
        assert read(conn) == (["agent", "legacy", "null-source", "agent-custom"], False, "all_saved")


def test_materialized_agent_instants_normalize_each_agent_row_once(monkeypatch):
    if sqlite3.sqlite_version_info < (3, 35, 0):
        pytest.skip("materialized CTE requires SQLite 3.35")
    from server import agent_history_scope

    original = agent_history_scope._exact_utc
    calls = []

    def spy(value):
        if value is not None:
            calls.append(value)
        return original(value)

    monkeypatch.setattr(agent_history_scope, "_exact_utc", spy)
    with database([
        row(f"human-{i}", i, source="desktop", event_type="focus_span") for i in range(500)
    ] + [
        row(f"agent-{i}", i, source="agent") for i in range(20)
    ] + [
        row(f"legacy-{i}", i, source="desktop") for i in range(10)
    ]) as conn:
        conn.execute("CREATE INDEX agent_source ON events(source)")
        conn.execute("CREATE INDEX event_type ON events(event_type)")
        labels, truncated, _ = read(conn, limit=2)
    assert labels == ["agent-18", "agent-19"]
    assert truncated is True
    assert len(calls) == 30
