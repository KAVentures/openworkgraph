from __future__ import annotations

import ctypes
import json
import os
import math
import platform as _platform
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass

from shared.work_text_context import cut_at_word

@dataclass
class ActiveWindow:
    app: str
    title: str


def wait(seconds: float) -> None:
    """Sleep. On a Mac this must be used between looks at the front app, from the main thread."""
    if sys.platform == "darwin":
        # macOS only updates which app is in front while the program's run loop runs.
        from Foundation import NSDate, NSRunLoop  # type: ignore
        until = time.monotonic() + seconds
        NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(seconds))
        seconds = until - time.monotonic()
    time.sleep(max(0.0, seconds))


def _macos_active_window() -> ActiveWindow:
    """Native AppKit + Accessibility, never AppleScript/System Events.

    NSWorkspace gives the frontmost app without an Automation entitlement.
    AXFocusedWindow/AXTitle require Accessibility approval, and must not read
    typed values, password fields or other contents. If AX is not permitted,
    retain the app name and omit its window title instead of reporting Unknown.
    """
    try:
        from AppKit import NSWorkspace  # type: ignore
        current = NSWorkspace.sharedWorkspace().frontmostApplication()
        if current is None:
            return ActiveWindow("Unknown", "")
        app = str(current.localizedName() or "Unknown")
        pid = int(current.processIdentifier())
    except Exception:
        return ActiveWindow("Unknown", "")

    try:
        import ApplicationServices as AX  # type: ignore
        if not AX.AXIsProcessTrusted():
            return ActiveWindow(app, "")
        root = AX.AXUIElementCreateApplication(pid)
        status, focused = AX.AXUIElementCopyAttributeValue(root, "AXFocusedWindow", None)
        if status != 0 or focused is None:
            return ActiveWindow(app, "")
        status, value = AX.AXUIElementCopyAttributeValue(focused, "AXTitle", None)
        if status == 0 and value is not None:
            return ActiveWindow(app, cut_at_word(str(value).strip(), 240))
    except Exception:
        pass
    return ActiveWindow(app, "")


_STORE_APP_FRAME = "applicationframehost.exe"


def windows_store_app(hwnd: int, app: str, process_name) -> str:
    """The app inside a Store app window. Windows shows every one of them in a frame owned by one shared program."""
    if app.lower() != _STORE_APP_FRAME:
        return app
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    found: list[str] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def visit(child, _lparam):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(child, ctypes.byref(pid))
        name = process_name(int(pid.value)) if pid.value else ""
        if name and name.lower() != _STORE_APP_FRAME and not name.startswith("pid:"):
            found.append(name)
            return False
        return True

    user32.EnumChildWindows(hwnd, visit, 0)
    return found[0] if found else app


def _windows_process_name(pid: int) -> str:
    try:
        import psutil  # optional
        return str(psutil.Process(pid).name() or "") or f"pid:{pid}"
    except Exception:
        return f"pid:{pid}"


def _windows_active_window() -> ActiveWindow:
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:  # between two windows, or behind the lock screen or a permission prompt
            return ActiveWindow("Unknown", "")
        length = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        app = _windows_process_name(int(pid.value))
        try:
            app = windows_store_app(hwnd, app, _windows_process_name)
        except Exception:
            pass
        return ActiveWindow(app, title)
    except Exception:
        return ActiveWindow("Unknown", "")


def _linux_x11_session() -> bool:
    # XWayland only sees a subset of a Wayland desktop. Do not silently
    # present it as complete foreground coverage.
    session = os.environ.get("XDG_SESSION_TYPE", "").strip().lower()
    return bool(os.environ.get("DISPLAY")) and session in {"", "x11"} and not os.environ.get("WAYLAND_DISPLAY")


def _linux_command(*args: str) -> str:
    return subprocess.check_output(list(args), text=True, timeout=1,
                                   stderr=subprocess.DEVNULL).strip()


