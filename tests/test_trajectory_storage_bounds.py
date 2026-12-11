"""The local trajectory store enforces the producer's coordinate contract."""
import json
from copy import deepcopy
from datetime import datetime, timezone

import pytest

from server import capture_depth, db


@pytest.mark.parametrize("event_type,points,valid", [
    ("browser_pointer_trajectory", [[0, 0, 0], [120000, 1, 1]], True),
    ("browser_pointer_trajectory", [[250, 0.1, 0.2], [0, 0.3, 0.4]], True),
    ("screen_pointer_trajectory", [[0, -1900, 40], [250, 3840, -1200]], True),
    ("screen_pointer_trajectory", [[0, -1000000, 1000000]], True),
    ("browser_pointer_trajectory", [[0, -1900, 40]], False),
    ("browser_pointer_trajectory", [[120001, 0, 0]], False),
    ("screen_pointer_trajectory", [[0, 1000001, 0]], False),
    ("screen_pointer_trajectory", [[0, float("inf"), 0]], False),
    ("screen_pointer_trajectory", [[0, float("nan"), 0]], False),
    ("screen_pointer_trajectory", [[0, True, 0]], False),
    ("browser_pointer_trajectory", [[0, "SYNTHETIC_SECRET", 0]], False),
    ("browser_pointer_trajectory", [[0, 0]], False),
    ("browser_pointer_trajectory", [], False),
    ("screen_pointer_trajectory", [[0, 1, 2]] * 201, False),
    ("screen_pointer_trajectory", {"text": "SYNTHETIC_SECRET"}, False),
    ("screen_click", [[0, 0, 0]], False),
])
def test_trajectory_storage_and_read_agree(monkeypatch, tmp_path, event_type, points, valid):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "workflow_observer.db")
    db.init_db()
    event = {
        "event_id": "trajectory", "observed_at": datetime.now(timezone.utc).isoformat(),
        "device_id": "device", "session_id": "s", "app": "Chrome",
        "window_title": "Work", "event_type": event_type,
        "metadata": {"points": points, "action": "pointer_trajectory"},
    }
    original = deepcopy(event)
    # NaN cannot compare equal to itself; compare the serialized original instead.
    before = json.dumps(original)
    projected, sidecar = db._split_pointer_trajectory(event)
    assert capture_depth.valid_trajectory_points(event_type, points) is valid
    assert "points" not in projected["metadata"]
    assert projected["metadata"]["raw_points_stored_locally"] is valid
    assert projected["metadata"]["raw_points_shared"] is False
    assert json.dumps(event) == before
    if valid:
        assert sidecar == points
        assert projected["metadata"]["point_count"] == len(points)
        assert projected["metadata"]["duration_ms"] == max(p[0] for p in points)
    else:
        assert sidecar is None
        assert projected["metadata"]["point_count"] == 0
        assert projected["metadata"]["duration_ms"] is None
    # Seed a historical sidecar directly, bypassing modern ingestion.
    with db.connect() as conn:
        db._insert_event(conn, "events", projected)
        conn.execute("INSERT INTO pointer_trajectory_points VALUES (?, ?)",
                     (event["event_id"], json.dumps(points)))
    result = db.pointer_trajectory_points(event["event_id"])
    if valid:
        assert result == points
    else:
        assert result is None


@pytest.mark.parametrize("identity", [
    {"app": "Excluded"},
    {"app": "Signal.exe"},
    {"app": "msedge.exe", "window_title": "Private (InPrivate)"},
    {"metadata": {"excluded": True}},
])
def test_direct_split_never_persists_excluded_points(identity):
    event = {"event_type": "screen_pointer_trajectory", "app": "Editor",
             "window_title": "Work", **identity}
    event["metadata"] = {**event.get("metadata", {}), "points": [[0, -100, 25]]}
    projected, sidecar = db._split_pointer_trajectory(event)
    assert sidecar is None
    assert "points" not in projected["metadata"]
    assert projected["metadata"]["raw_points_stored_locally"] is False
