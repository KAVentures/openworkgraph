"""Continuity resource fallback must never widen saved-history disclosure."""
from __future__ import annotations

import json
import sqlite3

from server.recent_resource_references import reference_tail

REF_A = "owg:r:" + "a" * 32
REF_B = "owg:r:" + "b" * 32


def test_reference_index_backfills_existing_events_and_tracks_deletion(tmp_path, monkeypatch):
    from server import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "events.db")
    db.init_db()
    with db.connect() as conn:
        conn.execute("DROP INDEX idx_events_reference_instant")
        conn.executemany(
            "INSERT INTO events(event_id, observed_at, device_id, session_id, event_type, metadata_json) "
            "VALUES (?, '2026-10-12T10:00:00Z', 'device', 'session', 'focus', ?)",
            [
                ("z-first", json.dumps({"resource_reference": {"resource_ref": REF_A}})),
                ("a-second", json.dumps({"resource_reference": {"resource_ref": REF_B}})),
                ("ordinary", "{}"),
            ],
        )
        before = reference_tail(conn, lease={"mode": "all_saved"})

    db.init_db()
    db.init_db()
    with db.connect() as conn:
        statements = []
        conn.set_trace_callback(statements.append)
        assert reference_tail(conn, lease={"mode": "all_saved"}) == before
        conn.set_trace_callback(None)
        assert [row["event_id"] for row in before["recent_evidence"]] == ["a-second", "z-first"]
        plan = conn.execute("EXPLAIN QUERY PLAN " + statements[0]).fetchall()
        assert any("idx_events_reference_instant" in row[3] for row in plan)

        conn.execute("DELETE FROM events WHERE event_id = 'a-second'")
        result = reference_tail(conn, lease={"mode": "all_saved"})
        assert [row["event_id"] for row in result["recent_evidence"]] == ["z-first"]



def test_sparse_index_preserves_exact_scope_snapshot_and_metadata_changes():
    """The partial index is an optimization, never an authorization predicate."""
    from server.db import SCHEMA

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    resource = json.dumps({"resource_reference": {"resource_ref": REF_A}})
    other = json.dumps({"resource_reference": {"resource_ref": REF_B}})
    file_pointer = json.dumps({"file_reference": {"file_ref": "owg:f:" + "c" * 32}})
    insert = (
        "INSERT INTO events(event_id, observed_at, device_id, session_id, event_type, metadata_json) "
        "VALUES (?, ?, 'device', 'session', 'focus', ?)"
    )
    conn.executemany(insert, [
        ("selected", "2026-10-12T10:00:00Z", resource),
        ("selected-end", "2026-10-13T00:00:00Z", other),
        ("gap", "2026-10-13T12:00:00Z", other),
        ("before-run", "2026-10-14T09:59:59.999999Z", other),
        ("run-start", "2026-10-14T11:00:00+01:00", other),
        ("snapshot", "2026-10-14T10:00:00.000001Z", file_pointer),
        ("after-snapshot", "2026-10-14T10:00:00.000002Z", resource),
        ("ordinary", "2026-10-14T10:00:00Z", "{}"),
        ("naive", "2026-10-14T10:00:00", resource),
        ("ambiguous", "2026-10-14T10:00:00Z",
         '{"resource_reference": {}, "resource_reference": {}}'),
    ])
    conn.executemany(insert, [
        (f"ordinary-{i}", "2026-10-15T00:00:00Z", "{}") for i in range(500)
    ])
    start = "2026-10-14T10:00:00Z"
    snapshot = "2026-10-14T10:00:00.000001Z"
    selected = {"mode": "selected_range", "since": "2026-10-12T00:00:00Z",
                "until": "2026-10-13T00:00:00Z"}
    cases = [
        ({"mode": "all_saved"}, None, None),
        ({"mode": "off"}, start, snapshot),
        (selected, start, snapshot),
        (selected, None, snapshot),
    ]

    def read(case):
        lease, current, boundary = case
        return reference_tail(conn, lease=lease, run_started_at=current,
                              snapshot_at=boundary, limit=100)

    def ids(result):
        return {row["event_id"] for row in result["recent_evidence"]}

    index_sql = conn.execute(
        "SELECT sql FROM sqlite_master WHERE name = 'idx_events_reference_instant'"
    ).fetchone()[0]
    conn.execute("DROP INDEX idx_events_reference_instant")
    expected = [read(case) for case in cases]
    assert ids(expected[1]) == {"run-start", "snapshot"}
    assert ids(expected[2]) == {"selected", "run-start", "snapshot"}
    assert ids(expected[3]) == {"selected"}
    conn.execute(index_sql)
    for case, before in zip(cases, expected):
        statements = []
        conn.set_trace_callback(statements.append)
        try:
            assert read(case) == before
        finally:
            conn.set_trace_callback(None)
        query = next(sql for sql in statements
                     if sql.startswith("SELECT event_id, observed_at, metadata_json FROM events"))
        plan = conn.execute("EXPLAIN QUERY PLAN " + query).fetchall()
        assert any("idx_events_reference_instant" in row[3] for row in plan)

    # A pointer can appear or disappear after a metadata update, including
    # privacy migrations. The index must reflect both directions and deletes.
    conn.execute("UPDATE events SET metadata_json = ? WHERE event_id = 'ordinary'", (resource,))
    conn.execute("UPDATE events SET metadata_json = '{}' WHERE event_id = 'run-start'")
    conn.execute("DELETE FROM events WHERE event_id = 'snapshot'")
    conn.execute(insert, ("new-file", start, file_pointer))
    indexed = [read(case) for case in cases]
    assert ids(indexed[1]) == {"ordinary", "new-file"}
    assert ids(indexed[2]) == {"selected", "ordinary", "new-file"}
    conn.execute("DROP INDEX idx_events_reference_instant")
    assert [read(case) for case in cases] == indexed
    conn.close()