def _linux_locked() -> bool | None:
    """Only trust logind's own session. An inactive session counts as locked."""
    try:
        text = _linux_command("loginctl", "show-session", "self", "-p", "Active", "-p", "LockedHint")
        fields = dict(line.split("=", 1) for line in text.splitlines())
        if fields.get("Active") == "no" or fields.get("LockedHint") == "yes":
            return True
        if fields.get("Active") == "yes" and fields.get("LockedHint") == "no":
            return False
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


def _stable_wayland_window(sample) -> ActiveWindow:
    """Two identical (pid, window id, title) samples around a process lookup.

    ``sample`` returns None for anything malformed. Any focus change, unknown
    lock state or failed lookup fails closed.
    """
    unknown = ActiveWindow("Unknown", "")
    if _linux_locked() is not False:
        return unknown
    try:
        import psutil

        first = sample()
        if first is None:
            return unknown
        app = psutil.Process(first[0]).name()
        if not app or sample() != first or _linux_locked() is not False:
            return unknown
        return ActiveWindow(app[:240], cut_at_word(first[2].strip(), 240))
    except Exception:
        return unknown


def _valid_pid(pid) -> bool:
    return type(pid) is int and 0 < pid < 2**31


def _hyprland_active_window() -> ActiveWindow:
    """Opt-in Hyprland IPC. Do not query the workspace tree or background tabs."""
    if (os.getenv("OWG_WAYLAND_BACKEND") != "hyprland"
            or os.getenv("XDG_SESSION_TYPE") != "wayland"
            or not os.getenv("WAYLAND_DISPLAY")
            or not os.getenv("HYPRLAND_INSTANCE_SIGNATURE")):
        return ActiveWindow("Unknown", "")

    def focused():
        window = json.loads(_linux_command("hyprctl", "-j", "activewindow"))
        if not isinstance(window, dict) or window.get("mapped") is not True:
            return None
        if window.get("hidden") is not False:
            return None
        pid, address, title = window.get("pid"), window.get("address"), window.get("title")
        if not _valid_pid(pid):
            return None
        if not isinstance(address, str) or not address or not isinstance(title, str):
            return None
        return pid, address, title

    return _stable_wayland_window(focused)


def _sway_focused():
    """The focused view from ``swaymsg -t get_tree``.

    Sway has no request for only the focused window, so the tree is parsed in
    memory and everything except the focused view is discarded at once.
    XWayland views appear in the same tree and are handled identically.
    """
    tree = json.loads(_linux_command("swaymsg", "-t", "get_tree", "-r"))
    stack = [tree]
    found = []
    while stack:
        node = stack.pop()
        if not isinstance(node, dict):
            return None
        if node.get("focused") is True:
            found.append(node)
        for key in ("nodes", "floating_nodes"):
            children = node.get(key, [])
            if not isinstance(children, list):
                return None
            stack.extend(children)
    if len(found) != 1:
        return None
    node = found[0]
    if node.get("type") not in {"con", "floating_con"} or node.get("visible") is not True:
        return None
    pid, ident, title = node.get("pid"), node.get("id"), node.get("name")
    if not _valid_pid(pid) or type(ident) is not int or not isinstance(title, str):
        return None
    return pid, ident, title


_KWIN_ID = re.compile(r"\{?[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\}?")


def _kde_focused():
    """KWin's active window through kdotool; the caller repeats the whole read."""
    wid = _linux_command("kdotool", "getactivewindow")
    if not _KWIN_ID.fullmatch(wid):
        return None
    pid = _linux_command("kdotool", "getwindowpid", wid)
    if not pid.isascii() or not pid.isdecimal() or not _valid_pid(int(pid)):
        return None
    return int(pid), wid, _linux_command("kdotool", "getwindowname", wid)


_GNOME_WINDOWS = ("busctl", "--user", "--json=short", "call", "org.gnome.Shell",
                  "/org/gnome/Shell/Extensions/Windows", "org.gnome.Shell.Extensions.Windows")


def _busctl_string(*args: str) -> str | None:
    reply = json.loads(_linux_command(*_GNOME_WINDOWS, *args))
    data = reply.get("data") if isinstance(reply, dict) and reply.get("type") == "s" else None
    if not isinstance(data, list) or len(data) != 1 or not isinstance(data[0], str):
        return None
    return data[0]


