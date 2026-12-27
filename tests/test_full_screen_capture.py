"""Opt-in full screen capture: every monitor, native resolution, optional OCR."""
from __future__ import annotations

import json
import os
import types
from pathlib import Path

import pytest

from collector import main as collector
from collector import screen_capture, text_recognition
from collector.screen_text import ScreenReader
from server import screen_capture_settings as settings
from shared import capture_files

ROOT = Path(__file__).resolve().parents[1]


class _Shot:
    def __init__(self, width, height):
        self.size = (width, height)
        self.rgb = bytes([200, 30, 30]) * (width * height)


class _Grabber:
    def __init__(self, sizes):
        self.monitors = [{"left": 0, "top": 0}] + [{"size": size} for size in sizes]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def grab(self, monitor):
        return _Shot(*monitor["size"])


def test_full_capture_saves_every_monitor_at_native_resolution(tmp_path):
    manifest = screen_capture.capture_all_monitors("cap-1", tmp_path, grabber=_Grabber([(64, 40), (32, 20)]))
    assert manifest["monitor_count"] == 2
    assert [(image["width"], image["height"]) for image in manifest["images"]] == [(64, 40), (32, 20)]
    from PIL import Image
    assert Image.open(manifest["images"][0]["path"]).size == (64, 40)
    assert manifest["ocr_status"] == "disabled" and manifest["text_path"] is None
    assert json.loads((tmp_path / "cap-1.json").read_text())["stored"] == "local_only"


def test_screen_text_is_stored_locally_and_never_in_event_metadata(tmp_path):
    manifest = screen_capture.capture_all_monitors("cap-2", tmp_path, grabber=_Grabber([(16, 16)]))
    saved = []
    ScreenReader(saved.append, read=lambda _image: ("recognized", "Invoice 4411 overdue")).handle(manifest, "Books", "Invoices")
    assert manifest["ocr_status"] == "recognized"
    assert Path(manifest["text_path"]).read_text() == "Invoice 4411 overdue"
    assert (saved[0]["kind"], saved[0]["text"], saved[0]["source_app"]) == ("screen_text", "Invoice 4411 overdue", "Books")
    summary = screen_capture.event_summary(manifest)
    assert summary["screen_capture"]["text_captured"] is True
    text = json.dumps(summary)
    assert "Invoice" not in text and str(tmp_path) not in text


def test_a_missing_reader_is_reported_not_faked(tmp_path, monkeypatch):
    monkeypatch.setattr(text_recognition, "engine", lambda: "")
    manifest = screen_capture.capture_all_monitors("cap-3", tmp_path, grabber=_Grabber([(8, 8)]))
    saved = []
    ScreenReader(saved.append).handle(manifest, "Books", "Invoices")
    assert manifest["ocr_status"] == "unavailable" and manifest["text_characters"] == 0 and saved == []


def test_the_same_text_is_sent_once_and_deleted_pictures_leave_no_text(tmp_path):
    saved, reader = [], None
    reader = ScreenReader(saved.append, read=lambda _image: ("recognized", "Total 12"))
    for name in ("cap-4", "cap-5"):
        reader.handle(screen_capture.capture_all_monitors(name, tmp_path, grabber=_Grabber([(8, 8)])), "Books", "Invoices")
    assert len(saved) == 1
    manifest = screen_capture.capture_all_monitors("cap-6", tmp_path, grabber=_Grabber([(8, 8)]))

    def deleted_meanwhile(_image):
        capture_files.remove_capture_files([manifest["images"][0]["path"]], tmp_path)
        return "recognized", "another text"

    ScreenReader(saved.append, read=deleted_meanwhile).handle(manifest, "Books", "Invoices")
    assert len(saved) == 1 and not list(tmp_path.glob("cap-6*"))


