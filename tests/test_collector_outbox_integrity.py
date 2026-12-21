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


def _mock_delivery(monkeypatch, handler):
    import httpx
    from collector import main
    calls = []
    def post(url, *, json, timeout):
        assert url == "http://localhost:8787/v1/events"
        assert timeout == 5
        batch = json["events"]
        calls.append([e["event_id"] for e in batch])
        code, body = handler(batch)
        return httpx.Response(code, json=body, request=httpx.Request("POST", url))
    monkeypatch.setattr(main.httpx, "post", post)
    return main, calls


def _validation_error(index):
    return {"loc": ["body", "events", index, "metadata"], "type": "value_error",
            "input": "PRIVATE RESPONSE CONTENT"}


def test_indexed_rejection_delivers_other_rows_and_retries_after_restart(tmp_path, monkeypatch):
    from collector import outbox as module
    clock = [1000]
    monkeypatch.setattr(module.time, "time", lambda: clock[0])
    path = tmp_path / "queue.db"
    queue = EventOutbox(path)
    for identity in ("good-1", "bad", "good-2"):
        queue.enqueue(event(identity))
    def reject(batch):
        errors = [_validation_error(i) for i, e in enumerate(batch) if e["event_id"] == "bad"]
        return (422, {"detail": errors}) if errors else (200, {"inserted": len(batch)})
    main, calls = _mock_delivery(monkeypatch, reject)
    assert main.deliver_outbox_once(queue, "http://localhost:8787") == 2
    assert calls == [["good-1", "bad", "good-2"], ["good-1", "good-2"]]
    assert queue.status_counts() == {"total": 1, "deliverable": 0, "blocked": 1}
    with sqlite3.connect(path) as conn:
        row = conn.execute("SELECT payload_json,blocked_reason,retry_after,last_error,attempts FROM pending_events").fetchone()
    assert json.loads(row[0])["event_id"] == "bad"
    assert row[1:] == ("server_validation_rejected", 1300, "server_validation_rejected", 1)
    assert "PRIVATE RESPONSE CONTENT" not in str(row)
    queue = EventOutbox(path)
    clock[0] = 1299
    assert queue.pending() == []
    clock[0] = 1300
    main, calls = _mock_delivery(monkeypatch, lambda batch: (200, {"inserted": 1}))
    assert main.deliver_outbox_once(queue, "http://localhost:8787") == 1
    assert calls == [["bad"]]
    assert queue.count() == 0


@pytest.mark.parametrize("status,body", [
    (400, {"detail": "PRIVATE RESPONSE CONTENT"}),
    (401, {"detail": "PRIVATE RESPONSE CONTENT"}),
    (403, {"detail": "PRIVATE RESPONSE CONTENT"}),
    (429, {"detail": "PRIVATE RESPONSE CONTENT"}),
    (503, {"detail": "PRIVATE RESPONSE CONTENT"}),
    (422, {"detail": [{"loc": ["body", "events"], "type": "too_long"}]}),
    (422, {"detail": [_validation_error(0), {"loc": ["body"], "type": "value_error"}]}),
    (422, {"detail": [_validation_error(True)]}),
    (422, {"detail": [_validation_error(20)]}),
    (422, {"detail": [_validation_error("01")]}),
    (422, {"detail": [_validation_error("١")]}),
    (422, {"detail": [_validation_error("1.0")]}),
    (422, {"detail": "PRIVATE RESPONSE CONTENT"}),
])
def test_ambiguous_or_transient_http_failure_does_not_defer_or_ack(tmp_path, monkeypatch, status, body):
    path = tmp_path / "queue.db"
    queue = EventOutbox(path)
    queue.enqueue(event("a"))
    queue.enqueue(event("b"))
    main, calls = _mock_delivery(monkeypatch, lambda batch: (status, body))
    assert main.deliver_outbox_once(queue, "http://localhost:8787") == 0
    assert calls == [["a", "b"]]
    assert queue.status_counts() == {"total": 2, "deliverable": 2, "blocked": 0}
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT DISTINCT last_error, attempts FROM pending_events").fetchall() == [
            ("local_delivery_http_failure", 1)]


