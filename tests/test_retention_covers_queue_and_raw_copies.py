"""History retention reaches the recorder's queue and raw JSONL copies on its own.

Both can hold observations the local database never received: rejected or
blocked queue rows, rows still waiting for delivery, and raw lines whose
database row is gone already. Retention used to clean them only alongside
expired database rows, so these copies outlived the person's retention.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PRELUDE = r'''
import json, sqlite3
from datetime import datetime, timedelta, timezone
from collector.outbox import EventOutbox
from server.db import DATA_DIR, init_db
from server.history_retention import cleanup_expired_history
from shared.history_policy import initialize_policy, update_retention

init_db(); initialize_policy(has_existing_evidence=False)
now = datetime.now(timezone.utc)

def event(event_id, days_ago, agent=False):
    value = {"event_id": event_id, "observed_at": (now - timedelta(days=days_ago)).isoformat(),
             "device_id": "d", "session_id": "s", "app": "Mail", "event_type": "focus_span",
             "duration_seconds": 5, "window_title": "Private title " + event_id, "metadata": {}}
    if agent:
        value["source"] = "agent"
    return value

outbox = EventOutbox(DATA_DIR / "collector_outbox.db")

def queued():
    with sqlite3.connect(DATA_DIR / "collector_outbox.db") as conn:
        return sorted(row[0] for row in conn.execute("SELECT event_id FROM pending_events"))
'''


def _run(tmp_path: Path, code: str) -> None:
    env = {**os.environ,
           "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"),
           "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth"),
           "WORKFLOW_OBSERVER_CONFIG": str(tmp_path / "config.json"),
           "PYTHONPATH": str(ROOT)}
    result = subprocess.run([sys.executable, "-c", PRELUDE + code], cwd=ROOT, env=env,
                            text=True, capture_output=True, timeout=120)
    assert result.returncode == 0, result.stdout + "\n" + result.stderr


def test_expired_queue_rows_go_even_when_they_never_reached_the_database(tmp_path):
    _run(tmp_path, r'''
outbox.enqueue(event("old-undelivered", 30))
outbox.enqueue(event("old-rejected", 30))
outbox.defer_rejected([event("old-rejected", 30)], "server_validation_rejected")
outbox.enqueue(event("fresh", 0))
outbox.enqueue(event("old-agent", 30, agent=True))
update_retention(human_mode="days", human_days=7, agent_mode="forever", agent_days=None,
                 onboarding_complete=True)
result = cleanup_expired_history()
assert queued() == ["fresh", "old-agent"], queued()
assert result["cleanups"] == [{"kind": "mixed", "reason": "retention_expired",
                               "jsonl_events_removed": 0, "collector_outbox_events_removed": 2}], result
assert cleanup_expired_history()["cleanups"] == []
''')


def test_unreadable_queue_rows_expire_by_queue_time_only_when_both_kinds_expire(tmp_path):
    _run(tmp_path, r'''
broken = event("unreadable", 0)
broken.pop("observed_at")
outbox.enqueue(broken)
outbox.enqueue(event("fresh", 0))
with sqlite3.connect(DATA_DIR / "collector_outbox.db") as conn:
    assert conn.execute("SELECT blocked_reason FROM pending_events WHERE event_id='unreadable'").fetchone()[0]
    conn.execute("UPDATE pending_events SET created_at='2000-01-01 00:00:00' WHERE event_id='unreadable'")
# Its kind is unknown, so one kind kept forever keeps it.
update_retention(human_mode="days", human_days=7, agent_mode="forever", agent_days=None,
                 onboarding_complete=True)
cleanup_expired_history()
assert queued() == ["fresh", "unreadable"], queued()
update_retention(human_mode="days", human_days=7, agent_mode="days", agent_days=30,
                 onboarding_complete=True)
cleanup_expired_history()
assert queued() == ["fresh"], queued()
''')


def test_expired_raw_lines_go_without_matching_database_rows(tmp_path):
    _run(tmp_path, r'''
garbage = b"\xff not json\n"
current = DATA_DIR / "events.jsonl"
rotated = DATA_DIR / "events.jsonl.1"
rotated.write_bytes((json.dumps(event("rotated-old", 30)) + "\n").encode() + garbage)
current.write_bytes((json.dumps(event("old", 30)) + "\n" + json.dumps(event("fresh", 0)) + "\n").encode())
update_retention(human_mode="days", human_days=7, agent_mode="days", agent_days=7,
                 onboarding_complete=True)
result = cleanup_expired_history()
assert result["cleanups"][0]["jsonl_events_removed"] == 2, result
assert rotated.read_bytes() == garbage
assert [json.loads(line)["event_id"] for line in current.read_text().splitlines()] == ["fresh"]
# Nothing left to expire: the files are not rewritten again.
before = (current.stat().st_ino, rotated.stat().st_ino)
assert cleanup_expired_history()["cleanups"] == []
assert (current.stat().st_ino, rotated.stat().st_ino) == before
''')


def test_recovered_unreadable_row_keeps_its_original_retention_age(tmp_path):
    """The outbox salvage must not restart the retention clock."""
    import sqlite3
    from datetime import datetime, timezone

    from collector.outbox import EventOutbox

    path = tmp_path / "collector_outbox.db"
    outbox = EventOutbox(path)
    for index in range(400):
        outbox.enqueue({"event_id": f"evt_{index:04d}", "observed_at": "2026-03-01T09:00:00+00:00",
                        "duration_seconds": 1, "app": "Editor", "title": f"Draft {index} " + "x" * 300})
    conn = sqlite3.connect(path)
    try:
        conn.execute("UPDATE pending_events SET payload_json='{bad json', "
                     "created_at='2024-01-02 03:04:05', blocked_reason='unreadable_local_payload' "
                     "WHERE event_id='evt_0399'")
        conn.commit()
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        conn.close()
    data = bytearray(path.read_bytes())
    data[40960:60000] = b"\xab" * (60000 - 40960)
    path.write_bytes(bytes(data))

    outbox = EventOutbox(path)
    cutoff = datetime(2026, 1, 1, tzinfo=timezone.utc)
    def retained():
        conn = sqlite3.connect(path)
        try:
            return conn.execute("SELECT COUNT(*) FROM pending_events WHERE event_id='evt_0399'").fetchone()[0]
        finally:
            conn.close()

    assert outbox.recovered and retained() == 1
    assert outbox.prune_expired({"human": cutoff}) == 0
    assert retained() == 1
    assert outbox.prune_expired({"human": cutoff, "agent": cutoff}) == 1
    assert retained() == 0