def _gnome_focused():
    """Mutter's focused window from the Window Calls GNOME Shell extension.

    Stock GNOME Shell offers no D-Bus call for this on Wayland. The listing
    carries no titles; only the focused window's title is requested.
    """
    listing = _busctl_string("List")
    windows = json.loads(listing) if listing is not None else None
    if not isinstance(windows, list):
        return None
    focused = [w for w in windows if isinstance(w, dict) and w.get("focus") is True]
    if len(focused) != 1:
        return None
    pid, ident = focused[0].get("pid"), focused[0].get("id")
    if not _valid_pid(pid) or type(ident) is not int or not 0 < ident < 2**32:
        return None
    title = _busctl_string("GetTitle", "u", str(ident))
    if title is None:
        return None
    return pid, ident, title


def _desktop_family() -> str:
    names = ":".join(os.getenv(k, "") for k in ("XDG_CURRENT_DESKTOP", "XDG_SESSION_DESKTOP", "DESKTOP_SESSION"))
    tokens = {t.strip().lower() for t in names.split(":") if t.strip()}
    # The compositors' own IPC variables are more reliable than the desktop
    # names, which a session started from a console may not set.
    if os.getenv("HYPRLAND_INSTANCE_SIGNATURE") or "hyprland" in tokens:
        return "hyprland"
    if os.getenv("SWAYSOCK") or "sway" in tokens:
        return "sway"
    if tokens & {"kde", "plasma", "plasmawayland"}:
        return "kde"
    if tokens & {"gnome", "gnome-classic", "gnome-wayland"}:
        return "gnome"
    return "other"


def _linux_session_type() -> str:
    if _linux_x11_session():
        return "x11"
    if os.getenv("WAYLAND_DISPLAY") or os.getenv("XDG_SESSION_TYPE", "").strip().lower() == "wayland":
        return "wayland"
    return "none"


# backend -> (desktop family, required environment, command, reader)
_WAYLAND_BACKENDS = {
    "hyprland": ("hyprland", "HYPRLAND_INSTANCE_SIGNATURE", "hyprctl", _hyprland_active_window),
    "sway": ("sway", "SWAYSOCK", "swaymsg", lambda: _stable_wayland_window(_sway_focused)),
    "kde": ("kde", None, "kdotool", lambda: _stable_wayland_window(_kde_focused)),
    "gnome": ("gnome", None, "busctl", lambda: _stable_wayland_window(_gnome_focused)),
}

_WAYLAND_HINTS = {
    "gnome": ("GNOME on Wayland does not let apps read the active window. To record window titles, install "
              "the Window Calls GNOME Shell extension and start OpenWorkGraph with OWG_WAYLAND_BACKEND=gnome, "
              "or sign in to a GNOME on Xorg session."),
    "kde": ("KDE Plasma on Wayland does not let apps read the active window directly. To record window "
            "titles, install kdotool and start OpenWorkGraph with OWG_WAYLAND_BACKEND=kde."),
    "sway": "To record window titles on Sway, start OpenWorkGraph with OWG_WAYLAND_BACKEND=sway.",
    "hyprland": "To record window titles on Hyprland, start OpenWorkGraph with OWG_WAYLAND_BACKEND=hyprland.",
    "other": ("This Wayland desktop has no supported way for OpenWorkGraph to read the active window. "
              "Window titles are not recorded."),
}


def _selected_wayland_backend() -> tuple[str, tuple | None, str]:
    """(backend name, entry, reason) — the entry is None unless it may be used."""
    name = os.getenv("OWG_WAYLAND_BACKEND", "").strip().lower()
    entry = _WAYLAND_BACKENDS.get(name)
    if entry is None:
        return name, None, "wayland_backend_not_selected"
    family, required, _command, _reader = entry
    matches = bool(os.getenv(required)) if required else _desktop_family() == family
    if os.getenv("XDG_SESSION_TYPE") != "wayland" or not os.getenv("WAYLAND_DISPLAY") or not matches:
        return name, None, "backend_does_not_match_desktop"
    return name, entry, ""