def _database():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript("""
    CREATE TABLE events(
      id INTEGER PRIMARY KEY, event_id TEXT, observed_at TEXT,
      source TEXT, metadata_json TEXT
    );
    """)
    rows = [
        (1, "old", "2026-10-12T10:00:00Z", "browser_extension",
         {"resource_reference": {"provider": "github", "resource_kind": "pull_request",
                                 "resource_ref": REF_A, "host": "github.com",
                                 "resolver_locator": "https://secret.example/key?token=bad"},
          "message_body": "PRIVATE_MESSAGE"}),
        (2, "new", "2026-10-14T10:00:00Z", "browser_extension",
         {"resource_reference": {"provider": "gmail", "resource_kind": "message",
                                 "resource_ref": REF_B, "host": "mail.google.com"}}),
        (3, "non-pointer", "2026-10-14T10:01:00Z", "desktop",
         {"message_body": "PRIVATE_MESSAGE"}),
    ]
    db.executemany("INSERT INTO events VALUES (?, ?, ?, ?, ?)", [
        (i, eid, at, source, json.dumps(meta)) for i, eid, at, source, meta in rows
    ])
    return db


def test_off_grant_sees_only_current_session_and_never_returns_raw_text():
    db = _database()
    result = reference_tail(db, lease={"mode": "off"},
                            run_started_at="2026-10-14T00:00:00Z")
    assert [row["event_id"] for row in result["recent_evidence"]] == ["new"]
    assert "PRIVATE" not in str(result)
    assert "secret.example" not in str(result)
    assert result["history_access_limited"] is True


def test_off_without_current_run_fails_closed():
    db = _database()
    result = reference_tail(db, lease={"mode": "off"}, run_started_at=None)
    assert result["recent_evidence"] == []


