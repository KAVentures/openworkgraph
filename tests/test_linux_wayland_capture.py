"""GNOME, KDE Plasma and Sway Wayland foreground capture with fake command output.

No compositor, D-Bus session, swaymsg, kdotool or busctl is needed: every
external read goes through ``platform._linux_command``, which is replaced here.
"""
import json
import subprocess

import pytest

from collector import platform

_SESSION_VARS = ("DISPLAY", "WAYLAND_DISPLAY", "XDG_SESSION_TYPE", "XDG_CURRENT_DESKTOP",
                 "XDG_SESSION_DESKTOP", "DESKTOP_SESSION", "SWAYSOCK",
                 "HYPRLAND_INSTANCE_SIGNATURE", "OWG_WAYLAND_BACKEND")

UNKNOWN = platform.ActiveWindow("Unknown", "")


def wayland(monkeypatch, desktop, backend=None, **extra):
    for name in _SESSION_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(platform._platform, "system", lambda: "Linux")
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    # XWayland is normally running too; it must never be used as a fallback.
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", desktop)
    if backend:
        monkeypatch.setenv("OWG_WAYLAND_BACKEND", backend)
    for name, value in extra.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(platform.shutil, "which", lambda name: f"/usr/bin/{name}")


def fake_psutil(monkeypatch, names):
    import psutil

    class Process:
        def __init__(self, pid):
            if pid not in names:
                raise psutil.NoSuchProcess(pid)
            self.pid = pid

        def name(self):
            return names[self.pid]

    monkeypatch.setattr(psutil, "Process", Process)


def commands(monkeypatch, table, *, unlocked=True, calls=None):
    lock = "Active=yes\nLockedHint=no" if unlocked else "Active=yes\nLockedHint=yes"

    def run(*args):
        if calls is not None:
            calls.append(args)
        if args[0] == "loginctl":
            return lock
        value = table[args]
        if isinstance(value, list):
            value = value.pop(0)
        if isinstance(value, Exception):
            raise value
        return value

    monkeypatch.setattr(platform, "_linux_command", run)


def forbid_commands(monkeypatch):
    def run(*args):
        raise AssertionError(f"must not run {args}")
    monkeypatch.setattr(platform, "_linux_command", run)


# --- capture status: never claim titles are being recorded when they are not ----------------

@pytest.mark.parametrize("desktop, family, hint", [
    ("GNOME", "gnome", "OWG_WAYLAND_BACKEND=gnome"),
    ("ubuntu:GNOME", "gnome", "OWG_WAYLAND_BACKEND=gnome"),
    ("KDE", "kde", "OWG_WAYLAND_BACKEND=kde"),
    ("sway", "sway", "OWG_WAYLAND_BACKEND=sway"),
    ("Hyprland", "hyprland", "OWG_WAYLAND_BACKEND=hyprland"),
])
def test_wayland_without_selected_backend_reports_why_titles_are_missing(monkeypatch, desktop, family, hint):
    wayland(monkeypatch, desktop)
    forbid_commands(monkeypatch)
    status = platform.foreground_capture_status()
    assert status["session_type"] == "wayland" and status["desktop"] == family
    assert status["available"] is False and status["reason"] == "wayland_backend_not_selected"
    assert hint in status["message"]
    assert status["screenshots"] == "unavailable"
    assert platform.active_window() == UNKNOWN


def test_unsupported_wayland_desktop_and_missing_display_are_stated(monkeypatch):
    wayland(monkeypatch, "COSMIC")
    forbid_commands(monkeypatch)
    status = platform.foreground_capture_status()
    assert status["desktop"] == "other" and status["available"] is False
    assert "no supported way" in status["message"]

    for name in _SESSION_VARS:
        monkeypatch.delenv(name, raising=False)
    status = platform.foreground_capture_status()
    assert status == {**status, "session_type": "none", "available": False, "reason": "no_display"}
    assert platform.active_window() == UNKNOWN


def test_status_is_empty_off_linux(monkeypatch):
    monkeypatch.setattr(platform._platform, "system", lambda: "Darwin")
    assert platform.foreground_capture_status() == {}


