"""Linux X11 foreground and idle signal compatibility without a live desktop."""
import subprocess

from collector import platform


def setup_x11(monkeypatch):
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setenv("XDG_SESSION_TYPE", "x11")
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setattr(platform._platform, "system", lambda: "Linux")


def test_x11_active_window_and_idle(monkeypatch):
    setup_x11(monkeypatch)
    import psutil

    class Process:
        def __init__(self, pid):
            assert pid == 123

        def name(self):
            return "editor"

    monkeypatch.setattr(psutil, "Process", Process)
    calls = []

    def command(*args):
        calls.append(args)
        return {("xdotool", "getactivewindow"): "10",
                ("xdotool", "getwindowpid", "10"): "123",
                ("xdotool", "getwindowname", "10"): "x" * 300,
                ("xprintidle",): "12500"}[args]

    monkeypatch.setattr(platform, "_linux_command", command)
    assert platform.active_window() == platform.ActiveWindow("editor", "x" * 240)
    assert platform.system_idle_seconds() == 12.5
    assert calls.count(("xdotool", "getactivewindow")) == 2


def test_wayland_and_headless_are_unknown_without_x11_queries(monkeypatch):
    setup_x11(monkeypatch)
    def forbidden(*args):
        raise AssertionError("must not query partial XWayland context")
    monkeypatch.setattr(platform, "_linux_command", forbidden)
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    assert platform.active_window() == platform.ActiveWindow("Unknown", "")
    assert platform.system_idle_seconds() is None
    monkeypatch.delenv("WAYLAND_DISPLAY")
    monkeypatch.delenv("DISPLAY")
    monkeypatch.delenv("XDG_SESSION_TYPE")
    assert platform.active_window() == platform.ActiveWindow("Unknown", "")
    assert platform.system_idle_seconds() is None


def test_switch_race_and_failed_idle_are_unknown(monkeypatch):
    setup_x11(monkeypatch)
    windows = iter(["10", "20"])
    def command(*args):
        if args == ("xdotool", "getactivewindow"):
            return next(windows)
        if args == ("xdotool", "getwindowpid", "10"):
            return "123"
        if args == ("xdotool", "getwindowname", "10"):
            return "title"
        raise subprocess.TimeoutExpired(args, 1)
    monkeypatch.setattr(platform, "_linux_command", command)
    assert platform.active_window() == platform.ActiveWindow("Unknown", "")
    assert platform.system_idle_seconds() is None
    for bad in ("-10", "NaN", "1.5", "1" * 16):
        monkeypatch.setattr(platform, "_linux_command", lambda *args: bad)
        assert platform.system_idle_seconds() is None
