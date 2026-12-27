"""Where never-record windows sit on screen, so full screen capture can mask them.

Full screen capture saves every monitor. The focused window is checked against
the never-record lists before capture, but a never-record app can still be
visible elsewhere: on another monitor or beside the focused window. This module
lists on-screen windows with their bounds in desktop coordinates (the space
``mss`` monitors use) and picks those the never-record lists exclude, so the
capture can black them out before the image is saved or read by OCR.

Window positions are available on macOS (Quartz window list), Windows
(EnumWindows) and X11 (wmctrl or xdotool). Wayland does not expose other
applications' windows; there the status is ``unavailable`` and only the focused
window is checked, which the event records.
"""
from __future__ import annotations

import ctypes
import os
import platform as _platform
import subprocess
from dataclasses import dataclass
from typing import Any, Iterable

MAX_WINDOWS = 256


@dataclass(frozen=True)
class VisibleWindow:
    app: str
    title: str
    left: int
    top: int
    width: int
    height: int


def _window(app: Any, title: Any, left: Any, top: Any, width: Any, height: Any) -> VisibleWindow | None:
    try:
        box = [int(round(float(v))) for v in (left, top, width, height)]
    except (TypeError, ValueError, OverflowError):
        return None
    if box[2] <= 0 or box[3] <= 0:
        return None
    return VisibleWindow(str(app or "")[:240], str(title or "")[:240], *box)


def from_quartz(entries: Iterable[Any]) -> list[VisibleWindow]:
    """Normal-layer windows from ``CGWindowListCopyWindowInfo`` (points)."""
    windows: list[VisibleWindow] = []
    for entry in entries:
        try:
            if int(entry.get("kCGWindowLayer", 0)) != 0:
                continue
            bounds = entry.get("kCGWindowBounds") or {}
            item = _window(entry.get("kCGWindowOwnerName"), entry.get("kCGWindowName"),
                           bounds.get("X"), bounds.get("Y"), bounds.get("Width"), bounds.get("Height"))
        except (AttributeError, TypeError, ValueError):
            continue
        if item is not None:
            windows.append(item)
    return windows[:MAX_WINDOWS]


def parse_wmctrl(output: str, process_name=None) -> list[VisibleWindow]:
    """``wmctrl -lpGx``: id desktop pid x y width height wm_class host title.

    The app is matched as the process name plus WM_CLASS: many X clients do
    not publish a pid, but nearly all set a class such as ``signal.Signal``.
    """
    windows: list[VisibleWindow] = []
    for line in output.splitlines():
        parts = line.split(None, 9)
        if len(parts) < 9:
            continue
        pid, wm_class = parts[2], parts[7]
        process = process_name(int(pid)) if process_name and pid.isdecimal() and int(pid) > 0 else ""
        app = " ".join(value for value in (process, "" if wm_class == "N/A" else wm_class) if value)
        item = _window(app, parts[9] if len(parts) > 9 else "", *parts[3:7])
        if item is not None:
            windows.append(item)
    return windows[:MAX_WINDOWS]


def _process_name(pid: int) -> str:
    try:
        import psutil

        return str(psutil.Process(pid).name() or "")
    except Exception:
        return f"pid:{pid}"


def _names():
    """Process names cached for one listing only: a pid can be reused later."""
    cache: dict[int, str] = {}

    def name(pid: int) -> str:
        if pid not in cache:
            cache[pid] = _process_name(pid)
        return cache[pid]

    return name


def _macos() -> list[VisibleWindow]:
    import Quartz  # type: ignore

    options = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
    return from_quartz(Quartz.CGWindowListCopyWindowInfo(options, Quartz.kCGNullWindowID) or [])


def _windows() -> list[VisibleWindow]:
    from ctypes import wintypes

    from .platform import windows_store_app

    user32 = ctypes.windll.user32
    found: list[VisibleWindow] = []
    process_name = _names()

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _lparam):
        if len(found) >= MAX_WINDOWS:
            return False
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        rect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        app = process_name(int(pid.value))
        try:
            app = windows_store_app(hwnd, app, process_name)
        except Exception:
            pass
        item = _window(app, buffer.value, rect.left, rect.top,
                       rect.right - rect.left, rect.bottom - rect.top)
        if item is not None:
            found.append(item)
        return True

    user32.EnumWindows(visit, 0)
    return found


def _run(*args: str) -> str:
    return subprocess.check_output(list(args), text=True, timeout=2, stderr=subprocess.DEVNULL)


def _x11() -> list[VisibleWindow]:
    process_name = _names()
    try:
        return parse_wmctrl(_run("wmctrl", "-lpGx"), process_name)
    except (OSError, subprocess.SubprocessError):
        pass
    windows: list[VisibleWindow] = []
    for wid in _run("xdotool", "search", "--onlyvisible", "--name", "").split()[:MAX_WINDOWS]:
        if not wid.isdecimal():
            continue
        try:
            geometry = dict(line.split("=", 1) for line in _run("xdotool", "getwindowgeometry", "--shell", wid).split()
                            if "=" in line)
            title = _run("xdotool", "getwindowname", wid).strip()
        except (OSError, subprocess.SubprocessError, ValueError):
            continue
        try:
            # Many X clients publish no pid; keep the window for title matching.
            pid = _run("xdotool", "getwindowpid", wid).strip()
        except (OSError, subprocess.SubprocessError):
            pid = ""
        item = _window(process_name(int(pid)) if pid.isdecimal() else "", title,
                       geometry.get("X"), geometry.get("Y"), geometry.get("WIDTH"), geometry.get("HEIGHT"))
        if item is not None:
            windows.append(item)
    return windows


def _x11_session() -> bool:
    session = os.environ.get("XDG_SESSION_TYPE", "").strip().lower()
    return bool(os.environ.get("DISPLAY")) and session in {"", "x11"} and not os.environ.get("WAYLAND_DISPLAY")


def visible_windows() -> tuple[list[VisibleWindow] | None, str]:
    """On-screen windows and a status: ``listed``, ``unavailable`` or ``failed``."""
    system = _platform.system()
    try:
        if system == "Darwin":
            return _macos(), "listed"
        if system == "Windows":
            return _windows(), "listed"
        if system == "Linux" and _x11_session():
            return _x11(), "listed"
    except Exception:
        return None, "failed"
    return None, "unavailable"


def never_record_windows(cfg: dict[str, Any], windows: Iterable[VisibleWindow]) -> list[VisibleWindow]:
    """The windows the user's never-record lists (and built-in defaults) exclude."""
    from .privacy import should_exclude

    apps = cfg.get("excluded_apps") or []
    patterns = cfg.get("excluded_title_patterns") or []
    return [w for w in windows if should_exclude(w.app, w.title, apps, patterns)]


__all__ = ["MAX_WINDOWS", "VisibleWindow", "from_quartz", "never_record_windows", "parse_wmctrl", "visible_windows"]