def test_selected_backend_needs_matching_desktop_and_command(monkeypatch):
    wayland(monkeypatch, "GNOME", backend="kde")
    forbid_commands(monkeypatch)
    status = platform.foreground_capture_status()
    assert status["available"] is False and status["reason"] == "backend_does_not_match_desktop"
    assert platform.active_window() == UNKNOWN

    wayland(monkeypatch, "KDE", backend="kde")
    monkeypatch.setattr(platform.shutil, "which", lambda name: None)
    status = platform.foreground_capture_status()
    assert status["available"] is False and status["reason"] == "missing_command"
    assert "kdotool" in status["message"]

    wayland(monkeypatch, "KDE", backend="kde")
    status = platform.foreground_capture_status()
    assert status["available"] is True and status["method"] == "kdotool"
    assert status["screenshots"] == "unavailable"


def test_x11_status_reports_missing_xdotool(monkeypatch):
    for name in _SESSION_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(platform._platform, "system", lambda: "Linux")
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setenv("XDG_SESSION_TYPE", "x11")
    monkeypatch.setattr(platform.shutil, "which", lambda name: None)
    status = platform.foreground_capture_status()
    assert status["session_type"] == "x11" and status["available"] is False
    assert status["reason"] == "missing_command" and "xdotool" in status["message"]
    monkeypatch.setattr(platform.shutil, "which", lambda name: "/usr/bin/" + name)
    status = platform.foreground_capture_status()
    assert status["available"] is True and status["screenshots"] == "available"


# --- Sway -----------------------------------------------------------------------------------

def sway_tree(focused_title="Quarterly plan - LibreOffice", focused_pid=321, focused_extra=None,
              background_title="Secret background chat"):
    focused = {"type": "con", "id": 7, "focused": True, "visible": True, "pid": focused_pid,
               "name": focused_title, "shell": "xwayland",
               "window_properties": {"class": "libreoffice"}, "nodes": [], "floating_nodes": []}
    focused.update(focused_extra or {})
    return json.dumps({"type": "root", "id": 1, "focused": False, "nodes": [
        {"type": "output", "id": 2, "focused": False, "nodes": [
            {"type": "workspace", "id": 3, "name": "1", "focused": False, "nodes": [
                {"type": "con", "id": 6, "focused": False, "visible": True, "pid": 654,
                 "name": background_title, "app_id": "chat", "nodes": [], "floating_nodes": []},
                focused,
            ], "floating_nodes": []}]}], "floating_nodes": []})


SWAY = ("swaymsg", "-t", "get_tree", "-r")


def test_sway_reads_only_the_focused_view_including_xwayland(monkeypatch):
    wayland(monkeypatch, "sway", backend="sway", SWAYSOCK="/run/user/1000/sway-ipc.sock")
    fake_psutil(monkeypatch, {321: "soffice.bin", 654: "chat"})
    calls = []
    commands(monkeypatch, {SWAY: sway_tree(focused_title="Plan " + "x" * 300)}, calls=calls)
    assert platform.active_window() == platform.ActiveWindow("soffice.bin", "Plan")
    assert calls.count(SWAY) == 2
    assert not any(args[0] == "xdotool" for args in calls)


@pytest.mark.parametrize("tree", [
    "not json",
    json.dumps([]),
    # A focused workspace has no window.
    json.dumps({"type": "root", "nodes": [{"type": "workspace", "focused": True, "name": "1"}]}),
    sway_tree(focused_extra={"visible": False}),
    sway_tree(focused_pid=0),
    sway_tree(focused_extra={"name": None}),
])
def test_sway_malformed_or_windowless_focus_is_unknown(monkeypatch, tree):
    wayland(monkeypatch, "sway", backend="sway", SWAYSOCK="/run/user/1000/sway-ipc.sock")
    fake_psutil(monkeypatch, {321: "soffice.bin", 0: "x"})
    commands(monkeypatch, {SWAY: tree})
    assert platform.active_window() == UNKNOWN


def test_sway_focus_change_lock_and_missing_socket_are_unknown(monkeypatch):
    wayland(monkeypatch, "sway", backend="sway", SWAYSOCK="/run/user/1000/sway-ipc.sock")
    fake_psutil(monkeypatch, {321: "soffice.bin"})
    commands(monkeypatch, {SWAY: [sway_tree(), sway_tree(focused_title="Other")]})
    assert platform.active_window() == UNKNOWN

    commands(monkeypatch, {SWAY: sway_tree()}, unlocked=False)
    assert platform.active_window() == UNKNOWN

    commands(monkeypatch, {SWAY: subprocess.TimeoutExpired("swaymsg", 1)})
    assert platform.active_window() == UNKNOWN

    monkeypatch.delenv("SWAYSOCK")
    forbid_commands(monkeypatch)
    assert platform.active_window() == UNKNOWN
    assert platform.foreground_capture_status()["reason"] == "backend_does_not_match_desktop"


