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
                ("xdotool", "getwindowname", "10"): "Synthetic " + "x" * 300,
                ("xprintidle",): "12500"}[args]

    monkeypatch.setattr(platform, "_linux_command", command)
    assert platform.active_window() == platform.ActiveWindow("editor", "Synthetic")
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


def test_gnome_tells_the_idle_time_without_an_extra_command(monkeypatch):
    setup_x11(monkeypatch)
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "ubuntu:GNOME")
    monkeypatch.setattr(platform.shutil, "which", lambda name: None)
    monkeypatch.setattr(platform, "_linux_command", lambda *args: "(uint64 4200,)" if args[0] == "gdbus" else "")
    assert platform.system_idle_seconds() == 4.2
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    assert platform.system_idle_seconds() == 4.2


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


def test_hyprland_explicit_opt_in_lock_and_switches(monkeypatch):
    import json
    import os
    import psutil

    setup_x11(monkeypatch)
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-1")
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    monkeypatch.setenv("HYPRLAND_INSTANCE_SIGNATURE", "fixture")
    monkeypatch.delenv("OWG_WAYLAND_BACKEND", raising=False)
    calls = []
    unlocked = "Active=yes\nLockedHint=no"
    window = {"address": "0xabc", "mapped": True, "hidden": False,
              "pid": os.getpid(), "title": "Synthetic " + "a" * 300}
    events = []

    def command(*args):
        calls.append(args)
        assert args in {("loginctl", "show-session", "self", "-p", "Active", "-p", "LockedHint"),
                        ("hyprctl", "-j", "activewindow")}
        return events.pop(0)

    monkeypatch.setattr(platform, "_linux_command", command)
    unknown = platform.ActiveWindow("Unknown", "")
    assert platform.active_window() == unknown and not calls
    monkeypatch.setenv("OWG_WAYLAND_BACKEND", "hyprland")
    for state in ("Active=no\nLockedHint=no", "Active=yes\nLockedHint=yes", "Active=yes"):
        events.append(state)
        assert platform.active_window() == unknown
    assert all(call[0] == "loginctl" for call in calls)
    for bad in ({"mapped": False}, {"hidden": True}, {"pid": True}, {"pid": 0}, {"title": None}):
        events.extend([unlocked, json.dumps({**window, **bad})])
        assert platform.active_window() == unknown
    events.extend([unlocked, json.dumps(window), json.dumps({**window, "address": "0xdef"})])
    assert platform.active_window() == unknown
    events.extend([unlocked, json.dumps(window), json.dumps(window), "LockedHint=yes"])
    assert platform.active_window() == unknown
    events.extend([unlocked, json.dumps(window), json.dumps(window), unlocked])
    assert platform.active_window() == platform.ActiveWindow(psutil.Process().name(), "Synthetic")
    assert platform.system_idle_seconds() is None
    assert not events


def test_linux_lock_state_unknown_on_missing_service(monkeypatch):
    setup_x11(monkeypatch)
    def unavailable(*args):
        raise subprocess.TimeoutExpired(args, 1)
    monkeypatch.setattr(platform, "_linux_command", unavailable)
    assert platform.screen_locked() is None