def _x11_app(wid: str) -> str:
    """The program's name, or the window's class when it states no process here (older apps, remote or boxed ones)."""
    pid = ""
    try:
        pid = _linux_command("xdotool", "getwindowpid", wid)
        if pid.isascii() and pid.isdecimal() and 0 < int(pid) <= 2**31 - 1:
            import psutil
            name = psutil.Process(int(pid)).name()
            if name:
                return name
    except Exception:
        pass
    try:
        name = _linux_command("xdotool", "getwindowclassname", wid)
        if name:
            return name
    except Exception:
        pass
    return f"pid:{pid}" if pid.isascii() and pid.isdecimal() and 0 < int(pid) <= 2**31 - 1 else ""


def _x11_title(title: str) -> str:
    """Older apps wrap letters outside Latin-1 in switches to and from UTF-8 (COMPOUND_TEXT)."""
    return title.replace("\x1b%G", "").replace("\x1b%@", "")


def _linux_active_window() -> ActiveWindow:
    if not _linux_x11_session():
        # XWayland is never queried on Wayland: it sees only some windows.
        _name, entry, _reason = _selected_wayland_backend()
        return entry[3]() if entry is not None else ActiveWindow("Unknown", "")
    try:
        wid = _linux_command("xdotool", "getactivewindow")
        if not wid.isascii() or not wid.isdecimal() or not 0 < int(wid) <= 2**32 - 1:
            return ActiveWindow("Unknown", "")
        app = _x11_app(wid)
        if not app:
            return ActiveWindow("Unknown", "")
        title = cut_at_word(_x11_title(_linux_command("xdotool", "getwindowname", wid)), 240)
        # Foreground may have changed between the independent X11 queries.
        if _linux_command("xdotool", "getactivewindow") != wid:
            return ActiveWindow("Unknown", "")
        return ActiveWindow(app[:240], title)
    except Exception:
        return ActiveWindow("Unknown", "")


def foreground_capture_status() -> dict:
    """Whether this Linux session lets the recorder read the active window.

    Reported in the collector heartbeat and capture-health evidence so a
    recorder that cannot see window titles never looks like it is recording
    them. Runs no compositor command; ``available`` True means a supported
    method is configured, and individual failed reads still count as
    ``active_window_unavailable``. Empty off Linux.
    """
    if _platform.system() != "Linux":
        return {}
    session = _linux_session_type()
    desktop = _desktop_family() if session == "wayland" else ("x11" if session == "x11" else "none")
    status = {"session_type": session, "desktop": desktop, "method": "none", "available": False,
              "reason": "", "message": "",
              # Wayland frames cannot come from XWayland, and never-record
              # windows cannot be located there to black them out.
              "screenshots": "available" if session == "x11" else "unavailable"}
    if session == "none":
        status.update(reason="no_display", message=(
            "The recorder cannot see a graphical desktop session (no DISPLAY or WAYLAND_DISPLAY). "
            "Window titles are not recorded."))
        return status
    if session == "x11":
        status["method"] = "xdotool"
        if shutil.which("xdotool") is None:
            status.update(reason="missing_command", message="Install xdotool to record window titles on X11.")
        else:
            status["available"] = True
        return status
    name, entry, reason = _selected_wayland_backend()
    if reason == "wayland_backend_not_selected":
        status.update(reason=reason, message=_WAYLAND_HINTS[desktop])
        return status
    if entry is None:
        status.update(reason=reason, method=name, message=(
            f"OWG_WAYLAND_BACKEND={name} does not match this desktop session, so window titles are not "
            f"recorded. {_WAYLAND_HINTS[desktop]}"))
        return status
    command = entry[2]
    status["method"] = "window-calls" if name == "gnome" else command
    if shutil.which(command) is None:
        status.update(reason="missing_command",
                      message=f"Install {command} to record window titles with OWG_WAYLAND_BACKEND={name}.")
        return status
    status["available"] = True
    return status


