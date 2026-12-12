"""Deleting a full-screen capture removes every monitor image, its manifest and its recognized text."""
from pathlib import Path

from server import capture_exclusions, evidence_delete


def _capture_set(directory: Path, event_id: str, monitors: int = 3) -> list[Path]:
    files = [directory / f"{event_id}-m{i}.jpg" for i in range(1, monitors + 1)]
    files += [directory / f"{event_id}.txt", directory / f"{event_id}.json"]
    for path in files:
        path.write_text("x", encoding="utf-8")
    return files


def test_deleting_the_stored_image_removes_the_whole_set(tmp_path, monkeypatch):
    monkeypatch.setattr(evidence_delete, "DATA_DIR", tmp_path)
    shots = tmp_path / "screenshots"
    shots.mkdir()
    target = _capture_set(shots, "evt-1")
    neighbour = _capture_set(shots, "evt-10")  # shares a prefix, must survive
    removed = evidence_delete.remove_local_screenshots([str(target[0])])
    assert removed == 3
    assert not any(p.exists() for p in target)
    assert all(p.exists() for p in neighbour)


def test_legacy_single_screenshot_and_outside_paths(tmp_path, monkeypatch):
    monkeypatch.setattr(evidence_delete, "DATA_DIR", tmp_path / "data")
    (tmp_path / "data").mkdir()
    legacy = tmp_path / "data" / "evt.jpg"
    legacy.write_text("x")
    outside = tmp_path / "elsewhere-m1.jpg"
    outside.write_text("x")
    assert evidence_delete.remove_local_screenshots([str(legacy), str(outside)]) == 1
    assert not legacy.exists() and outside.exists()


def test_server_side_exclusion_removes_the_capture_from_disk(tmp_path, monkeypatch):
    monkeypatch.setattr(evidence_delete, "DATA_DIR", tmp_path)
    files = _capture_set(tmp_path, "evt-2", monitors=2)
    event = {"app": "Signal", "window_title": "Chat", "screenshot_path": str(files[0]), "metadata": {}}
    out = capture_exclusions.apply_to_desktop_event(
        event, {"excluded_apps": ["Signal"], "excluded_title_patterns": []})
    assert out["screenshot_path"] is None and out["app"] == "Excluded"
    assert not any(p.exists() for p in files)
