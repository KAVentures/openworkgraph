"""Never-record windows visible anywhere on screen are blacked out of captures.

The focused window is checked before every capture, but full screen capture
saves every monitor: a never-record app on another monitor, or beside the
focused window, used to be saved in full and read by OCR.
"""
from __future__ import annotations

import json
import sys
import types

from PIL import Image

from collector import main as collector
from collector import screen_capture, visible_windows
from collector.screen_text import ScreenReader
from collector.visible_windows import VisibleWindow

RED = (200, 30, 30)


class _Shot:
    def __init__(self, width, height):
        self.size = (width, height)
        self.rgb = bytes(RED) * (width * height)


class _Grabber:
    """Two side-by-side monitors in desktop points; the first is 2x (Retina)."""

    def __init__(self):
        self.monitors = [
            {"left": 0, "top": 0, "width": 200, "height": 50},
            {"left": 0, "top": 0, "width": 100, "height": 50, "pixels": (200, 100)},
            {"left": 100, "top": 0, "width": 100, "height": 50, "pixels": (100, 50)},
        ]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def grab(self, monitor):
        return _Shot(*monitor["pixels"])


SIGNAL = VisibleWindow("Signal", "Chat with Sam", 150, 10, 40, 20)       # on monitor 2 only
SPANNING = VisibleWindow("1Password", "Vault", 80, 0, 40, 10)            # across both monitors


def _pixel(path, xy):
    return Image.open(path).convert("RGB").getpixel(xy)


def _dark(rgb):
    return max(rgb) < 40


def test_windows_are_masked_on_the_monitor_they_appear_on_with_retina_scaling(tmp_path):
    manifest = screen_capture.capture_all_monitors(
        "cap-m", tmp_path, grabber=_Grabber(), mask_windows=[SIGNAL, SPANNING], mask_status="listed")
    first, second = (image["path"] for image in manifest["images"])
    # Monitor 2 (1x): Signal at desktop x 150..190 -> pixels 50..89, y 10..29.
    # Sample just inside each edge: JPEG ringing blurs the boundary pixel itself.
    assert _dark(_pixel(second, (52, 12))) and _dark(_pixel(second, (87, 27))) and _dark(_pixel(second, (70, 20)))
    assert not _dark(_pixel(second, (45, 20))) and not _dark(_pixel(second, (95, 20)))
    assert not _dark(_pixel(second, (70, 35)))
    # The spanning window covers desktop x 80..120: monitor 1 (2x) pixels 160..199, monitor 2 pixels 0..19.
    assert _dark(_pixel(first, (165, 5))) and _dark(_pixel(first, (197, 17)))
    assert not _dark(_pixel(first, (150, 5))) and not _dark(_pixel(first, (165, 25)))
    assert _dark(_pixel(second, (5, 5))) and not _dark(_pixel(second, (25, 5)))
    # Exact geometry, before JPEG: the mask covers the window's pixels and no more.
    image = Image.new("RGB", (100, 50), RED)
    assert screen_capture.mask_regions(image, {"left": 100, "top": 0, "width": 100, "height": 50}, [SIGNAL]) == 1
    assert image.getpixel((50, 10)) == (0, 0, 0) and image.getpixel((89, 29)) == (0, 0, 0)
    assert image.getpixel((49, 10)) == RED and image.getpixel((90, 29)) == RED and image.getpixel((50, 30)) == RED
    assert manifest["never_record_masking"] == {"status": "listed", "masked_regions": 3}
    summary = screen_capture.event_summary(manifest)["screen_capture"]
    assert summary["never_record_masking"] == {"status": "listed", "masked_regions": 3}


def test_text_is_read_from_the_masked_image(tmp_path):
    def read(image):
        # Pretend the never-record window's text is legible wherever it is not masked.
        return "recognized", "Signal: meet at 6" if image.size == (100, 50) and not _dark(image.getpixel((70, 20))) else ""

    saved = []
    reader = ScreenReader(saved.append, read=read)
    masked = screen_capture.capture_all_monitors(
        "cap-o", tmp_path, grabber=_Grabber(), mask_windows=[SIGNAL], mask_status="listed")
    reader.handle(masked, "Excel", "Q3 plan.xlsx")
    assert masked["text_path"] is None and masked["text_characters"] == 0 and saved == []
    unmasked = screen_capture.capture_all_monitors("cap-u", tmp_path, grabber=_Grabber())
    reader.handle(unmasked, "Excel", "Q3 plan.xlsx")
    assert "meet at 6" in open(unmasked["text_path"], encoding="utf-8").read() and "meet at 6" in saved[0]["text"]
    assert unmasked["never_record_masking"] == {"status": "not_checked", "masked_regions": 0}


def test_never_record_lists_and_builtin_defaults_choose_the_windows():
    cfg = {"excluded_apps": ["Signal", "Acme Payroll"], "excluded_title_patterns": ["salary"]}
    windows = [
        SIGNAL,
        VisibleWindow("Acme Payroll", "", 0, 0, 10, 10),
        VisibleWindow("Excel", "Salary review.xlsx", 0, 0, 10, 10),
        VisibleWindow("Google Chrome", "Report - Google Chrome (Incognito)", 0, 0, 10, 10),
        VisibleWindow("Excel", "Q3 plan.xlsx", 0, 0, 10, 10),
        VisibleWindow("Code", "main.py", 0, 0, 10, 10),
    ]
    chosen = visible_windows.never_record_windows(cfg, windows)
    assert [w.title for w in chosen] == ["Chat with Sam", "", "Salary review.xlsx",
                                         "Report - Google Chrome (Incognito)"]