def _linux_idle_seconds() -> float | None:
    x11 = _linux_x11_session()
    value = _idle_from("xprintidle") if x11 else None
    if value is None and _desktop_family() == "gnome" and (x11 or _linux_session_type() == "wayland"):
        # GNOME says it on both X11 and Wayland, with nothing to install.
        return _idle_from("gdbus", "call", "--session", "--dest", "org.gnome.Mutter.IdleMonitor", "--object-path",
                          "/org/gnome/Mutter/IdleMonitor/Core", "--method", "org.gnome.Mutter.IdleMonitor.GetIdletime")
    return value


def _idle_from(*command: str) -> float | None:
    try:
        raw = _linux_command(*command).removeprefix("(uint64 ").removesuffix(",)")
        if not raw.isascii() or not raw.isdecimal() or len(raw) > 15:
            return None
        value = int(raw) / 1000
        return value if math.isfinite(value) else None
    except Exception:
        return None


def active_window() -> ActiveWindow:
    system = _platform.system()
    if system == "Darwin":
        return _macos_active_window()
    if system == "Windows":
        return _windows_active_window()
    return _linux_active_window() if system == "Linux" else ActiveWindow("Unknown", "")


def _macos_idle_seconds() -> float | None:
    try:
        import Quartz  # type: ignore

        value = Quartz.CGEventSourceSecondsSinceLastEventType(
            Quartz.kCGEventSourceStateCombinedSessionState, Quartz.kCGAnyInputEventType
        )
        return max(0.0, float(value))
    except Exception:
        return None


def _windows_idle_seconds() -> float | None:
    try:
        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

        info = LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return None
        now = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF
        return max(0.0, ((now - info.dwTime) & 0xFFFFFFFF) / 1000.0)
    except Exception:
        return None


def system_idle_seconds() -> float | None:
    """Seconds since the last keyboard/mouse input anywhere in the session.

    Read from the OS input clock, so it needs no Input Monitoring permission and
    never sees which keys were pressed. ``None`` when the platform cannot say
    (including unsupported Wayland/headless sessions); callers must not guess
    that the user is away. Linux uses GNOME's own clock, or xprintidle on X11.
    """
    system = _platform.system()
    if system == "Darwin":
        return _macos_idle_seconds()
    if system == "Windows":
        return _windows_idle_seconds()
    if system == "Linux":
        return _linux_idle_seconds()
    return None


class _SessionInfo(ctypes.Structure):
    """The start of Windows' WTSINFOEX, up to its lock flag."""
    _fields_ = [("level", ctypes.c_uint32), ("_padding", ctypes.c_uint32), ("session", ctypes.c_uint32),
                ("state", ctypes.c_int32), ("flags", ctypes.c_int32)]


def _windows_locked() -> bool | None:
    try:
        api = ctypes.windll.wtsapi32
        api.WTSQuerySessionInformationW.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int,
                                                    ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_uint32)]
        api.WTSFreeMemory.argtypes = [ctypes.c_void_p]
        data, size = ctypes.c_void_p(), ctypes.c_uint32()
        current_session, session_info_ex = 0xFFFFFFFF, 25
        if not api.WTSQuerySessionInformationW(None, current_session, session_info_ex, ctypes.byref(data), ctypes.byref(size)):
            return None
        try:
            if not data.value or size.value < ctypes.sizeof(_SessionInfo):
                return None
            info = _SessionInfo.from_address(data.value)
            return {0: True, 1: False}.get(info.flags) if info.level == 1 else None
        finally:
            api.WTSFreeMemory(data)
    except Exception:
        return None


def screen_locked() -> bool | None:
    """True while the session is locked or switched away from the console."""
    if _platform.system() == "Windows":
        return _windows_locked()
    if _platform.system() == "Linux":
        return _linux_locked()
    if _platform.system() != "Darwin":
        return None
    try:
        import Quartz  # type: ignore

        session = Quartz.CGSessionCopyCurrentDictionary()
        if not session:
            return None
        if bool(session.get("CGSSessionScreenIsLocked", False)):
            return True
        on_console = session.get("kCGSSessionOnConsoleKey")
        return False if on_console is None else not bool(on_console)
    except Exception:
        return None
