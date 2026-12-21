"""Screen-capture files never outlive the person's history retention.

Retention deletes captures with the events that list them. Capture files no
event lists any more (left behind by earlier versions) are swept by age.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from shared.capture_files import remove_captures_before

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime.now(timezone.utc)


def _capture(directory: Path, capture_id: str, taken: datetime, *, monitors: int = 2,
             manifest: bool = True, ocr: bool = True) -> list[Path]:
    files = [directory / f"{capture_id}-m{index}.jpg" for index in range(1, monitors + 1)]
    for path in files:
        path.write_bytes(b"jpeg")
    if ocr:
        files.append(directory / f"{capture_id}.txt")
        files[-1].write_text("recognized text", encoding="utf-8")
    if manifest:
        files.append(directory / f"{capture_id}.json")
        files[-1].write_text(json.dumps({"captured_at": taken.isoformat()}), encoding="utf-8")
    stamp = taken.timestamp()
    for path in files:
        os.utime(path, (stamp, stamp))
    return files


def test_old_capture_sets_are_removed_whole_and_recent_ones_kept(tmp_path):
    old = _capture(tmp_path, "evt_old", NOW - timedelta(days=3))
    fresh = _capture(tmp_path, "evt_fresh", NOW - timedelta(hours=2))
    assert remove_captures_before(tmp_path, NOW - timedelta(days=1)) == 1
    assert not any(path.exists() for path in old)
    assert all(path.exists() for path in fresh)


def test_legacy_single_screenshots_and_manifestless_sets_use_file_times(tmp_path):
    legacy = tmp_path / "evt_legacy.jpg"
    legacy.write_bytes(b"jpeg")
    stamp = (NOW - timedelta(days=5)).timestamp()
    os.utime(legacy, (stamp, stamp))
    bare = _capture(tmp_path, "evt_bare", NOW - timedelta(days=5), manifest=False)
    # One recently touched file keeps a manifest-less set: the newest time counts.
    partly_new = _capture(tmp_path, "evt_partly", NOW - timedelta(days=5), manifest=False)
    os.utime(partly_new[0], None)
    assert remove_captures_before(tmp_path, NOW - timedelta(days=1)) == 2
    assert not legacy.exists() and not any(path.exists() for path in bare)
    assert all(path.exists() for path in partly_new)


def test_manifest_stamp_wins_over_file_times(tmp_path):
    taken_recently = _capture(tmp_path, "evt_copied", NOW - timedelta(hours=1))
    stamp = (NOW - timedelta(days=9)).timestamp()
    for path in taken_recently:
        os.utime(path, (stamp, stamp))
    assert remove_captures_before(tmp_path, NOW - timedelta(days=1)) == 0
    assert all(path.exists() for path in taken_recently)


def test_only_capture_named_regular_files_are_touched(tmp_path):
    stamp = (NOW - timedelta(days=30)).timestamp()
    keep = [tmp_path / "notes.md", tmp_path / "evt bad name.jpg", tmp_path / "evt_png.png",
            tmp_path / ".hidden.jpg"]
    for path in keep:
        path.write_bytes(b"x")
        os.utime(path, (stamp, stamp))
    (tmp_path / "nested").mkdir()
    nested = _capture(tmp_path / "nested", "evt_nested", NOW - timedelta(days=30))
    outside = tmp_path.parent / f"{tmp_path.name}-outside.jpg"
    outside.write_bytes(b"x")
    os.utime(outside, (stamp, stamp))
    link = tmp_path / "evt_link.jpg"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        link = None
    assert remove_captures_before(tmp_path, NOW - timedelta(days=1)) == 0
    assert all(path.exists() for path in keep + nested) and outside.exists()
    if link is not None:
        assert link.is_symlink()


def test_naive_cutoff_and_missing_folder(tmp_path):
    with pytest.raises(ValueError):
        remove_captures_before(tmp_path, datetime.now())
    assert remove_captures_before(tmp_path / "missing", NOW) == 0


SCRIPT = r'''
import json, os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from server.db import DATA_DIR, init_db
from server.history_retention import cleanup_expired_history
from shared.history_policy import update_retention

init_db()
shots = DATA_DIR / "screenshots"
shots.mkdir(parents=True, exist_ok=True)
now = datetime.now(timezone.utc)

def capture(capture_id, age):
    taken = now - age
    for name in (f"{capture_id}-m1.jpg", f"{capture_id}.txt"):
        (shots / name).write_bytes(b"x")
    (shots / f"{capture_id}.json").write_text(json.dumps({"captured_at": taken.isoformat()}))
    for name in (f"{capture_id}-m1.jpg", f"{capture_id}.txt", f"{capture_id}.json"):
        os.utime(shots / name, (taken.timestamp(),) * 2)

def present():
    return sorted({p.name.split("-m")[0].split(".")[0] for p in shots.iterdir()})

def removed(result):
    return sum(item.get("captures_removed", 0) for item in result["cleanups"])
'''


def _run(code: str, tmp_path: Path) -> None:
    env = os.environ.copy()
    env.update({
        "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"),
        "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth"),
        "WORKFLOW_OBSERVER_CONFIG": str(tmp_path / "config.json"),
        "PYTHONPATH": str(ROOT),
    })
    result = subprocess.run([sys.executable, "-c", SCRIPT + code], cwd=ROOT, env=env,
                            text=True, capture_output=True, timeout=180)
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"


def test_day_retention_sweeps_unlisted_captures_older_than_the_cutoff(tmp_path):
    _run(r'''
capture("evt_orphan", timedelta(days=4))
capture("evt_margin", timedelta(days=1, minutes=30))
capture("evt_fresh", timedelta(hours=3))
update_retention(human_mode="days", human_days=1, agent_mode="forever", agent_days=None)
result = cleanup_expired_history(startup=False)
assert removed(result) == 1, result
assert present() == ["evt_fresh", "evt_margin"], present()
''', tmp_path)


def test_forever_and_agent_only_retention_keep_capture_files(tmp_path):
    _run(r'''
capture("evt_orphan", timedelta(days=400))
update_retention(human_mode="forever", human_days=None, agent_mode="days", agent_days=1)
assert removed(cleanup_expired_history(startup=True)) == 0
assert present() == ["evt_orphan"]
''', tmp_path)


def test_ephemeral_history_sweeps_at_startup_only_and_keeps_in_flight_captures(tmp_path):
    _run(r'''
capture("evt_previous", timedelta(hours=2))
capture("evt_in_flight", timedelta(minutes=1))
update_retention(human_mode="ephemeral", human_days=None, agent_mode="forever", agent_days=None)
assert removed(cleanup_expired_history(startup=False)) == 0
assert present() == ["evt_in_flight", "evt_previous"]
assert removed(cleanup_expired_history(startup=True)) == 1
assert present() == ["evt_in_flight"]
''', tmp_path)