def test_window_lists_are_parsed_defensively():
    quartz = [
        {"kCGWindowLayer": 0, "kCGWindowOwnerName": "Signal", "kCGWindowName": "Chat",
         "kCGWindowBounds": {"X": 10, "Y": 20, "Width": 300.4, "Height": 200}},
        {"kCGWindowLayer": 25, "kCGWindowOwnerName": "Dock", "kCGWindowBounds": {"X": 0, "Y": 0, "Width": 9, "Height": 9}},
        {"kCGWindowLayer": 0, "kCGWindowOwnerName": "Broken", "kCGWindowBounds": {"X": "x"}},
        {"kCGWindowLayer": 0, "kCGWindowOwnerName": "Empty", "kCGWindowBounds": {"X": 0, "Y": 0, "Width": 0, "Height": 5}},
    ]
    assert visible_windows.from_quartz(quartz) == [VisibleWindow("Signal", "Chat", 10, 20, 300, 200)]
    output = ("0x01e00003  0 4242   1920 0    1280 800  signal.Signal  host Signal - Chat with Sam\n"
              "0x02000007 -1 0      0    0    1920 30   N/A            host\n"
              "0x02400005  0 0      10   10   300  200  signal.Xmessage host Sam\n"
              "garbage line\n")
    names = {4242: "signal-desktop"}
    parsed = visible_windows.parse_wmctrl(output, names.get)
    assert parsed == [
        VisibleWindow("signal-desktop signal.Signal", "Signal - Chat with Sam", 1920, 0, 1280, 800),
        VisibleWindow("", "", 0, 0, 1920, 30),
        VisibleWindow("signal.Xmessage", "Sam", 10, 10, 300, 200),
    ]
    # A client without a pid is still matched by its WM_CLASS.
    chosen = visible_windows.never_record_windows({"excluded_apps": ["Signal"]}, parsed)
    assert [w.title for w in chosen] == ["Signal - Chat with Sam", "Sam"]


def test_wayland_reports_unavailable_and_errors_report_failed(monkeypatch):
    monkeypatch.setattr(visible_windows._platform, "system", lambda: "Linux")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    assert visible_windows.visible_windows() == (None, "unavailable")
    monkeypatch.delenv("WAYLAND_DISPLAY")
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setenv("XDG_SESSION_TYPE", "x11")
    monkeypatch.setattr(visible_windows, "_x11", lambda: (_ for _ in ()).throw(OSError("no tools")))
    assert visible_windows.visible_windows() == (None, "failed")


def test_collector_passes_never_record_windows_to_full_capture(tmp_path, monkeypatch):
    seen = {}

    def capture(event_id, directory, **kwargs):
        seen.update(kwargs)
        return {"event_id": event_id, "images": [{"path": str(tmp_path / "x-m1.jpg")}]}

    monkeypatch.setattr(screen_capture, "capture_all_monitors", capture)
    monkeypatch.setattr(visible_windows, "visible_windows",
                        lambda: ([SIGNAL, VisibleWindow("Excel", "Q3", 0, 0, 5, 5)], "listed"))
    cfg = {"screen_capture_mode": "full", "excluded_apps": ["Signal"], "excluded_title_patterns": []}
    assert collector.screenshot("evt", cfg)
    assert seen["mask_windows"] == [SIGNAL] and seen["mask_status"] == "listed"
    monkeypatch.setattr(visible_windows, "visible_windows", lambda: (None, "unavailable"))
    collector.screenshot("evt2", cfg)
    assert seen["mask_windows"] == [] and seen["mask_status"] == "unavailable"


def test_legacy_single_screenshot_is_masked_too(tmp_path, monkeypatch):
    monkeypatch.setattr(collector, "S_SCREEN", tmp_path)
    monkeypatch.setitem(sys.modules, "mss", types.SimpleNamespace(mss=_Grabber))
    monkeypatch.setattr(visible_windows, "visible_windows",
                        lambda: ([VisibleWindow("Signal", "Chat", 20, 10, 40, 20)], "listed"))
    path = collector.screenshot("legacy", {"screenshots_enabled": True, "excluded_apps": ["Signal"]})
    image = Image.open(path).convert("RGB")
    # Monitor 1 is 2x: the window covers pixels 40..119 x 20..59.
    assert _dark(image.getpixel((80, 40))) and not _dark(image.getpixel((10, 10)))
    assert json.dumps({"path": path})  # saved locally as before


def test_xdotool_fallback_keeps_windows_without_a_pid(monkeypatch):
    import subprocess

    def run(*args):
        if args[0] == "wmctrl":
            raise FileNotFoundError("wmctrl")
        if args[1] == "search":
            return "11\n12\n"
        if args[1] == "getwindowgeometry":
            return "WINDOW=%s\nX=10\nY=20\nWIDTH=300\nHEIGHT=200\nSCREEN=0\n" % args[3]
        if args[1] == "getwindowname":
            return {"11": "Payroll - salaries", "12": "Notes"}[args[2]]
        raise subprocess.CalledProcessError(1, args)  # no _NET_WM_PID

    monkeypatch.setattr(visible_windows, "_run", run)
    windows = visible_windows._x11()
    assert [w.title for w in windows] == ["Payroll - salaries", "Notes"]
    chosen = visible_windows.never_record_windows({"excluded_title_patterns": ["salar"]}, windows)
    assert [w.title for w in chosen] == ["Payroll - salaries"]


def test_process_names_are_cached_only_within_one_listing(monkeypatch):
    calls = []
    monkeypatch.setattr(visible_windows, "_process_name", lambda pid: calls.append(pid) or f"app{pid}")
    first = visible_windows._names()
    assert [first(7), first(7), first(8)] == ["app7", "app7", "app8"] and calls == [7, 8]
    visible_windows._names()(7)
    assert calls == [7, 8, 7]
