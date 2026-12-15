from __future__ import annotations

"""Best-effort local business-object context for the foreground step.

No message/page bodies or file contents are persisted. File bytes are read only
to compute local fingerprints. The collector may retain a
selected Outlook subject + sent time on Windows, a document path + SHA-256
fingerprint, and (on Windows) the active browser hostname / object reference.
macOS uses native Accessibility for file pointers and relies on the optional
browser sensor or authorized source connectors for browser/message detail.
"""

import hashlib
import os
import platform
import re
import stat as statmod
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from urllib.request import url2pathname

from shared.core.browser_utils import is_browser_app
from shared.core.resource_references import resource_reference_from_url
from shared.work_text_context import cut_at_word
from server.local_reference_lookup import remember_file_reference

_CACHE_LOCK = threading.RLock()
_CACHE: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}
_FILE_HASH_CACHE: dict[tuple[str, int, int, int, int, int], str] = {}
_PRIVATE = re.compile(r"\b(?:incognito|inprivate|private browsing|private window)\b", re.I)


def _mac_ax_document(expected_app: str, expected_title: str) -> str:
    """Read the observed foreground window's document pointer via Accessibility.

    No Apple Events, control values, browser URLs or message selection are read.
    Refuse a pointer if the foreground identity changed during the lookup.
    """
    try:
        from AppKit import NSWorkspace  # type: ignore
        import ApplicationServices as AX  # type: ignore

        if not AX.AXIsProcessTrusted():
            return ""
        workspace = NSWorkspace.sharedWorkspace()
        current = workspace.frontmostApplication()
        if current is None or str(current.localizedName() or "Unknown") != expected_app:
            return ""
        pid = int(current.processIdentifier())
        root = AX.AXUIElementCreateApplication(pid)

        def focused_title():
            status, window = AX.AXUIElementCopyAttributeValue(root, "AXFocusedWindow", None)
            if status != 0 or window is None:
                return None, ""
            status, value = AX.AXUIElementCopyAttributeValue(window, "AXTitle", None)
            title = cut_at_word(str(value).strip(), 240) if status == 0 and value is not None else ""
            return window, title

        window, title = focused_title()
        if window is None or title != expected_title:
            return ""
        status, value = AX.AXUIElementCopyAttributeValue(window, "AXDocument", None)
        if status != 0 or not value:
            return ""
        # Re-observe the same app, focused window and title. An unrelated
        # foreground document must not be attributed to the earlier snapshot.
        latest = workspace.frontmostApplication()
        if latest is None or int(latest.processIdentifier()) != pid:
            return ""
        after_window, after_title = focused_title()
        if after_window != window or after_title != title:
            return ""
        return str(value)
    except Exception:
        return ""


def _file_path_from_document(value: str) -> str:
    raw = str(value or "").strip()
    if raw.startswith("file://"):
        try:
            parsed = urlsplit(raw)
            # A document pointer must be a local file. Never turn a remote
            # file://host/share URL into a network fetch during fingerprinting.
            if parsed.scheme != "file" or parsed.netloc not in {"", "localhost"}:
                return ""
            if parsed.query or parsed.fragment:
                return ""
            # URI paths use /C:/... even on Windows. url2pathname converts
            # the URI's native-drive syntax and percent escapes correctly;
            # unquote(parsed.path) alone produced a non-existent Windows path.
            return url2pathname(parsed.path)
        except (ValueError, TypeError):
            return ""
    return raw if raw and os.path.isabs(raw) else ""


def _file_version(info: os.stat_result) -> tuple[int, int, int, int, int]:
    """Identity and change indicators, not a proof of immutable file bytes."""
    if not statmod.S_ISREG(info.st_mode):
        raise ValueError("Document pointer is not a regular file")
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _require_file_version(path: str, expected: tuple[int, int, int, int, int]) -> None:
    if _file_version(os.stat(path, follow_symlinks=False)) != expected:
        raise ValueError("Document pointer changed during observation")