def test_an_unchanged_screen_is_not_saved_again(tmp_path):
    from PIL import Image

    class Screens(_Grabber):
        def __init__(self, *images):
            super().__init__([image.size for image in images])
            self.images = dict(zip(map(id, self.monitors[1:]), images))

        def grab(self, monitor):
            image = self.images[id(monitor)]
            return types.SimpleNamespace(size=image.size, rgb=image.tobytes())

    last, left, right = screen_capture.LastPictures(), Image.new("RGB", (400, 300), "white"), Image.new("RGB", (400, 300))

    def capture(name):
        return screen_capture.capture_all_monitors(name, tmp_path, grabber=Screens(left, right), last=last)

    assert len(capture("a")["images"]) == 2
    left.putpixel((5, 5), (0, 0, 0))  # as small as a blinking cursor
    with pytest.raises(screen_capture.Unchanged):
        capture("b")
    for at in range(3):  # small changes add up
        left.putpixel((6 + at, 5), (0, 0, 0))
    right.paste((255, 0, 0), (0, 0, 50, 50))
    left.paste((0, 0, 0), (0, 0, 10, 1))
    changed = capture("c")
    assert [image["monitor"] for image in changed["images"]] == [1, 2]
    right.paste((0, 255, 0), (0, 0, 50, 50))
    only_right = capture("d")
    assert [image["monitor"] for image in only_right["images"]] == [2] and only_right["images"][0]["path"].endswith("d-m1.jpg")
    assert not list(tmp_path.glob("b*"))


def test_the_oldest_pictures_go_first_when_space_runs_out(tmp_path):
    for age, name in enumerate(("new", "older", "oldest")):
        for file, size in ((f"{name}-m1.jpg", 400), (f"{name}-m2.jpg", 100), (f"{name}.json", 5), (f"{name}.txt", 5)):
            (tmp_path / file).write_bytes(b"x" * size)
            os.utime(tmp_path / file, (1_000_000 - age * 100,) * 2)
    assert capture_files.used_bytes(tmp_path) == 1500
    assert capture_files.trim_pictures(tmp_path, 1500) == 0
    assert capture_files.trim_pictures(tmp_path, 1100) == 2
    assert {path.name.split("-")[0].split(".")[0] for path in tmp_path.iterdir()} == {"new", "older"}


def test_capture_failure_returns_nothing(tmp_path):
    class Broken(_Grabber):
        def grab(self, monitor):
            raise OSError("no display")
    assert screen_capture.capture_all_monitors("cap-4", tmp_path, grabber=Broken([(8, 8)])) is None


def test_mode_defaults_off_and_rejects_unknown_values():
    assert collector.load_config(Path("/nonexistent/config.json"))["screen_capture_mode"] == "off"
    assert screen_capture.mode({"screen_capture_mode": "everything"}) == "off"
    assert screen_capture.interval_seconds({"screenshot_interval_seconds": 1}) == screen_capture.MIN_INTERVAL_SECONDS


def test_collector_screenshot_uses_full_capture_only_in_full_mode(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(screen_capture, "capture_all_monitors", lambda event_id, directory, **_: calls.append(event_id) or {"event_id": event_id, "monitor_count": 2, "ocr_status": "disabled", "text_characters": 0,
                             "images": [{"path": str(tmp_path / "a.jpg")}]})
    read = []
    monkeypatch.setattr(collector._SCREEN_READER, "add", lambda manifest, app, title: read.append((manifest["event_id"], app, title)))
    path = collector._capture("ev-1", {"screen_capture_mode": "full", "screen_text_ocr_enabled": True},
                              {"app": "Books", "window_title": "Invoices"})
    assert read == [("ev-1", "Books", "Invoices")]
    assert path == str(tmp_path / "a.jpg") and calls == ["ev-1"]
    assert collector.take_screen_manifest("ev-1")["monitor_count"] == 2
    assert collector.take_screen_manifest("ev-1") is None
    legacy = []
    monkeypatch.setattr(collector, "screenshot", lambda event_id: legacy.append(event_id))
    collector._capture("ev-2", {"screen_capture_mode": "off"})
    assert legacy == ["ev-2"] and len(calls) == 1


def test_focus_span_reports_capture_counts_without_paths():
    captures = [{"event_id": f"c{i}", "monitor_count": 2, "ocr_status": "disabled", "text_characters": 0}
                for i in range(3)]
    event = collector._focus_span_event(
        state={"app": "Excel", "window_title": "Q3", "excluded": False}, started_at="2026-11-03T10:00:00+00:00",
        duration_seconds=60, cfg={}, session_id="s", screen_captures=captures)
    capture = event["metadata"]["screen_capture"]
    assert capture["capture_count"] == 3 and capture["capture_ids"] == ["c0", "c1", "c2"]
    assert capture["monitor_count"] == 2 and capture["stored"] == "local_only"
    plain = collector._focus_span_event(
        state={"app": "Excel", "window_title": "Q3", "excluded": False}, started_at="2026-11-03T10:00:00+00:00",
        duration_seconds=60, cfg={}, session_id="s")
    assert "screen_capture" not in plain["metadata"]


def test_turning_full_capture_off_hot_reloads(tmp_path):
    config = tmp_path / "config.json"
    cfg = {"screen_capture_mode": "full", "screen_text_ocr_enabled": True}
    config.write_text(json.dumps({"screen_capture_mode": "off"}), encoding="utf-8")
    assert collector.refresh_live_exclusions(config, cfg, {}) is True
    assert cfg["screen_capture_mode"] == "off" and cfg["screen_text_ocr_enabled"] is False


@pytest.fixture
def config_file(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"device_id": "keep-me"}), encoding="utf-8")
    monkeypatch.setattr(settings, "_config_path", lambda: path)
    return path


