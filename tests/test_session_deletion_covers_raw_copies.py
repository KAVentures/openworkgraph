"""Session deletion and "Don't keep after session" reach every raw local copy.

Session deletion rewrote ``events.jsonl`` without the recorder's
append/rotation lock, so a line the recorder appended (or a rotation it did)
during the rewrite could be lost or leave a deleted session's lines behind.
Startup cleanup for "Don't keep after session" also reached only sessions
the database knew, so queue rows and raw lines from a recorder run that
never delivered (for example after a crash) stayed forever.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PRELUDE = r'''
import json, os, sqlite3, threading
from pathlib import Path
from datetime import datetime, timedelta, timezone
from collector.outbox import EventOutbox
from server.db import DATA_DIR, init_db
from server import history_retention
from server.history_retention import cleanup_expired_history, delete_sessions
from shared.evidence_deletion import local_evidence_write_lock
from shared.history_policy import initialize_policy, update_retention

init_db(); initialize_policy(has_existing_evidence=False)
now = datetime.now(timezone.utc)
current = DATA_DIR / "events.jsonl"
rotated = DATA_DIR / "events.jsonl.1"

def event(event_id, session_id, minutes_ago=0, agent=False):
    value = {"event_id": event_id, "observed_at": (now - timedelta(minutes=minutes_ago)).isoformat(),
             "device_id": "d", "session_id": session_id, "app": "Mail", "event_type": "focus_span",
             "duration_seconds": 5, "window_title": "Private title " + event_id, "metadata": {}}
    if agent:
        value["source"] = "agent"
    return value

def line(value):
    return (json.dumps(value) + "\n").encode()

def ids(path):
    return [json.loads(raw)["event_id"] for raw in path.read_bytes().splitlines() if raw.startswith(b"{")]

outbox = EventOutbox(DATA_DIR / "collector_outbox.db")

def queued():
    with sqlite3.connect(DATA_DIR / "collector_outbox.db") as conn:
        return sorted(row[0] for row in conn.execute("SELECT event_id FROM pending_events"))

def race_recorder_with_rewrite(recorder):
    """Run ``recorder`` the moment a rewrite is about to replace events.jsonl.

    The recorder takes the append/rotation lock, as collector.main does. A
    rewrite holding that lock makes it wait; one that does not lets it run
    to completion before the stale copy is moved over the live file.
    """
    real_replace = os.replace
    fired = []

    def replace(src, dst, *args, **kwargs):
        if not fired and Path(dst) == current and Path(src) != current:
            fired.append(True)
            def locked():
                with local_evidence_write_lock(DATA_DIR):
                    recorder()
            worker = threading.Thread(target=locked)
            worker.start()
            worker.join(0.5)  # finishes now only if the rewrite holds no lock
            fired.append(worker)
        return real_replace(src, dst, *args, **kwargs)

    os.replace = replace
    return fired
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


def test_session_rewrite_keeps_a_line_the_recorder_appends_meanwhile(tmp_path):
    _run(tmp_path, r'''
from collector import main as recorder
current.write_bytes(line(event("gone-1", "gone")) + line(event("kept-1", "live")))
fired = race_recorder_with_rewrite(lambda: recorder.append_local(event("appended", "live")))
result = delete_sessions("human", ["gone"], reason="user_deleted")
fired[1].join(10)
assert not fired[1].is_alive()
assert ids(current) == ["kept-1", "appended"], ids(current)
assert result["jsonl_events_removed"] == 1, result
''')


def test_session_rewrite_reaches_lines_the_recorder_rotates_meanwhile(tmp_path):
    _run(tmp_path, r'''
from collector import main as recorder
current.write_bytes(line(event("gone-1", "gone")) + line(event("kept-1", "live")))

def rotate_and_append():
    recorder.MAX_JSONL_BYTES = 1  # force the next append to rotate
    recorder.append_local(event("appended", "live"))

fired = race_recorder_with_rewrite(rotate_and_append)
delete_sessions("human", ["gone"], reason="user_deleted")
fired[1].join(10)
assert not fired[1].is_alive()
everything = ids(rotated) + ids(current)
assert "gone-1" not in everything, everything
assert sorted(everything) == ["appended", "kept-1"], everything
''')


def test_session_rewrite_keeps_unreadable_bytes_exactly_and_prunes_the_queue(tmp_path):
    _run(tmp_path, r'''
garbage = b"\xff\xfe not json \x80\n"
current.write_bytes(line(event("gone-1", "gone")) + garbage + line(event("kept-1", "live")))
outbox.enqueue(event("gone-queued", "gone"))
outbox.enqueue(event("kept-queued", "live"))
result = delete_sessions("human", ["gone"], reason="user_deleted")
assert current.read_bytes() == garbage + line(event("kept-1", "live"))
assert queued() == ["kept-queued"], queued()
assert result["collector_outbox_events_removed"] == 1, result
''')


def test_ephemeral_startup_removes_copies_of_sessions_the_database_never_saw(tmp_path):
    _run(tmp_path, r'''
update_retention(human_mode="ephemeral", human_days=None, agent_mode="forever", agent_days=None,
                 onboarding_complete=True)
garbage = b"\xff not json\n"
rotated.write_bytes(line(event("crashed-rotated", "crashed", 90)) + garbage)
current.write_bytes(line(event("crashed-1", "crashed", 60)) + line(event("agent-old", "agent-run", 60, agent=True))
                    + line(event("recent", "next", -1)))
outbox.enqueue(event("crashed-queued", "crashed", 60))
outbox.enqueue(event("agent-queued", "agent-run", 60, agent=True))
outbox.enqueue(event("recent-queued", "next", -1))
result = cleanup_expired_history(startup=True)
# Older than this server's start and of a kind kept only for the session:
# no database row is needed. Agent history (kept forever) and observations
# from after startup stay; unreadable bytes stay as they are.
assert queued() == ["agent-queued", "recent-queued"], queued()
assert rotated.read_bytes() == garbage
assert ids(current) == ["agent-old", "recent"], ids(current)
orphan = [item for item in result["cleanups"] if item.get("reason") == "ephemeral_startup"]
assert orphan == [{"kind": "human", "reason": "ephemeral_startup", "jsonl_events_removed": 2,
                   "collector_outbox_events_removed": 1}], result
''')


def test_ephemeral_startup_leaves_copies_alone_while_a_recorder_is_running(tmp_path):
    _run(tmp_path, r'''
from collector.instance_lock import CollectorLock
update_retention(human_mode="ephemeral", human_days=None, agent_mode="forever", agent_days=None,
                 onboarding_complete=True)
current.write_bytes(line(event("running-1", "running", 60)))
outbox.enqueue(event("running-queued", "running", 60))
recorder_lock = CollectorLock(DATA_DIR)
assert recorder_lock.acquire()
try:
    # Its session is unknown to a freshly started server, so nothing from
    # the queue or raw files can be told apart from the live session.
    cleanup_expired_history(startup=True)
    assert queued() == ["running-queued"], queued()
    assert ids(current) == ["running-1"], ids(current)
finally:
    recorder_lock.release()
cleanup_expired_history(startup=True)
assert queued() == [] and ids(current) == []
''')


def test_ephemeral_startup_never_touches_the_reported_recorder_session(tmp_path):
    _run(tmp_path, r'''
update_retention(human_mode="ephemeral", human_days=None, agent_mode="forever", agent_days=None,
                 onboarding_complete=True)
current.write_bytes(line(event("live-1", "live", 60)) + line(event("old-1", "old", 60)))
outbox.enqueue(event("live-queued", "live", 60))
outbox.enqueue(event("old-queued", "old", 60))
history_retention._current_recorder_session = lambda: "live"
cleanup_expired_history(startup=True)
assert queued() == ["live-queued"], queued()
assert ids(current) == ["live-1"], ids(current)
''')