def test_rejection_does_not_mark_concurrently_repaired_payload(tmp_path, monkeypatch):
    path = tmp_path / "queue.db"
    queue = EventOutbox(path)
    queue.enqueue(event("a", metadata={"old": True}))
    queue.enqueue(event("b"))
    def reject_and_repair(batch):
        if len(batch) == 2:
            with sqlite3.connect(path) as conn:
                conn.execute("UPDATE pending_events SET payload_json=? WHERE event_id='a'",
                             (json.dumps(event("a", metadata={"old": 1})),))
            return 422, {"detail": [_validation_error(0)]}
        return 200, {"inserted": 1}
    main, calls = _mock_delivery(monkeypatch, reject_and_repair)
    assert main.deliver_outbox_once(queue, "http://localhost:8787") == 1
    assert calls == [["a", "b"], ["b"]]
    assert queue.status_counts() == {"total": 1, "deliverable": 1, "blocked": 0}
    assert queue.pending()[0]["metadata"] == {"old": 1}


def test_oversize_batch_splits_in_order_and_defers_only_singleton(tmp_path, monkeypatch):
    queue = EventOutbox(tmp_path / "queue.db")
    for identity in ("a", "large", "b", "c"):
        queue.enqueue(event(identity))
    def reject_size(batch):
        return (413, {}) if len(batch) > 1 or batch[0]["event_id"] == "large" else (200, {"inserted": 1})
    main, calls = _mock_delivery(monkeypatch, reject_size)
    assert main.deliver_outbox_once(queue, "http://localhost:8787") == 3
    assert [ids[0] for ids in calls if len(ids) == 1] == ["a", "large", "b", "c"]
    assert queue.status_counts() == {"total": 1, "deliverable": 0, "blocked": 1}


def test_all_oversize_full_batch_makes_progress_within_request_budget(tmp_path, monkeypatch):
    queue = EventOutbox(tmp_path / "queue.db")
    insert_raw(queue.path, [(str(i), json.dumps(event(str(i)))) for i in range(510)])
    main, calls = _mock_delivery(monkeypatch, lambda batch: (413, {}))
    assert main.deliver_outbox_once(queue, "http://localhost:8787", limit=1000) == 0
    assert len(calls) <= 12
    assert len(calls[0]) == 500
    assert queue.blocked_count() >= 1
    assert queue.count() == 510


def test_due_retries_reactivate_at_most_one_per_poll(tmp_path, monkeypatch):
    from collector import outbox as module
    clock = [1000]
    monkeypatch.setattr(module.time, "time", lambda: clock[0])
    queue = EventOutbox(tmp_path / "queue.db")
    for identity in ("a", "b", "c"):
        queue.enqueue(event(identity))
    assert queue.defer_rejected(queue.pending(), "server_validation_rejected") == 3
    queue.enqueue(event("tail"))
    clock[0] = 1300
    assert [e["event_id"] for e in queue.pending()] == ["a", "tail"]
    assert queue.blocked_count() == 2
    queue.acknowledge(["a", "tail"])
    assert [e["event_id"] for e in queue.pending()] == ["b"]
    assert queue.blocked_count() == 1


def test_stop_signal_during_split_leaves_unattempted_rows_durable(tmp_path, monkeypatch):
    from threading import Event
    queue = EventOutbox(tmp_path / "queue.db")
    queue.enqueue(event("a"))
    queue.enqueue(event("b"))
    stop = Event()
    def stop_after_request(batch):
        stop.set()
        return 413, {}
    main, calls = _mock_delivery(monkeypatch, stop_after_request)
    assert main.deliver_outbox_once(queue, "http://localhost:8787", stop=stop) == 0
    assert calls == [["a", "b"]]
    assert queue.count() == 2 and queue.blocked_count() == 0


def test_worker_survives_temporary_sqlite_failure(monkeypatch):
    from collector import main
    from threading import Event
    stop = Event()
    attempts = []
    def deliver(*args, **kwargs):
        attempts.append(1)
        if len(attempts) == 1:
            raise sqlite3.OperationalError("locked")
        stop.set()
        return 0
    monkeypatch.setattr(main, "deliver_outbox_once", deliver)
    main._delivery_worker(object(), "http://localhost:8787", stop)
    assert len(attempts) == 2


