"""A damaged recorder queue file must not stop capture at every start.

The queue is moved aside, every row SQLite can still read is copied into a
fresh queue, and the damaged copy is deleted so no queued evidence escapes
deletion requests or retention.
"""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

import pytest

from collector.outbox import EventOutbox


def _event(index: int) -> dict:
    return {"event_id": f"evt_{index:04d}", "observed_at": "2026-03-01T09:00:00+00:00",
            "duration_seconds": 1, "app": "Editor", "title": f"Draft {index} " + "x" * 300}


def _filled(path: Path, count: int) -> None:
    outbox = EventOutbox(path)
    for index in range(count):
        outbox.enqueue(_event(index))
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    conn.close()


def _siblings(path: Path) -> list[str]:
    return sorted(p.name for p in path.parent.iterdir() if p.name.startswith(path.name + ".damaged"))


def test_a_file_that_is_not_a_database_is_replaced_with_an_empty_queue(tmp_path):
    path = tmp_path / "collector_outbox.db"
    path.write_bytes(b"this is not an SQLite file " * 200)
    outbox = EventOutbox(path)
    assert outbox.recovered == 0
    outbox.enqueue(_event(1))
    assert [event["event_id"] for event in outbox.pending()] == ["evt_0001"]
    assert _siblings(path) == []


def _readable_by_lookup(path: Path, last: int) -> set[str]:
    readable = set()
    conn = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
    for rowid in range(1, last + 1):
        try:
            row = conn.execute("SELECT event_id FROM pending_events WHERE rowid = ?", (rowid,)).fetchone()
        except sqlite3.DatabaseError:
            continue
        if row:
            readable.add(row[0])
    conn.close()
    return readable


def test_every_readable_row_survives_damaged_pages_and_unreadable_ones_stay_blocked(tmp_path):
    path = tmp_path / "collector_outbox.db"
    _filled(path, 400)
    conn = sqlite3.connect(path)
    conn.execute("UPDATE pending_events SET payload_json = '{not json' WHERE event_id = 'evt_0399'")
    conn.commit()
    conn.close()
    data = bytearray(path.read_bytes())
    data[40960:60000] = b"\xab" * (60000 - 40960)  # a few pages in the middle of the file
    path.write_bytes(bytes(data))
    with pytest.raises(sqlite3.DatabaseError, match="malformed"):
        sqlite3.connect(path).execute("PRAGMA quick_check").fetchall()
    copy = tmp_path / "oracle.db"
    copy.write_bytes(bytes(data))
    readable = _readable_by_lookup(copy, 400)
    assert 300 < len(readable) < 400 and "evt_0399" in readable

    outbox = EventOutbox(path)
    assert outbox.recovered == len(readable)
    assert sqlite3.connect(path).execute("PRAGMA quick_check").fetchone()[0] == "ok"
    assert outbox.status_counts() == {"total": len(readable), "deliverable": len(readable) - 1, "blocked": 1}
    delivered = {event["event_id"] for event in outbox.pending(limit=500)}
    assert delivered == readable - {"evt_0399"}
    assert _siblings(path) == []


def test_busy_and_locked_queues_are_never_treated_as_damaged(tmp_path, monkeypatch):
    path = tmp_path / "collector_outbox.db"
    _filled(path, 3)

    def impatient(self):
        conn = sqlite3.connect(self.path, timeout=0.1)
        conn.row_factory = sqlite3.Row
        return conn

    holder = sqlite3.connect(path, isolation_level=None)
    holder.execute("BEGIN EXCLUSIVE")
    try:
        with monkeypatch.context() as patch:
            patch.setattr(EventOutbox, "_connect", impatient)
            with pytest.raises(sqlite3.OperationalError, match="locked"):
                EventOutbox(path)
    finally:
        holder.execute("ROLLBACK")
        holder.close()
    assert [event["event_id"] for event in EventOutbox(path).pending()] == ["evt_0000", "evt_0001", "evt_0002"]
    assert _siblings(path) == []


