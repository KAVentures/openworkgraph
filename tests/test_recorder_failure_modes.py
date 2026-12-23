"""Recorder failure modes: a full disk or unreadable store must not stop capture
or silently lose evidence, and must be reported in capture health."""
from __future__ import annotations

import errno
import json
import os
import sqlite3
from datetime import datetime as real_datetime, timedelta
from pathlib import Path

import collector.main as cm
import test_capture_correctness_v098 as harness
from collector import screen_capture
from collector.identity import load_or_create_identity
from test_capture_correctness_v098 import T0, drive, spans
from test_full_screen_capture import _Grabber


def _disk_full():
    return OSError(errno.ENOSPC, "No space left on device")


def _fail_manifest_writes(monkeypatch, directory: Path) -> None:
    real = Path.write_text

    def write_text(self, *args, **kwargs):
        if self.parent == directory and self.suffix in {".json", ".txt"}:
            raise _disk_full()
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", write_text)


# --- full screen capture on a full disk ------------------------------------------------------

def test_full_disk_while_writing_the_manifest_leaves_no_untracked_images(tmp_path, monkeypatch):
    _fail_manifest_writes(monkeypatch, tmp_path)
    assert screen_capture.capture_all_monitors("cap-full", tmp_path, grabber=_Grabber([(8, 8), (8, 8)])) is None
    # Images without a manifest are referenced by no event: deletion could never find them.
    assert list(tmp_path.iterdir()) == []