def test_actual_owg_validation_handler_can_isolate_multiple_pages_of_rejections(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.exceptions import RequestValidationError
    from fastapi.testclient import TestClient
    from server.main import EventBatch, safe_validation_error
    from collector import main

    app = FastAPI()
    app.add_exception_handler(RequestValidationError, safe_validation_error)
    accepted = []
    calls = []

    def ingest(batch):
        accepted.extend(e.event_id for e in batch.events)
        return {"inserted": len(batch.events)}
    # This file uses postponed annotations; bind the actual locally
    # imported model before FastAPI inspects the route.
    ingest.__annotations__["batch"] = EventBatch
    app.post("/v1/events")(ingest)

    queue = EventOutbox(tmp_path / "queue.db")
    for i in range(45):
        queue.enqueue(event(f"bad-{i}", duration_seconds=-1))
    for i in range(4):
        queue.enqueue(event(f"good-{i}"))
    with TestClient(app) as client:
        def post(url, *, json, timeout):
            response = client.post("/v1/events", json=json)
            calls.append(response.status_code)
            if response.status_code == 422:
                assert isinstance(response.json()["detail"][0]["loc"][2], str)
                assert "input" not in response.json()["detail"][0]
            return response
        monkeypatch.setattr(main.httpx, "post", post)
        assert main.deliver_outbox_once(queue, "http://localhost:8787") == 4
    assert calls == [422, 422, 422, 200]
    assert accepted == [f"good-{i}" for i in range(4)]
    assert queue.status_counts() == {"total": 45, "deliverable": 0, "blocked": 45}


def test_followup_split_does_not_send_rows_removed_or_repaired_during_request(tmp_path, monkeypatch):
    path = tmp_path / "queue.db"
    queue = EventOutbox(path)
    for identity in ("a", "removed", "repaired", "b"):
        queue.enqueue(event(identity))
    def split_and_mutate(batch):
        if len(batch) == 4:
            with sqlite3.connect(path) as conn:
                conn.execute("DELETE FROM pending_events WHERE event_id='removed'")
                conn.execute("UPDATE pending_events SET payload_json=? WHERE event_id='repaired'",
                             (json.dumps(event("repaired", metadata={"changed": True})),))
            return 413, {}
        return 200, {"inserted": len(batch)}
    main, calls = _mock_delivery(monkeypatch, split_and_mutate)
    assert main.deliver_outbox_once(queue, "http://localhost:8787") == 2
    assert calls == [["a", "removed", "repaired", "b"], ["a"], ["b"]]
    assert queue.pending() == [event("repaired", metadata={"changed": True})]


def test_success_does_not_acknowledge_concurrent_replacement(tmp_path, monkeypatch):
    path = tmp_path / "queue.db"
    queue = EventOutbox(path)
    queue.enqueue(event("a"))
    queue.enqueue(event("b"))
    def replace_before_ack(batch):
        with sqlite3.connect(path) as conn:
            conn.execute("UPDATE pending_events SET payload_json=? WHERE event_id='a'",
                         (json.dumps(event("a", metadata={"changed": True})),))
        return 200, {"inserted": 2}
    main, calls = _mock_delivery(monkeypatch, replace_before_ack)
    assert main.deliver_outbox_once(queue, "http://localhost:8787") == 1
    assert calls == [["a", "b"]]
    assert queue.pending() == [event("a", metadata={"changed": True})]


def test_temporarily_rejected_row_remains_eligible_for_user_range_deletion(tmp_path, monkeypatch):
    from collector import outbox as module
    clock = [1000]
    monkeypatch.setattr(module.time, "time", lambda: clock[0])
    queue = EventOutbox(tmp_path / "queue.db")
    queue.enqueue(event("inside"))
    queue.enqueue(event("outside", UNTIL))
    assert queue.defer_rejected(queue.pending(), "server_validation_rejected") == 2
    assert queue.prune_range(SINCE, UNTIL) == 1
    clock[0] = 1300
    assert [row["event_id"] for row in queue.pending()] == ["outside"]
    assert queue.count() == 1


def test_backward_clock_correction_reconsiders_only_one_delayed_row(tmp_path, monkeypatch):
    from collector import outbox as module
    clock = [100000]
    monkeypatch.setattr(module.time, "time", lambda: clock[0])
    queue = EventOutbox(tmp_path / "queue.db")
    for identity in ("a", "b"):
        queue.enqueue(event(identity))
    assert queue.defer_rejected(queue.pending(), "server_validation_rejected") == 2
    clock[0] = 1000
    first = queue.pending()
    assert [row["event_id"] for row in first] == ["a"]
    assert queue.defer_rejected(first, "server_validation_rejected") == 1
    # The corrected deadline on a must not be reactivated immediately.
    assert [row["event_id"] for row in queue.pending()] == ["b"]
    assert queue.blocked_count() == 1


def test_blob_identity_does_not_repeat_delivery_or_delete_unrelated_text_key(tmp_path):
    path = tmp_path / "queue.db"
    queue = EventOutbox(path)
    # SQLite's TEXT affinity permits a distinct BLOB primary key with the
    # same decoded bytes. Only the text key is safely acknowledgeable.
    with sqlite3.connect(path) as conn:
        conn.execute("INSERT INTO pending_events(event_id,payload_json) VALUES (?,?)",
                     (sqlite3.Binary(b"duplicate"), json.dumps(event("duplicate"))))
        conn.execute("INSERT INTO pending_events(event_id,payload_json) VALUES (?,?)",
                     ("duplicate", json.dumps(event("duplicate", UNTIL))))
    assert queue.pending() == [event("duplicate", UNTIL)]
    assert queue.blocked_count() == 1
    # The BLOB row has a valid timestamp, so a range deletion can remove
    # it exactly without accidentally deleting the unrelated TEXT row.
    assert queue.prune_range(SINCE, UNTIL) == 1
    assert queue.pending() == [event("duplicate", UNTIL)]
    assert queue.acknowledge_sent(queue.pending()) == 1
    assert queue.count() == 0


def test_blob_identity_at_startup_and_paged_range_pruning(tmp_path):
    path = tmp_path / "queue.db"
    queue = EventOutbox(path)
    with sqlite3.connect(path) as conn:
        conn.execute("INSERT INTO pending_events(event_id,payload_json) VALUES (?,?)",
                     (sqlite3.Binary(b"legacy"), json.dumps(event("legacy"))))
        conn.executemany("INSERT INTO pending_events(event_id,payload_json) VALUES (?,?)",
                         [(str(i), json.dumps(event(str(i), SINCE if i % 2 else UNTIL)))
                          for i in range(1200)])
    queue = EventOutbox(path)
    assert queue.blocked_count() == 1
    assert queue.prune_range(SINCE, UNTIL) == 601
    assert queue.count() == 600
    assert queue.blocked_count() == 0
    assert {row["event_id"] for row in queue.pending(1000)} == {str(i) for i in range(0, 1200, 2)}


def test_session_pruning_removes_exact_legacy_blob_row(tmp_path):
    path = tmp_path / "queue.db"
    queue = EventOutbox(path)
    with sqlite3.connect(path) as conn:
        conn.execute("INSERT INTO pending_events(event_id,payload_json) VALUES (?,?)",
                     (sqlite3.Binary(b"duplicate"), json.dumps(event("duplicate"))))
        conn.execute("INSERT INTO pending_events(event_id,payload_json) VALUES (?,?)",
                     ("duplicate", json.dumps(event("duplicate", session_id="unrelated"))))
    assert queue.prune_sessions("human", ["session"]) == 1
    assert queue.pending() == [event("duplicate", session_id="unrelated")]


def test_queue_health_reports_retry_deferred_separately_without_changing_legacy_counts(tmp_path, monkeypatch):
    from collector import outbox as module
    clock = [1000]
    monkeypatch.setattr(module.time, "time", lambda: clock[0])
    queue = EventOutbox(tmp_path / "queue.db")
    queue.enqueue(event("deferred"))
    queue.enqueue(event("good"))
    queue.enqueue(event("corrupt", "invalid"))
    assert queue.defer_rejected([e for e in queue.pending() if e["event_id"] == "deferred"],
                                "server_validation_rejected") == 1
    assert queue.status_counts() == {"total": 3, "deliverable": 1, "blocked": 2}
    assert queue.status_counts(include_breakdown=True) == {
        "total": 3, "deliverable": 1, "blocked": 2,
        "retry_deferred": 1, "blocked_without_retry": 1,
    }
    clock[0] = 1300
    assert {e["event_id"] for e in queue.pending()} == {"deferred", "good"}
    assert queue.status_counts(include_breakdown=True) == {
        "total": 3, "deliverable": 2, "blocked": 1,
        "retry_deferred": 0, "blocked_without_retry": 1,
    }


@pytest.mark.parametrize("stage", ["enqueue", "reopen", "late", "retry"])
@pytest.mark.parametrize("identity,reason", [
    ({"app": "Signal.exe", "window_title": "SYNTHETIC_SECRET"}, "personal_chat_default"),
    ({"app": "msedge.exe", "window_title": "SYNTHETIC_SECRET (InPrivate)"}, "private_browser_window"),
    ({"app": "Excluded", "window_title": "SYNTHETIC_SECRET",
      "metadata": {"excluded": True, "excluded_by": "private_browser_window"}}, "private_browser_window"),
])
def test_explicit_queue_exclusion_survives_all_delivery_entry_points(tmp_path, stage, identity, reason):
    from copy import deepcopy

    path = tmp_path / "queue.db"
    queue = EventOutbox(path)
    raw = event("hidden", **deepcopy(identity))
    raw["metadata"]["target"] = {"label": "SYNTHETIC_SECRET"}
    raw["screenshot_path"] = "/SYNTHETIC_SECRET"
    original = deepcopy(raw)
    if stage == "enqueue":
        queue.enqueue(raw)
    else:
        insert_raw(path, [("hidden", json.dumps(raw))])
        if stage == "reopen":
            queue = EventOutbox(path)
        elif stage == "retry":
            with sqlite3.connect(path) as conn:
                conn.execute("UPDATE pending_events SET blocked_reason = 'server_validation_rejected', "
                             "retry_after = 0, attempts = 3 WHERE event_id = 'hidden'")
    queue.enqueue(event("work"))
    result = queue.pending()
    assert raw == original
    assert [row["event_id"] for row in result] == ["hidden", "work"]
    hidden = result[0]
    assert hidden["app"] == "Excluded"
    assert hidden["window_title"] == ""
    assert hidden["screenshot_path"] is None
    assert hidden["metadata"]["excluded_by"] == reason
    assert "SYNTHETIC_SECRET" not in repr(hidden)
    with sqlite3.connect(path) as conn:
        payload, attempts = conn.execute(
            "SELECT payload_json, attempts FROM pending_events WHERE event_id = 'hidden'"
        ).fetchone()
        assert json.loads(payload) == hidden
        assert attempts == (3 if stage == "retry" else 0)
    assert queue.still_deliverable(result) == result
    assert queue.defer_rejected([hidden], "server_validation_rejected") == 1
    assert queue.acknowledge_sent([result[1]]) == 1
    assert queue.count() == 1


@pytest.mark.parametrize("mutation", ["replace", "delete", "block"])
def test_late_explicit_queue_rewrite_does_not_send_stale_snapshot(tmp_path, monkeypatch, mutation):
    from collector import outbox as module

    path = tmp_path / "queue.db"
    queue = EventOutbox(path)
    raw = event("hidden", app="Signal.exe", window_title="SYNTHETIC_SECRET")
    insert_raw(path, [("hidden", json.dumps(raw))])
    queue.enqueue(event("work"))
    original = module._protect_explicit_exclusion
    fired = False

    def mutate_after_read(value):
        nonlocal fired
        if value["event_id"] == "hidden" and not fired:
            fired = True
            with sqlite3.connect(path) as writer:
                if mutation == "replace":
                    writer.execute("UPDATE pending_events SET payload_json = ? WHERE event_id = 'hidden'",
                                   (json.dumps(event("hidden", window_title="replacement")),))
                elif mutation == "delete":
                    writer.execute("DELETE FROM pending_events WHERE event_id = 'hidden'")
                else:
                    writer.execute("UPDATE pending_events SET blocked_reason = 'unreadable_local_payload' WHERE event_id = 'hidden'")
        return original(value)

    monkeypatch.setattr(module, "_protect_explicit_exclusion", mutate_after_read)
    assert [row["event_id"] for row in queue.pending()] == ["work"]
    assert fired
    with sqlite3.connect(path) as conn:
        row = conn.execute("SELECT payload_json FROM pending_events WHERE event_id = 'hidden'").fetchone()
    if mutation == "replace":
        assert json.loads(row[0])["window_title"] == "replacement"
        assert queue.pending()[0]["window_title"] == "replacement"
    elif mutation == "delete":
        assert row is None
    else:
        assert row is not None
        assert queue.blocked_count() == 1
        assert "SYNTHETIC_SECRET" in row[0]  # never overwrite a newly blocked envelope


def test_ordinary_late_queue_payload_is_not_rewritten(tmp_path):
    path = tmp_path / "queue.db"
    queue = EventOutbox(path)
    raw = event("ordinary", window_title="Work ticket", metadata={"target": {"label": "Review"}})
    payload = json.dumps(raw, indent=2)
    insert_raw(path, [("ordinary", payload)])
    assert queue.pending() == [raw]
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT payload_json FROM pending_events").fetchone()[0] == payload


def test_explicit_queue_startup_rehardening_spans_multiple_pages(tmp_path):
    path = tmp_path / "queue.db"
    queue = EventOutbox(path)
    insert_raw(path, [(f"hidden-{i}", json.dumps(event(
        f"hidden-{i}", app="Signal.exe", window_title="SYNTHETIC_SECRET")))
        for i in range(600)])
    reopened = EventOutbox(path)
    assert reopened.count() == 600
    with sqlite3.connect(path) as conn:
        payloads = [json.loads(row[0]) for row in conn.execute(
            "SELECT payload_json FROM pending_events")]
    assert len(payloads) == 600
    assert all(row["app"] == "Excluded" for row in payloads)
    assert all("SYNTHETIC_SECRET" not in repr(row) for row in payloads)
