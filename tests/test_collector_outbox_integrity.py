"""Durable collector queue integrity, corruption isolation and deletion boundaries."""
from __future__ import annotations

import json
import sqlite3

import pytest

from collector.outbox import EventOutbox, decode_queued_event

SINCE = "2026-10-01T10:00:00+00:00"
UNTIL = "2026-10-01T11:00:00+00:00"


def event(identity, timestamp=SINCE, **extra):
    return {"event_id": identity, "observed_at": timestamp, "device_id": "device",
            "session_id": "session", "event_type": "focus_span", "app": "Editor",
            "duration_seconds": 0, "metadata": {}, **extra}


def insert_raw(path, rows):
    with sqlite3.connect(path) as conn:
        conn.executemany("INSERT INTO pending_events(event_id,payload_json) VALUES (?,?)", rows)


def test_legacy_schema_migration_preserves_rows_and_order(tmp_path):
    path = tmp_path / "queue.db"
    with sqlite3.connect(path) as conn:
        conn.execute("""CREATE TABLE pending_events (
            event_id TEXT PRIMARY KEY, payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            attempts INTEGER NOT NULL DEFAULT 0, last_error TEXT)""")
    raw = '{"private":"synthetic broken payload"'
    insert_raw(path, [
        ("a", json.dumps(event("a"))), ("bad", raw),
        ("b", json.dumps(event("b"))),
    ])
    queue = EventOutbox(path)
    assert [row["event_id"] for row in queue.pending()] == ["a", "b"]
    assert queue.status_counts() == {"total": 3, "deliverable": 2, "blocked": 1}
    queue.acknowledge(["a", "bad"])
    assert queue.status_counts() == {"total": 2, "deliverable": 1, "blocked": 1}
    with sqlite3.connect(path) as conn:
        saved = conn.execute("SELECT payload_json,blocked_reason FROM pending_events WHERE event_id='bad'").fetchone()
        assert saved == (raw, "unreadable_local_payload")
    reopened = EventOutbox(path)
    assert reopened.blocked_count() == 1
    assert [row["event_id"] for row in reopened.pending()] == ["b"]


@pytest.mark.parametrize("payload", [
    "not-json", "null", "[]", "123", "{}", '{"event_id":"other","observed_at":"2026-10-01T10:00:00Z"}',
    '{"event_id":"bad","observed_at":"2026-10-01T10:00:00"}',
    '{"event_id":"bad","observed_at":"not-a-time"}',
    '{"event_id":"bad","observed_at":"2026-10-01T10:00:00Z","duration_seconds":NaN}',
    '{"event_id":"bad","observed_at":"2026-10-01T10:00:00Z","duration_seconds":1e300}',
    '{"event_id":"bad","observed_at":"2026-10-01T10:00:00Z","duration_seconds":true}',
    '{"event_id":"bad","observed_at":"2026-10-01T10:00:00Z","metadata":{"value":Infinity}}',
])
def test_bad_row_introduced_after_startup_does_not_starve_valid_rows(tmp_path, payload):
    path = tmp_path / "queue.db"
    queue = EventOutbox(path)
    insert_raw(path, [("bad", payload)])
    queue.enqueue(event("good"))
    assert [row["event_id"] for row in queue.pending(1)] == ["good"]
    assert queue.blocked_count() == 1
    assert queue.count() == 2
    queue.mark_failed(["bad", "good"], "synthetic failure")
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT attempts FROM pending_events WHERE event_id='bad'").fetchone() == (0,)
        assert conn.execute("SELECT attempts FROM pending_events WHERE event_id='good'").fetchone() == (1,)
    queue.acknowledge(["good"])
    assert queue.pending() == []
    assert queue.count() == 1


def test_large_corrupt_prefix_makes_bounded_progress(tmp_path):
    path = tmp_path / "queue.db"
    queue = EventOutbox(path)
    insert_raw(path, [(f"bad-{i}", "{") for i in range(600)])
    queue.enqueue(event("tail"))
    assert queue.pending(1) == []
    assert queue.blocked_count() == 257
    assert queue.pending(1) == []
    assert queue.blocked_count() == 514
    assert [row["event_id"] for row in queue.pending(1)] == ["tail"]
    assert queue.blocked_count() == 600
    queue.acknowledge(["tail"])
    assert queue.status_counts() == {"total": 600, "deliverable": 0, "blocked": 600}


def test_large_acknowledgement_and_failure_batches_remain_idempotent(tmp_path):
    path = tmp_path / "queue.db"
    queue = EventOutbox(path)
    ids = [f"event-{i}" for i in range(1100)]
    insert_raw(path, [(identity, json.dumps(event(identity))) for identity in ids])
    queue.mark_failed(ids, "retry")
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM pending_events WHERE attempts=1").fetchone() == (1100,)
    queue.acknowledge(ids)
    queue.acknowledge(ids)
    assert queue.count() == 0