def test_full_disk_on_a_later_monitor_removes_the_earlier_images(tmp_path, monkeypatch):
    from PIL import Image

    real_save = Image.Image.save
    calls = {"n": 0}

    def save(self, *args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 2:
            raise _disk_full()
        return real_save(self, *args, **kwargs)

    monkeypatch.setattr(Image.Image, "save", save)
    assert screen_capture.capture_all_monitors("cap-half", tmp_path, grabber=_Grabber([(8, 8), (8, 8)])) is None
    assert list(tmp_path.iterdir()) == []


def test_recorder_keeps_running_and_reports_screen_capture_failures(tmp_path, monkeypatch):
    shots = tmp_path / "shots"
    shots.mkdir(parents=True)
    monkeypatch.setattr(cm, "S_SCREEN", shots)
    import mss

    monkeypatch.setattr(mss, "mss", lambda: _Grabber([(8, 8)]))
    _fail_manifest_writes(monkeypatch, shots)
    world = lambda t: ("Code", "a.py" if t < 30 else "b.py", 0.0, False)
    events, heartbeats = drive(tmp_path, monkeypatch, world, end=120,
                               config={"screen_capture_mode": "full", "change_detection": "application_and_title"})
    # Focus evidence is still recorded for the whole run, through shutdown.
    focus = spans(events, "focus_span")
    assert [e["window_title"] for e in focus] == ["a.py", "b.py"]
    assert focus[-1]["metadata"]["focus_boundary"] == "shutdown"
    assert all(e["screenshot_path"] is None for e in focus)
    assert heartbeats[-1]["activity"]["capture_health"]["screen_capture_failures"] >= 2
    health = spans(events, "capture_health")
    assert health and health[0]["metadata"]["capture_health"]["screen_capture_failures"] >= 1
    assert list(shots.iterdir()) == []


def test_screenshots_that_work_are_not_reported_as_failures(tmp_path, monkeypatch):
    shots = tmp_path / "shots"
    shots.mkdir(parents=True)
    monkeypatch.setattr(cm, "S_SCREEN", shots)
    import mss

    monkeypatch.setattr(mss, "mss", lambda: _Grabber([(8, 8)]))
    events, heartbeats = drive(tmp_path, monkeypatch, lambda t: ("Code", "a.py", 0.0, False), end=60,
                               config={"screen_capture_mode": "full"})
    assert heartbeats[-1]["activity"]["capture_health"]["screen_capture_failures"] == 0
    assert not spans(events, "capture_health")


# --- unreadable delivery queue ---------------------------------------------------------------

def test_unreadable_queue_status_does_not_stop_the_recorder(tmp_path, monkeypatch):
    def unreadable(self, **_kwargs):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(cm.EventOutbox, "status_counts", unreadable)
    events, heartbeats = drive(tmp_path, monkeypatch, lambda t: ("Code", "a.py", 0.0, False), end=60)
    assert spans(events, "focus_span")[-1]["metadata"]["focus_boundary"] == "shutdown"
    assert len(heartbeats) > 1
    assert heartbeats[-1]["activity"]["outbox"] == {"unavailable": True}


# --- wall clock jumps --------------------------------------------------------------------------

def test_wall_clock_jumps_never_produce_negative_durations(tmp_path, monkeypatch):
    clocks: list = []

    class RecordingClock(harness.Clock):
        def __init__(self, end):
            super().__init__(end)
            clocks.append(self)

    class JumpingDatetime(real_datetime):
        @classmethod
        def now(cls, tz=None):
            t = clocks[0].t
            # One hour back at 30 s, then three hours forward at 60 s.
            return T0 + timedelta(seconds=t + (-3600 if 30 <= t < 60 else 7200 if t >= 60 else 0))

    monkeypatch.setattr(harness, "Clock", RecordingClock)
    real_setattr = monkeypatch.setattr

    def setattr_with_jumps(target, name, value=None, *args, **kwargs):
        if target is cm and name == "datetime":
            value = JumpingDatetime
        return real_setattr(target, name, value, *args, **kwargs)

    monkeypatch.setattr = setattr_with_jumps
    events, _ = drive(tmp_path, monkeypatch, lambda t: ("Code", "a.py", 0.0, False), end=100)
    assert all(e["duration_seconds"] >= 0 for e in events)
    # Durations come from the monotonic clock: 100 s were observed in focus.
    assert sum(e["duration_seconds"] for e in spans(events, "focus_span")) == 100


# --- device identity ---------------------------------------------------------------------------

def test_full_disk_while_saving_identity_keeps_the_existing_identity(tmp_path, monkeypatch):
    first = load_or_create_identity(tmp_path, {"device_id": "work-laptop"})
    real_open = os.open

    def full_disk_open(path, flags, *args):
        if Path(path).parent == tmp_path and flags & os.O_CREAT:
            raise _disk_full()
        return real_open(path, flags, *args)

    real_write = Path.write_text

    def truncating_write(self, *args, **kwargs):
        if self.name == "identity.json":
            self.open("w").close()  # what an in-place write leaves on a full disk
            raise _disk_full()
        return real_write(self, *args, **kwargs)

    monkeypatch.setattr(os, "open", full_disk_open)
    monkeypatch.setattr(Path, "write_text", truncating_write)
    # A changed device name forces a rewrite while the disk is full.
    load_or_create_identity(tmp_path, {"device_id": "renamed-laptop"})
    monkeypatch.undo()
    again = load_or_create_identity(tmp_path, {})
    assert again["installation_id"] == first["installation_id"]
    assert again["sensor_id"] == first["sensor_id"]


def test_unchanged_identity_is_not_rewritten(tmp_path):
    load_or_create_identity(tmp_path, {})
    path = tmp_path / "identity.json"
    before = path.stat()
    load_or_create_identity(tmp_path, {})
    after = path.stat()
    assert (before.st_ino, before.st_mtime_ns) == (after.st_ino, after.st_mtime_ns)


def test_damaged_identity_file_is_kept_aside_and_does_not_crash(tmp_path):
    path = tmp_path / "identity.json"
    path.write_text("[]", encoding="utf-8")
    identity = load_or_create_identity(tmp_path, {})
    assert identity["installation_id"]
    kept = list(tmp_path.glob("identity.json.unreadable-*"))
    assert len(kept) == 1 and kept[0].read_text(encoding="utf-8") == "[]"
    assert json.loads(path.read_text(encoding="utf-8"))["installation_id"] == identity["installation_id"]