# --- KDE Plasma (KWin) via kdotool ------------------------------------------------------------

KID = "{0f0e8c1c-2b8d-4b5e-9a65-8f8a3c1d2e4f}"


def test_kde_kdotool_reads_active_window(monkeypatch):
    wayland(monkeypatch, "KDE", backend="kde")
    fake_psutil(monkeypatch, {900: "okular"})
    calls = []
    commands(monkeypatch, {
        ("kdotool", "getactivewindow"): KID,
        ("kdotool", "getwindowpid", KID): "900",
        ("kdotool", "getwindowname", KID): "Contract.pdf — Okular",
    }, calls=calls)
    assert platform.active_window() == platform.ActiveWindow("okular", "Contract.pdf — Okular")
    assert calls.count(("kdotool", "getactivewindow")) == 2
    assert not any(args[0] == "xdotool" for args in calls)


@pytest.mark.parametrize("table", [
    {("kdotool", "getactivewindow"): "not-a-window-id"},
    {("kdotool", "getactivewindow"): [KID, "{11111111-2b8d-4b5e-9a65-8f8a3c1d2e4f}"],
     ("kdotool", "getwindowpid", KID): "900", ("kdotool", "getwindowname", KID): "A"},
    {("kdotool", "getactivewindow"): KID, ("kdotool", "getwindowpid", KID): "-1",
     ("kdotool", "getwindowname", KID): "A"},
    {("kdotool", "getactivewindow"): subprocess.CalledProcessError(1, "kdotool")},
])
def test_kde_bad_output_or_switch_is_unknown(monkeypatch, table):
    wayland(monkeypatch, "KDE", backend="kde")
    fake_psutil(monkeypatch, {900: "okular"})
    commands(monkeypatch, table)
    assert platform.active_window() == UNKNOWN


# --- GNOME (Mutter) via the Window Calls Shell extension ---------------------------------------

GNOME_LIST = ("busctl", "--user", "--json=short", "call", "org.gnome.Shell",
              "/org/gnome/Shell/Extensions/Windows", "org.gnome.Shell.Extensions.Windows", "List")


def gnome_title(wid):
    return ("busctl", "--user", "--json=short", "call", "org.gnome.Shell",
            "/org/gnome/Shell/Extensions/Windows", "org.gnome.Shell.Extensions.Windows",
            "GetTitle", "u", str(wid))


def busctl_string(value):
    return json.dumps({"type": "s", "data": [value]})


def gnome_windows(*focus_ids):
    return busctl_string(json.dumps([
        {"id": 11, "pid": 501, "wm_class": "firefox", "focus": 11 in focus_ids},
        {"id": 12, "pid": 502, "wm_class": "Signal", "focus": 12 in focus_ids},
    ]))


def test_gnome_window_calls_reads_only_the_focused_title(monkeypatch):
    wayland(monkeypatch, "ubuntu:GNOME", backend="gnome")
    fake_psutil(monkeypatch, {501: "firefox", 502: "signal-desktop"})
    calls = []
    commands(monkeypatch, {GNOME_LIST: gnome_windows(11),
                           gnome_title(11): busctl_string("Invoice 42 — Mozilla Firefox")}, calls=calls)
    assert platform.active_window() == platform.ActiveWindow("firefox", "Invoice 42 — Mozilla Firefox")
    assert gnome_title(12) not in calls


@pytest.mark.parametrize("listing", [
    gnome_windows(),           # nothing focused (e.g. the overview)
    gnome_windows(11, 12),     # ambiguous
    busctl_string("not json"),
    json.dumps({"type": "s", "data": []}),
    subprocess.CalledProcessError(1, "busctl"),  # extension not installed
])
def test_gnome_missing_extension_or_ambiguous_focus_is_unknown(monkeypatch, listing):
    wayland(monkeypatch, "GNOME", backend="gnome")
    fake_psutil(monkeypatch, {501: "firefox", 502: "signal-desktop"})
    commands(monkeypatch, {GNOME_LIST: listing, gnome_title(11): busctl_string("A"),
                           gnome_title(12): busctl_string("B")})
    assert platform.active_window() == UNKNOWN


def test_gnome_title_change_between_samples_is_unknown(monkeypatch):
    wayland(monkeypatch, "GNOME", backend="gnome")
    fake_psutil(monkeypatch, {501: "firefox"})
    commands(monkeypatch, {GNOME_LIST: gnome_windows(11),
                           gnome_title(11): [busctl_string("A"), busctl_string("B")]})
    assert platform.active_window() == UNKNOWN