def test_selected_window_exposes_only_its_dates_plus_current_run():
    db = _database()
    result = reference_tail(
        db, lease={"mode": "selected_range", "since": "2026-10-12T00:00:00Z",
                   "until": "2026-10-13T00:00:00Z"},
        run_started_at="2026-10-14T00:00:00Z",
    )
    assert {row["event_id"] for row in result["recent_evidence"]} == {"old", "new"}
    assert "PRIVATE_MESSAGE" not in str(result)
    assert "token=bad" not in str(result)
    assert result["recent_evidence"][0]["metadata"]["resource_reference"]["resource_ref"] == REF_B


def test_all_saved_does_not_retain_arbitrary_metadata():
    db = _database()
    result = reference_tail(db, lease={"mode": "all_saved"}, run_started_at=None)
    assert len(result["recent_evidence"]) == 2
    assert "resolver_locator" not in str(result)
    assert "message_body" not in str(result)
    assert "host" in str(result)



def _insert_reference_rows(db, rows):
    db.execute("DELETE FROM events")
    db.executemany("INSERT INTO events VALUES (?, ?, ?, ?, ?)", [
        (index, event_id, observed_at, "browser_extension", json.dumps(metadata))
        for index, (event_id, observed_at, metadata) in enumerate(rows, start=1)
    ])


def _pointer(ref):
    return {"resource_reference": {"resource_ref": ref, "provider": "github"}}


def test_reference_tail_prioritizes_distinct_records_over_replayed_observations():
    db = _database()
    rows = [("older-record", "2026-10-12T10:00:00Z", _pointer(REF_B))]
    rows += [(f"repeat-{i}", "2026-10-14T10:00:00Z", _pointer(REF_A)) for i in range(200)]
    _insert_reference_rows(db, rows)
    result = reference_tail(db, lease={"mode": "all_saved"}, limit=2)
    assert [row["event_id"] for row in result["recent_evidence"]] == ["repeat-199", "older-record"]
    assert result["distinct_references_returned"] == 2
    assert result["reference_rows_examined"] == 201
    assert result["reference_rows_unexamined"] is False
    assert result["reference_tail_is_complete_history"] is False


def test_reference_tail_preserves_recent_repeats_when_no_other_distinct_records():
    db = _database()
    _insert_reference_rows(db, [
        (f"event-{i}", "2026-10-14T10:00:00Z", _pointer(REF_A)) for i in range(5)
    ])
    result = reference_tail(db, lease={"mode": "all_saved"}, limit=3)
    assert [row["event_id"] for row in result["recent_evidence"]] == ["event-4", "event-3", "event-2"]
    assert result["distinct_references_returned"] == 1
    assert result["returned"] == 3


def test_reference_scan_exhaustion_is_explicit():
    db = _database()
    rows = [("older-record", "2026-10-12T10:00:00Z", _pointer(REF_B))]
    rows += [(f"repeat-{i}", "2026-10-14T10:00:00Z", _pointer(REF_A)) for i in range(300)]
    _insert_reference_rows(db, rows)
    result = reference_tail(db, lease={"mode": "all_saved"}, limit=2)
    assert result["reference_rows_examined"] == result["reference_scan_budget"] == 256
    assert result["reference_scan_budget_reached"] is True
    assert result["reference_rows_unexamined"] is True
    assert result["distinct_references_returned"] == 1
    assert "older-record" not in str(result)


def test_reference_scan_stops_when_distinct_budget_is_satisfied():
    db = _database()
    _insert_reference_rows(db, [
        ("older", "2026-10-12T10:00:00Z", _pointer(REF_A)),
        ("middle", "2026-10-13T10:00:00Z", _pointer(REF_A)),
        ("latest", "2026-10-14T10:00:00Z", _pointer(REF_B)),
    ])
    result = reference_tail(db, lease={"mode": "all_saved"}, limit=2)
    assert result["reference_rows_examined"] == 2
    assert result["reference_rows_unexamined"] is True
    assert result["reference_scan_budget_reached"] is False
    assert result["distinct_references_returned"] == 2