def test_enabling_full_capture_requires_acknowledgement(config_file):
    assert settings.current()["mode"] == "off"
    with pytest.raises(PermissionError):
        settings.update({"mode": "full"})
    assert settings.current()["mode"] == "off"
    on = settings.update({"mode": "full", "acknowledge": settings.ACK_VERSION, "ocr_enabled": True,
                          "interval_seconds": 30})
    assert on["mode"] == "full" and on["ocr_enabled"] is True and on["interval_seconds"] == 30
    saved = json.loads(config_file.read_text())
    assert saved["device_id"] == "keep-me" and saved["screen_capture_mode"] == "full"
    assert settings.update({"mode": "off"})["mode"] == "off"


@pytest.mark.parametrize("payload", [{"mode": "everything"}, {"ocr_enabled": "yes"},
                                     {"interval_seconds": 1}, {"interval_seconds": True}, []])
def test_invalid_settings_are_rejected(config_file, payload):
    with pytest.raises(ValueError):
        settings.update(payload)


def test_privacy_tab_offers_screen_capture_switches():
    script = (ROOT / "dashboard" / "basic_mode.js").read_text(encoding="utf-8")
    assert 'id="pvScreenCaptureSwitch"' in script and 'id="pvScreenOcrSwitch"' in script
    assert "/v1/screen-capture" in script
    routes = (ROOT / "server" / "basic_mode_routes.py").read_text(encoding="utf-8")
    assert '"/v1/screen-capture", get_screen_capture' in routes and '"/v1/screen-capture", put_screen_capture' in routes


def test_focus_span_lists_every_capture_so_deletion_can_find_it():
    captures = [{"event_id": f"c{i}", "monitor_count": 1, "ocr_status": "disabled", "text_characters": 0}
                for i in range(60)]
    event = collector._focus_span_event(
        state={"app": "Excel", "window_title": "Q3", "excluded": False}, started_at="2026-11-03T10:00:00+00:00",
        duration_seconds=300, cfg={}, session_id="s", screen_captures=captures)
    capture = event["metadata"]["screen_capture"]
    assert capture["capture_count"] == 60 and len(capture["capture_ids"]) == 60


def test_legacy_upload_setting_never_drops_the_local_capture_reference():
    # Screenshots never leave the device; without the local path neither
    # deletion nor retention could find the files again.
    cfg = {"upload_screenshots": True}
    event = collector._focus_span_event(
        state={"app": "Excel", "window_title": "Q3", "excluded": False}, started_at="2026-11-03T10:00:00+00:00",
        duration_seconds=60, cfg=cfg, session_id="s", screenshot_path="/data/screenshots/c0-m1.jpg")
    assert event["screenshot_path"] == "/data/screenshots/c0-m1.jpg"
