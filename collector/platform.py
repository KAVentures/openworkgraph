from __future__ import annotations

import ctypes
import os
import math
import platform as _platform
import subprocess
from dataclasses import dataclass

from shared.work_text_context import cut_at_word

@dataclass
class ActiveWindow:
    app: str
    title: str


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


def _windows_active_window() -> ActiveWindow:
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        length = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        app = f"pid:{pid.value}"
        try:
            import psutil  # optional
            app = psutil.Process(pid.value).name()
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


def _linux_active_window() -> ActiveWindow:
    if not _linux_x11_session():
        return ActiveWindow("Unknown", "")
    try:
        wid = _linux_command("xdotool", "getactivewindow")
        if not wid.isascii() or not wid.isdecimal() or not 0 < int(wid) <= 2**32 - 1:
            return ActiveWindow("Unknown", "")
        pid = _linux_command("xdotool", "getwindowpid", wid)
        if not pid.isascii() or not pid.isdecimal() or not 0 < int(pid) <= 2**31 - 1:
            return ActiveWindow("Unknown", "")
        app = f"pid:{pid}"
        try:
            import psutil
            app = psutil.Process(int(pid)).name() or app
        except Exception:
            pass
        title = _linux_command("xdotool", "getwindowname", wid)[:240]
        # Foreground may have changed between the independent X11 queries.
        if _linux_command("xdotool", "getactivewindow") != wid:
            return ActiveWindow("Unknown", "")
        return ActiveWindow(app[:240], title)
    except Exception:
        return ActiveWindow("Unknown", "")


def _linux_idle_seconds() -> float | None:
    if not _linux_x11_session():
        return None
    try:
        raw = _linux_command("xprintidle")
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
    that the user is away. Linux X11 uses optional xprintidle.
    """
    system = _platform.system()
    if system == "Darwin":
        return _macos_idle_seconds()
    if system == "Windows":
        return _windows_idle_seconds()
    if system == "Linux":
        return _linux_idle_seconds()
    return None


def screen_locked() -> bool | None:
    """True while the session is locked or switched away from the console."""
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