def test_range_pruning_keeps_unknown_rows_without_certifying_clean(tmp_path):
    from server.evidence_deletion_receipt import _outbox

    path = tmp_path / "queue #1.db"
    queue = EventOutbox(path)
    queue.enqueue(event("inside"))
    queue.enqueue(event("outside", UNTIL))
    queue.enqueue(event("crossing", "2026-10-01T09:59:55+00:00", duration_seconds=10))
    insert_raw(path, [("unknown", "{"), ("missing-time", '{"event_id":"missing-time"}')])
    queue.pending()
    assert _outbox(path, SINCE, UNTIL) == (2, 2)
    assert queue.prune_range(SINCE, UNTIL) == 2
    assert _outbox(path, SINCE, UNTIL) == (0, 2)
    assert queue.status_counts() == {"total": 3, "deliverable": 1, "blocked": 2}
    with pytest.raises(ValueError):
        queue.prune_range(UNTIL, SINCE)


def test_envelope_validation_does_not_echo_payload():
    with pytest.raises(ValueError, match="^Unreadable queued event envelope$"):
        decode_queued_event("id", '{"secret":"PRIVATE DATA"}')


def test_malformed_new_payload_is_retained_but_not_delivered(tmp_path):
    queue = EventOutbox(tmp_path / "queue.db")
    for value in (event("bad-time", "invalid"), event("bad-duration", duration_seconds=float("nan")),
                  event("bad-unicode", metadata={"value": chr(0xd800)})):
        queue.enqueue(value)
    queue.enqueue(event("good"))
    assert [row["event_id"] for row in queue.pending()] == ["good"]
    assert queue.status_counts() == {"total": 4, "deliverable": 1, "blocked": 3}


def test_invalid_sqlite_text_is_isolated_at_startup_and_during_delivery(tmp_path):
    from server.evidence_deletion_receipt import _outbox

    path = tmp_path / "queue.db"
    queue = EventOutbox(path)
    with sqlite3.connect(path) as conn:
        conn.execute("INSERT INTO pending_events(event_id,payload_json) VALUES ('broken',CAST(x'ff' AS TEXT))")
        conn.execute("INSERT INTO pending_events(event_id,payload_json) VALUES (CAST(x'ff' AS TEXT),'{}')")
    queue.enqueue(event("first"))
    queue = EventOutbox(path)
    assert [row["event_id"] for row in queue.pending()] == ["first"]
    assert queue.blocked_count() == 2
    with sqlite3.connect(path) as conn:
        conn.execute("INSERT INTO pending_events(event_id,payload_json) VALUES ('late',CAST(x'fe' AS TEXT))")
        conn.execute("INSERT INTO pending_events(event_id,payload_json) VALUES (CAST(x'fe' AS TEXT),'{}')")
    queue.acknowledge(["first"])
    queue.enqueue(event("second"))
    assert [row["event_id"] for row in queue.pending()] == ["second"]
    assert queue.blocked_count() == 4
    assert _outbox(path, SINCE, UNTIL) == (1, 4)
    assert queue.prune_range(SINCE, UNTIL) == 1
    assert _outbox(path, SINCE, UNTIL) == (0, 4)
    assert queue.prune_sessions("human", ["session"]) == 0
    with sqlite3.connect(path) as conn:
        payloads = conn.execute("SELECT hex(CAST(payload_json AS BLOB)) FROM pending_events").fetchall()
    assert {row[0] for row in payloads} == {"FF", "FE", "7B7D"}


def test_null_legacy_primary_key_cannot_permanently_starve_queue(tmp_path):
    from server.evidence_deletion_receipt import _outbox

    path = tmp_path / "queue.db"
    queue = EventOutbox(path)
    with sqlite3.connect(path) as conn:
        conn.execute("INSERT INTO pending_events(event_id,payload_json) VALUES (NULL,'{}')")
    queue.enqueue(event("valid"))
    assert [row["event_id"] for row in queue.pending(1)] == ["valid"]
    assert queue.status_counts() == {"total": 2, "deliverable": 1, "blocked": 1}
    assert _outbox(path, SINCE, UNTIL) == (1, 1)
    assert queue.prune_sessions("human", ["session"]) == 1
    assert _outbox(path, SINCE, UNTIL) == (0, 1)


def test_late_repair_does_not_get_marked_as_corrupt_by_stale_read(tmp_path, monkeypatch):
    from collector import outbox as module

    path = tmp_path / "queue.db"
    queue = EventOutbox(path)
    insert_raw(path, [("repaired", "{")])
    actual = module.decode_queued_event
    called = False

    def repair_before_classification(event_id, payload):
        nonlocal called
        if not called:
            called = True
            with sqlite3.connect(path) as conn:
                conn.execute("UPDATE pending_events SET payload_json=? WHERE event_id='repaired'",
                             (json.dumps(event("repaired")),))
        return actual(event_id, payload)

    monkeypatch.setattr(module, "decode_queued_event", repair_before_classification)
    assert queue.pending(1) == []
    assert queue.blocked_count() == 0
    assert [row["event_id"] for row in queue.pending(1)] == ["repaired"]
