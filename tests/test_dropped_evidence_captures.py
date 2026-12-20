"""Evidence that is dropped before it reaches the database takes its captures with it.

Full screen capture writes images, recognized text and a manifest while a span
is still open. If the user deletes a range first, the span is dropped (or
clipped) by the capture worker, and evidence still queued for delivery is pruned
from the outbox. None of those captures may stay on disk.
"""
from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from shared import capture_files

ROOT = Path(__file__).resolve().parents[1]

PRELUDE = r'''
import json
from pathlib import Path
DATA = Path(__import__("os").environ["WORKFLOW_OBSERVER_DATA"])
SHOTS = DATA / "screenshots"
SHOTS.mkdir(parents=True, exist_ok=True)

def capture_set(capture_id, captured_at=None):
    files = [SHOTS / f"{capture_id}-m1.jpg", SHOTS / f"{capture_id}-m2.jpg", SHOTS / f"{capture_id}.txt"]
    for path in files:
        path.write_text("screen", encoding="utf-8")
    manifest = SHOTS / f"{capture_id}.json"
    manifest.write_text(json.dumps({"event_id": capture_id, "captured_at": captured_at}), encoding="utf-8")
    return files + [manifest]

def span(event_id, observed_at, ids, duration=60, session="run"):
    return {"event_id": event_id, "observed_at": observed_at, "device_id": "d", "session_id": session,
            "source": "desktop", "app": "Editor", "window_title": "Plan", "event_type": "focus_span",
            "duration_seconds": duration, "screenshot_path": str(SHOTS / f"{ids[0]}-m1.jpg"),
            "metadata": {"screen_capture": {"mode": "full", "capture_id": ids[0], "capture_count": len(ids),
                                            "capture_ids": ids, "stored": "local_only"}}}

def remaining(files):
    return [path.name for path in files if path.exists()]
'''


def _run(code: str, tmp_path: Path) -> None:
    env = os.environ.copy()
    env.update({
        "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"),
        "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth"),
        "WORKFLOW_OBSERVER_CONFIG": str(tmp_path / "config.json"),
        "PYTHONPATH": str(ROOT),
    })
    result = subprocess.run([sys.executable, "-c", PRELUDE + code], cwd=ROOT, env=env,
                            text=True, capture_output=True, timeout=180)
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"


def test_range_deletion_removes_captures_of_evidence_still_queued(tmp_path):
    _run(r'''
from collector.outbox import EventOutbox
from server.db import init_db
from server.evidence_delete_routes import delete_evidence_range
init_db()
inside = {c: capture_set(c) for c in ("q1", "q2")}
outside = capture_set("k1")
outbox = EventOutbox(DATA / "collector_outbox.db")
outbox.enqueue(span("queued-in", "2026-09-23T08:05:00+00:00", ["q1", "q2"]))
outbox.enqueue(span("queued-out", "2026-09-23T09:05:00+00:00", ["k1"]))
result = delete_evidence_range("2026-09-23T08:00:00+00:00", "2026-09-23T08:30:00+00:00")
assert result["collector_outbox_events_removed"] == 1, result
assert result["screenshots_removed"] == 4, result
assert [remaining(f) for f in inside.values()] == [[], []]
assert len(remaining(outside)) == 4
''', tmp_path)


def test_session_deletion_removes_captures_of_evidence_still_queued(tmp_path):
    _run(r'''
from collector.outbox import EventOutbox
from server.db import init_db
from server.history_retention import delete_sessions
init_db()
gone, kept = capture_set("g1"), capture_set("k1")
outbox = EventOutbox(DATA / "collector_outbox.db")
outbox.enqueue(span("queued-gone", "2026-09-23T08:05:00+00:00", ["g1"], session="gone"))
outbox.enqueue(span("queued-kept", "2026-09-23T08:06:00+00:00", ["k1"], session="stays"))
delete_sessions("human", ["gone"], reason="user_deleted_session")
assert remaining(gone) == [] and len(remaining(kept)) == 4
''', tmp_path)


def test_capture_worker_removes_captures_of_a_span_inside_a_deleted_range(tmp_path):
    _run(r'''
from shared.evidence_deletion import add_tombstone
from collector import secure_worker
add_tombstone("2026-09-23T08:00:00+00:00", "2026-09-23T08:30:00+00:00")
files = {c: capture_set(c) for c in ("s1", "s2")}
assert secure_worker.prepare_recordable_event(span("in", "2026-09-23T08:05:00+00:00", ["s1", "s2"])) is None
assert [remaining(f) for f in files.values()] == [[], []]
''', tmp_path)


def test_capture_worker_drops_captures_after_a_clipped_span_ends(tmp_path):
    _run(r'''
from shared.evidence_deletion import add_tombstone
from collector import secure_worker
add_tombstone("2026-09-23T08:10:00+00:00", "2026-09-23T08:30:00+00:00")
before = capture_set("b1", "2026-09-23T08:05:00+00:00")
during = capture_set("d1", "2026-09-23T08:12:00+00:00")
event = span("crossing", "2026-09-23T08:05:00+00:00", ["b1", "d1"], duration=600)
prepared = secure_worker.prepare_recordable_event(event)
assert prepared["duration_seconds"] == 300
capture = prepared["metadata"]["screen_capture"]
assert capture["capture_ids"] == ["b1"] and capture["capture_count"] == 1, capture
assert prepared["screenshot_path"] == event["screenshot_path"]
assert remaining(during) == [] and len(remaining(before)) == 4
# Spans with nothing to drop pass through untouched.
plain = span("after", "2026-09-23T09:00:00+00:00", ["b1"])
assert secure_worker.prepare_recordable_event(plain) == plain and len(remaining(before)) == 4
''', tmp_path)


def test_captured_at_prefers_the_manifest_and_falls_back_to_the_image(tmp_path):
    (tmp_path / "m1.json").write_text('{"captured_at": "2026-09-23T08:12:00+00:00"}')
    assert capture_files.captured_at(tmp_path, "m1") == datetime(2026, 9, 23, 8, 12, tzinfo=timezone.utc)
    image = tmp_path / "i1-m1.jpg"
    image.write_text("x")
    stamp = (datetime.now(timezone.utc) - timedelta(hours=3)).timestamp()
    os.utime(image, (stamp, stamp))
    assert abs(capture_files.captured_at(tmp_path, "i1").timestamp() - stamp) < 1
    assert capture_files.captured_at(tmp_path, "missing") is None
    assert capture_files.captured_at(tmp_path, "../escape") is None