def _sha256_file(path: str, stat: os.stat_result) -> str:
    version = _file_version(stat)
    key = (path, *version)
    with _CACHE_LOCK:
        cached = _FILE_HASH_CACHE.get(key)
    if cached:
        _require_file_version(path, version)
        return cached

    # A resolved name can still be replaced between stat and open. On
    # platforms supporting them, no-follow/nonblocking flags also prevent
    # a substituted symlink or FIFO from causing an unintended read/block.
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(path, flags)
    try:
        if _file_version(os.fstat(fd)) != version:
            raise ValueError("Document changed before fingerprinting")
        digest = hashlib.sha256()
        remaining = version[2]
        while remaining:
            chunk = os.read(fd, min(1024 * 1024, remaining))
            if not chunk:
                raise ValueError("Document truncated during fingerprinting")
            digest.update(chunk)
            remaining -= len(chunk)
        if os.read(fd, 1) or _file_version(os.fstat(fd)) != version:
            raise ValueError("Document changed during fingerprinting")
        _require_file_version(path, version)
        value = digest.hexdigest()
    finally:
        os.close(fd)
    with _CACHE_LOCK:
        # Keep a modest bounded cache for alternating documents. Versions
        # include inode/creation-change time as well as size/mtime.
        if len(_FILE_HASH_CACHE) >= 32:
            _FILE_HASH_CACHE.pop(next(iter(_FILE_HASH_CACHE)))
        _FILE_HASH_CACHE[key] = value
    return value


def _is_explicit_network_path(path: str) -> bool:
    # Reject UNC/device namespace paths before resolving/opening them.
    # This cannot identify every remotely backed mounted filesystem.
    return path.startswith(("//", "\\\\"))


def _file_reference(path: str) -> dict[str, Any] | None:
    try:
        candidate = Path(path).expanduser()
        if not candidate.is_absolute() or _is_explicit_network_path(str(candidate)):
            return None
        canonical = str(candidate.resolve(strict=True))
        if _is_explicit_network_path(canonical):
            return None
        stat = os.stat(canonical, follow_symlinks=False)
        version = _file_version(stat)
        fingerprint = _sha256_file(canonical, stat)
        # Also recheck the original document pointer, including a symlink
        # or parent directory that could have changed during fingerprinting.
        if str(candidate.resolve(strict=True)) != canonical:
            return None
        _require_file_version(canonical, version)
        ref = "owg:f:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]
        remember_file_reference(
            ref,
            path=canonical,
            sha256=fingerprint,
            size=stat.st_size,
            mtime_ns=stat.st_mtime_ns,
        )
        return {
            "file_ref": ref,
            "path": canonical,
            "sha256": fingerprint,
            "size": int(stat.st_size),
            "mtime_ns": int(stat.st_mtime_ns),
            "contents_stored": False,
        }
    except (OSError, ValueError, TypeError, RuntimeError, OverflowError):
        return None


def _windows_active_object(progid: str):
    try:
        import win32com.client  # type: ignore

        return win32com.client.GetActiveObject(progid)
    except Exception:
        return None


def _windows_outlook_selection() -> dict[str, Any] | None:
    app = _windows_active_object("Outlook.Application")
    if app is None:
        return None
    try:
        selection = app.ActiveExplorer().Selection
        if selection.Count < 1:
            return None
        item = selection.Item(1)
        subject = cut_at_word(str(item.Subject or "").strip(), 300)
        sent = str(item.SentOn or "").strip()[:120]
        if not subject:
            return None
        return {
            "kind": "outlook_message",
            "subject": subject,
            "sent_at": sent,
            "body_stored": False,
        }
    except Exception:
        return None


def _windows_office_path(app: str) -> str:
    low = app.casefold()
    checks = []
    if "excel" in low:
        checks.append(("Excel.Application", lambda obj: obj.ActiveWorkbook.FullName))
    if "word" in low:
        checks.append(("Word.Application", lambda obj: obj.ActiveDocument.FullName))
    if "powerpoint" in low:
        checks.append(("PowerPoint.Application", lambda obj: obj.ActivePresentation.FullName))
    for progid, getter in checks:
        obj = _windows_active_object(progid)
        if obj is None:
            continue
        try:
            return str(getter(obj) or "")
        except Exception:
            pass
    return ""


