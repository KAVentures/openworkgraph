"""Interval screen captures are deleted with the focus span that lists them.

Full screen capture keeps taking captures while a focus span stays open. Only
the first is the span's ``screenshot_path``; the rest are named only in
``metadata.screen_capture.capture_ids``. Range deletion, session deletion,
retention expiry and the never-record discard must all remove them.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from server import capture_exclusions, evidence_delete

ROOT = Path(__file__).resolve().parents[1]

PRELUDE = r'''
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from server.db import DATA_DIR, init_db, insert_events

SHOTS = DATA_DIR / "screenshots"
SHOTS.mkdir(parents=True, exist_ok=True)

def capture_set(capture_id):
    files = [SHOTS / f"{capture_id}-m1.jpg", SHOTS / f"{capture_id}-m2.jpg",
             SHOTS / f"{capture_id}.txt", SHOTS / f"{capture_id}.json"]
    for path in files:
        path.write_text("screen", encoding="utf-8")
    return files

def span(event_id, observed_at, session, ids):
    return {"event_id": event_id, "observed_at": observed_at, "device_id": "d", "session_id": session,
            "source": "desktop", "app": "Editor", "window_title": "Plan", "event_type": "focus_span",
            "duration_seconds": 60, "screenshot_path": str(SHOTS / f"{ids[0]}-m1.jpg"),
            "metadata": {"screen_capture": {"mode": "full", "capture_id": ids[0], "capture_count": len(ids),
                                            "capture_ids": ids, "stored": "local_only"}}}

def remaining(files):
    return [path.name for path in files if path.exists()]

init_db()
deleted = {c: capture_set(c) for c in ("a1", "a2", "a3")}
kept = {c: capture_set(c) for c in ("k1", "k2")}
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


def test_range_deletion_removes_every_interval_capture(tmp_path):
    _run(r'''
from server.evidence_delete import delete_database_range, remove_local_screenshots
insert_events([span("in", "2026-09-23T08:05:00+00:00", "r", ["a1", "a2", "a3"]),
               span("out", "2026-09-23T09:05:00+00:00", "r", ["k1", "k2"])])
result = delete_database_range("2026-09-23T08:00:00+00:00", "2026-09-23T08:30:00+00:00")
assert result["deleted_events"] == 1
assert remove_local_screenshots(result["screenshot_paths"]) == 6
assert [remaining(f) for f in deleted.values()] == [[], [], []]
assert all(len(remaining(f)) == 4 for f in kept.values())
''', tmp_path)


def test_session_deletion_removes_every_interval_capture(tmp_path):
    _run(r'''
from server.history_retention import delete_sessions
insert_events([span("in", "2026-09-23T08:05:00+00:00", "gone", ["a1", "a2", "a3"]),
               span("out", "2026-09-23T08:06:00+00:00", "stays", ["k1", "k2"])])
delete_sessions("human", ["gone"], reason="user_deleted_session")
assert [remaining(f) for f in deleted.values()] == [[], [], []]
assert all(len(remaining(f)) == 4 for f in kept.values())
''', tmp_path)


def test_retention_expiry_removes_every_interval_capture(tmp_path):
    _run(r'''
from server.history_retention import _cleanup_expired_rows
now = datetime.now(timezone.utc)
insert_events([span("old", (now - timedelta(days=40)).isoformat(), "s", ["a1", "a2", "a3"]),
               span("new", (now - timedelta(days=1)).isoformat(), "s", ["k1", "k2"])])
cutoff = now - timedelta(days=30)
_cleanup_expired_rows({"human": cutoff, "agent": cutoff})
assert [remaining(f) for f in deleted.values()] == [[], [], []]
assert all(len(remaining(f)) == 4 for f in kept.values())
''', tmp_path)


def test_never_record_discard_removes_interval_captures(tmp_path, monkeypatch):
    monkeypatch.setattr(evidence_delete, "DATA_DIR", tmp_path)
    shots = tmp_path / "screenshots"
    shots.mkdir()
    files = {}
    for capture_id in ("c1", "c2"):
        files[capture_id] = [shots / f"{capture_id}-m1.jpg", shots / f"{capture_id}.txt"]
        for path in files[capture_id]:
            path.write_text("x")
    event = {"app": "Signal", "window_title": "Chat", "source": "desktop",
             "screenshot_path": str(shots / "c1-m1.jpg"),
             "metadata": {"screen_capture": {"capture_ids": ["c1", "c2"]}}}
    out = capture_exclusions.apply_to_desktop_event(event, {"excluded_apps": ["Signal"]})
    assert out["app"] == "Excluded"
    assert not any(path.exists() for paths in files.values() for path in paths)


def test_capture_ids_never_reach_files_outside_the_capture_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(evidence_delete, "DATA_DIR", tmp_path)
    (tmp_path / "screenshots").mkdir()
    config = tmp_path / "config.json"
    config.write_text("{}")
    legacy = tmp_path / "legacy.jpg"
    legacy.write_text("x")
    metadata = {"screen_capture": {"capture_ids": ["config", "../config", "/etc/passwd", 7, "a" * 80]}}
    paths = evidence_delete.event_capture_paths(str(legacy), metadata)
    assert paths == [str(legacy), str(tmp_path / "screenshots" / "config-m1.jpg")]
    evidence_delete.remove_local_screenshots(paths)
    assert config.exists() and not legacy.exists()
    # Metadata stored as JSON text, as the deletion paths read it, works the same.
    assert evidence_delete.event_capture_paths(None, '{"screen_capture": {"capture_ids": ["x1"]}}') == [
        str(tmp_path / "screenshots" / "x1-m1.jpg")]
    assert evidence_delete.event_capture_paths(None, "not json") == []