def test_reference_scan_does_not_count_or_disclose_disallowed_rows():
    db = _database()
    _insert_reference_rows(db, [
        ("forbidden", "2026-10-12T10:00:00Z", _pointer(REF_B)),
        ("allowed", "2026-10-14T10:00:00Z", _pointer(REF_A)),
    ])
    result = reference_tail(db, lease={"mode": "off"},
                            run_started_at="2026-10-14T00:00:00Z", limit=2)
    assert result["reference_rows_examined"] == 1
    assert result["distinct_references_returned"] == 1
    assert result["reference_rows_unexamined"] is False
    assert REF_B not in str(result)
    assert "forbidden" not in str(result)


def test_invalid_pointer_rows_and_oversize_event_ids_do_not_masquerade_as_exact_evidence():
    db = _database()
    long_event = "x" * 201
    _insert_reference_rows(db, [
        ("old", "2026-10-12T10:00:00Z", _pointer(REF_A)),
        (long_event, "2026-10-13T10:00:00Z", _pointer(REF_B)),
        ("bad-pointer", "2026-10-14T10:00:00Z", _pointer("secret-invalid-reference")),
    ])
    result = reference_tail(db, lease={"mode": "all_saved"}, limit=2)
    assert result["reference_rows_invalid"] == 1
    assert result["reference_rows_without_exact_event_id"] == 1
    assert [row["event_id"] for row in result["recent_evidence"]] == ["", "old"]
    assert "secret-invalid-reference" not in str(result)
    assert "x" * 120 not in str(result)


def test_reference_row_with_both_pointers_preserves_them_without_raw_metadata():
    db = _database()
    file_ref = "owg:f:" + "f" * 24
    _insert_reference_rows(db, [
        ("event", "2026-10-14T10:00:00Z", {
            **_pointer(REF_A), "file_reference": {"file_ref": file_ref, "path": "/private/file"},
            "window_title": "private text",
        }),
    ])
    result = reference_tail(db, lease={"mode": "all_saved"}, limit=1)
    assert result["distinct_references_returned"] == 2
    assert result["recent_evidence"][0]["metadata"]["file_reference"] == {"file_ref": file_ref}
    assert "private" not in str(result)



def test_reference_tail_exact_current_run_lower_boundary():
    db = _database()
    _insert_reference_rows(db, [
        ("before", "2026-10-14T09:59:59.999999Z", _pointer(REF_B)),
        ("boundary", "2026-10-14T10:00:00.000000Z", _pointer(REF_A)),
        ("after", "2026-10-14T10:00:00.000001Z", _pointer(REF_A)),
        ("naive", "2026-10-14T10:00:01", _pointer(REF_B)),
    ])
    result = reference_tail(db, lease={"mode": "off"},
                            run_started_at="2026-10-14T10:00:00Z")
    assert {row["event_id"] for row in result["recent_evidence"]} == {"boundary", "after"}
    assert result["reference_rows_examined"] == 2
    assert REF_B not in str(result)


def test_reference_tail_exact_selected_range_with_offsets_and_exclusive_end():
    db = _database()
    _insert_reference_rows(db, [
        ("before", "2026-10-14T10:00:00.000399Z", _pointer(REF_B)),
        ("start", "2026-10-14T11:00:00.000400+01:00", _pointer(REF_A)),
        ("inside", "2026-10-14T10:00:00.000899Z", _pointer(REF_A)),
        ("end", "2026-10-14T10:00:00.000900Z", _pointer(REF_B)),
        ("after", "2026-10-14T10:00:00.000901Z", _pointer(REF_B)),
    ])
    result = reference_tail(db, lease={"mode": "selected_range",
        "since": "2026-10-14T10:00:00.000400Z",
        "until": "2026-10-14T10:00:00.000900Z"})
    assert {row["event_id"] for row in result["recent_evidence"]} == {"start", "inside"}
    assert result["reference_rows_examined"] == 2
    assert REF_B not in str(result)