def _windows_browser_url(title: str) -> str:
    if _PRIVATE.search(title or ""):
        return ""
    try:
        import ctypes
        import uiautomation as auto  # type: ignore

        hwnd = ctypes.windll.user32.GetForegroundWindow()
        with auto.UIAutomationInitializerInThread():
            root = auto.ControlFromHandle(hwnd)
            if root is None:
                return ""
            # Check the UIAutomation window/control names as well as the collector
            # title so Chromium's Incognito/InPrivate indicator cannot be missed
            # merely because a title normalization layer changed the window title.
            try:
                if _PRIVATE.search(str(root.Name or "")):
                    return ""
            except Exception:
                return ""
            root_rect = root.BoundingRectangle
            candidates: list[tuple[float, str]] = []
            stack = [(root, 0)]
            while stack:
                control, depth = stack.pop()
                if depth > 7:
                    continue
                try:
                    if (
                        str(control.ControlTypeName or "") == "EditControl"
                        and not bool(control.IsPassword)
                    ):
                        value = str(control.GetValuePattern().Value or "").strip()
                        if value.startswith(("http://", "https://")):
                            rect = control.BoundingRectangle
                            relative = max(
                                0.0, float(rect.top) - float(root_rect.top)
                            )
                            candidates.append((relative, value))
                    for child in control.GetChildren() or []:
                        stack.append((child, depth + 1))
                except Exception:
                    continue
            return min(candidates, key=lambda pair: pair[0])[1] if candidates else ""
    except Exception:
        return ""


def _browser_context(app: str, title: str) -> dict[str, Any]:
    try:
        from server.browser_signal_settings import load_settings

        settings = load_settings()
    except Exception:
        settings = {"business_object_references": False}
    system = platform.system()
    if system == "Windows":
        raw = _windows_browser_url(title)
    else:
        raw = ""
    if not raw:
        return {}
    try:
        parsed = urlsplit(raw)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return {}
        host = parsed.hostname.lower().rstrip(".")
    except Exception:
        return {}
    out: dict[str, Any] = {
        "page": {"hostname": host},
        "privacy": {
            "url_query": False,
            "url_fragment": False,
            "page_contents": False,
        },
        "browser_context_source": "native_active_url",
    }
    if settings.get("business_object_references"):
        reference = resource_reference_from_url(
            raw, include_locator=False, remember_locator=True
        )
        if reference:
            out["resource_reference"] = reference
    return out


def capture_business_context(app: str, title: str) -> dict[str, Any]:
    key = (str(app or ""), str(title or ""))
    now = time.monotonic()
    # Native file and message pointers are not identified by a window
    # title: two workbooks/messages may have identical display titles.
    # Re-observe their pointer each time; only stable file bytes are cached.
    browser = is_browser_app(key[0])
    if browser:
        with _CACHE_LOCK:
            cached = _CACHE.get(key)
            if cached and now - cached[0] < 1.25:
                return dict(cached[1])

    low = key[0].casefold()
    result: dict[str, Any] = {}
    try:
        if browser:
            result = _browser_context(*key)
        elif "outlook" in low and platform.system() == "Windows":
            result["message_reference"] = _windows_outlook_selection()
        if not browser and not result.get("message_reference"):
            if platform.system() == "Windows":
                path = _windows_office_path(key[0])
            elif platform.system() == "Darwin":
                path = _file_path_from_document(_mac_ax_document(*key))
            else:
                path = ""
            if path:
                reference = _file_reference(path)
                if reference:
                    result["file_reference"] = reference
    except Exception:
        result = {}

    result = {
        key: value
        for key, value in result.items()
        if value not in (None, "", {}, [])
    }
    if browser:
        with _CACHE_LOCK:
            _CACHE.clear()
            _CACHE[key] = (now, result)
    return dict(result)


__all__ = ["capture_business_context"]