def test_two_processes_opening_a_damaged_queue_together_both_start(tmp_path):
    path = tmp_path / "collector_outbox.db"
    path.write_bytes(b"\x00garbage" * 500)
    results: list[object] = []

    def open_queue():
        try:
            results.append(EventOutbox(path))
        except Exception as exc:  # pragma: no cover - reported below
            results.append(exc)

    threads = [threading.Thread(target=open_queue) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert all(isinstance(item, EventOutbox) for item in results), results
    EventOutbox(path).enqueue(_event(7))
    assert [event["event_id"] for event in EventOutbox(path).pending()] == ["evt_0007"]
    assert _siblings(path) == []


@pytest.mark.skipif(not Path("/proc/self/fd").is_dir(), reason="needs /proc to see open handles")
def test_recovery_works_where_an_open_file_cannot_be_moved(tmp_path, monkeypatch):
    # Windows refuses to move a file while any handle to it is open, including
    # the connection of the startup pass that just found the damage.
    import os

    import collector.outbox as outbox_module

    real_replace = os.replace

    def windows_like_replace(src, dst):
        target = os.path.realpath(src)
        for fd in os.listdir("/proc/self/fd"):
            try:
                if os.path.realpath(os.readlink(f"/proc/self/fd/{fd}")) == target:
                    raise PermissionError(13, "The process cannot access the file", str(src))
            except OSError as exc:
                if isinstance(exc, PermissionError):
                    raise
        return real_replace(src, dst)

    monkeypatch.setattr(outbox_module.os, "replace", windows_like_replace)
    path = tmp_path / "collector_outbox.db"
    _filled(path, 400)
    data = bytearray(path.read_bytes())
    data[40960:60000] = b"\xab" * (60000 - 40960)
    path.write_bytes(bytes(data))
    outbox = EventOutbox(path)
    assert outbox.recovered and outbox.recovered > 300
    assert _siblings(path) == []


def test_recovery_keeps_queue_age_retry_state_and_invalid_key_blocked(tmp_path):
    import time

    path = tmp_path / "collector_outbox.db"
    _filled(path, 400)
    queued_at = "2024-01-02 03:04:05"
    retry_after = int(time.time()) + 240
    conn = sqlite3.connect(path)
    try:
        conn.execute(
            "UPDATE pending_events SET created_at=?, payload_json='{bad json', "
            "blocked_reason='unreadable_local_payload' WHERE event_id='evt_0399'",
            (queued_at,),
        )
        conn.execute(
            "UPDATE pending_events SET created_at=?, attempts=3, last_error='validation rejected', "
            "blocked_reason='server_validation_rejected',retry_after=? WHERE event_id='evt_0398'",
            (queued_at, retry_after),
        )
        conn.execute("UPDATE pending_events SET event_id=CAST(event_id AS BLOB) WHERE event_id='evt_0397'")
        conn.commit()
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        conn.close()
    data = bytearray(path.read_bytes())
    data[40960:60000] = b"\xab" * (60000 - 40960)
    path.write_bytes(bytes(data))

    outbox = EventOutbox(path)
    conn = sqlite3.connect(path)
    try:
        rows = conn.execute(
            "SELECT event_id,created_at,attempts,last_error,blocked_reason,retry_after "
            "FROM pending_events WHERE event_id IN ('evt_0398','evt_0399') ORDER BY event_id"
        ).fetchall()
        assert rows == [
            ("evt_0398", queued_at, 3, "validation rejected", "server_validation_rejected", retry_after),
            ("evt_0399", queued_at, 0, None, "unreadable_local_payload", None),
        ]
        row = conn.execute("SELECT blocked_reason FROM pending_events WHERE event_id=?", (b"evt_0397",)).fetchone()
        assert row == ("unreadable_local_payload",)
    finally:
        conn.close()
    deliverable = {event["event_id"] for event in outbox.pending(limit=500)}
    assert deliverable.isdisjoint({"evt_0397", "evt_0398", "evt_0399"})
    assert _siblings(path) == []


def test_recovery_of_legacy_queue_without_retry_columns_preserves_age(tmp_path):
    import json

    path = tmp_path / "collector_outbox.db"
    queued_at = "2024-01-02 03:04:05"
    conn = sqlite3.connect(path)
    try:
        conn.execute("""CREATE TABLE pending_events (
            event_id TEXT PRIMARY KEY, payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            attempts INTEGER NOT NULL DEFAULT 0, last_error TEXT)""")
        conn.executemany("INSERT INTO pending_events(event_id,payload_json,created_at) VALUES (?,?,?)",
                         [(f"evt_{index:04d}", json.dumps(_event(index)), queued_at) for index in range(400)])
        conn.commit()
    finally:
        conn.close()
    data = bytearray(path.read_bytes())
    data[40960:60000] = b"\xab" * (60000 - 40960)
    path.write_bytes(bytes(data))

    outbox = EventOutbox(path)
    assert outbox.recovered and outbox.recovered > 300
    conn = sqlite3.connect(path)
    try:
        assert conn.execute("SELECT DISTINCT created_at FROM pending_events").fetchall() == [(queued_at,)]
        assert conn.execute("SELECT COUNT(*) FROM pending_events WHERE blocked_reason IS NOT NULL").fetchone()[0] == 0
    finally:
        conn.close()
    assert _siblings(path) == []