def test_exact_scope_sql_used_by_resumption_filters_all_activity_not_only_pointers():
    from server.recent_resource_references import lease_window
    db = _database()
    _insert_reference_rows(db, [
        ("outside", "2026-10-14T09:59:59.999999Z", {}),
        ("inside", "2026-10-14T10:00:00.000001Z", {}),
        ("offset", "2026-10-14T11:00:00+01:00", {}),
        ("naive", "2026-10-14T10:00:00", {}),
    ])
    mode, condition, args = lease_window(
        {"mode": "off"}, "2026-10-14T10:00:00Z", connection=db,
    )
    assert mode == "off"
    ids = {row[0] for row in db.execute("SELECT event_id FROM events WHERE " + condition, args)}
    assert ids == {"inside", "offset"}


def test_exact_scope_sql_keeps_current_and_selected_windows_disjoint():
    from server.recent_resource_references import lease_window
    db = _database()
    _insert_reference_rows(db, [
        ("selected", "2026-10-12T10:00:00Z", {}),
        ("exclusive-end", "2026-10-13T00:00:00Z", {}),
        ("gap", "2026-10-13T12:00:00Z", {}),
        ("current-before", "2026-10-14T09:59:59.999999Z", {}),
        ("current", "2026-10-14T10:00:00Z", {}),
    ])
    mode, condition, args = lease_window(
        {"mode": "selected_range", "since": "2026-10-12T00:00:00Z",
         "until": "2026-10-13T00:00:00Z"},
        "2026-10-14T10:00:00Z", connection=db,
    )
    assert mode == "selected_range"
    assert {row[0] for row in db.execute("SELECT event_id FROM events WHERE " + condition, args)} == {
        "selected", "current"
    }


def test_invalid_or_naive_selected_scope_never_becomes_all_saved():
    db = _database()
    result = reference_tail(db, lease={"mode": "selected_range",
        "since": "2026-10-12T00:00:00", "until": "2026-10-15T00:00:00Z"})
    assert result["recent_evidence"] == []
    assert result["reference_rows_examined"] == 0



def test_exact_scope_sql_matches_randomized_datetime_oracle():
    from datetime import datetime, timedelta, timezone
    from random import Random
    from server.recent_resource_references import lease_window

    rng = Random(1663)
    base = datetime(2026, 10, 14, 10, tzinfo=timezone.utc)
    times = [base + timedelta(microseconds=rng.randint(-10000, 10000)) for _ in range(500)]
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE events(event_id INTEGER, observed_at TEXT)")
    db.executemany("INSERT INTO events VALUES (?, ?)", [
        (i, instant.astimezone(timezone(timedelta(minutes=rng.choice([-300, 0, 60, 330])))).isoformat())
        for i, instant in enumerate(times)
    ])
    for _ in range(100):
        start, end = sorted(base + timedelta(microseconds=rng.randint(-10000, 10000))
                            for _ in range(2))
        current = base + timedelta(microseconds=rng.randint(-10000, 10000))
        _, condition, args = lease_window(
            {"mode": "selected_range", "since": start.isoformat(), "until": end.isoformat()},
            current.isoformat(), connection=db,
        )
        actual = {row[0] for row in db.execute("SELECT event_id FROM events WHERE " + condition, args)}
        expected = {i for i, instant in enumerate(times)
                    if start <= instant < end or instant >= current}
        assert actual == expected



def test_restricted_lease_never_emits_a_rounded_authorization_predicate():
    import pytest
    from server.recent_resource_references import lease_window

    db = _database()
    grant = {"mode": "selected_range", "since": "2026-10-12T00:00:00Z",
             "until": "2026-10-13T00:00:00Z"}
    mode, condition, args = lease_window(grant)
    assert mode == "selected_range"
    assert "owg_history_utc" in condition
    assert "julianday" not in condition
    with pytest.raises(sqlite3.OperationalError, match="no such function"):
        db.execute("SELECT event_id FROM events WHERE " + condition, args).fetchall()
    assert lease_window(grant, connection=db) == (mode, condition, args)
    assert [row[0] for row in db.execute("SELECT event_id FROM events WHERE " + condition, args)] == ["old"]
