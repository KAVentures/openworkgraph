from __future__ import annotations

import argparse
import json
import os
import signal
import sqlite3
import time
import uuid
import queue
import sys
import threading
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from . import screen_capture, visible_windows
from .platform import active_window, foreground_capture_status, screen_locked, system_idle_seconds, wait
from .accessibility import element_at_position
from .interactions import (
    InteractionSensor,
    KeyboardActivitySensor,
    ActivityTracker,
    RawInteraction,
    RawClipboardAction,
    clipboard_change_token,
    capture_depth_signals,
    interactive_target,
)
from .screen_text import ScreenReader
from .privacy import should_exclude, title_for_mode
from .identity import load_or_create_identity
from .outbox import EventOutbox
from .boundaries import document_key, document_boundary_candidate
from .business_context import capture_business_context
from .instance_lock import EXIT_ALREADY_RUNNING, CollectorLock
from .permissions import missing as missing_permissions, sensor_permissions
from shared.capture_files import trim_pictures
from shared.config_file import EXCLUDE_EVERYTHING, ConfigRead, read_config_fail_closed
from shared.core.browser_utils import is_browser_app, normalized_browser_title
from shared.core.browser_privacy import host_is_excluded
from shared.core.private_browsing import excluded_evidence_record, explicit_surface_exclusion_reason
from shared.core.sensitive_identifiers import sanitize_event_identifiers
from shared.recording_limits import screens_allowed
from shared.evidence_deletion import (
    DeletionStateUnavailable, event_intersects_deleted_range,
    local_evidence_write_lock, read_state as read_deletion_state,
)

ROOT = Path(__file__).resolve().parents[1]
LOCAL_DIR = Path(os.getenv("WORKFLOW_OBSERVER_DATA", ROOT / "data"))
LOCAL_DIR.mkdir(parents=True, exist_ok=True)
S_SCREEN = LOCAL_DIR / "screenshots"
S_SCREEN.mkdir(parents=True, exist_ok=True)
MAX_JSONL_BYTES = 32 * 1024 * 1024
STOP = False
CONFIRM_SECONDS = 1.0
TRIM_SECONDS = 120.0


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _occurred_at(occurred_mono: float) -> str:
    """Wall time of an input that happened at ``occurred_mono``.

    Interactions are persisted by a worker thread; stamping them when processed
    would shift them by however long the queue took.
    """
    if not occurred_mono:
        return utcnow()
    lag = max(0.0, time.monotonic() - float(occurred_mono))
    return (datetime.now(timezone.utc) - timedelta(seconds=lag)).isoformat()


def load_config(path: Path) -> dict:
    cfg = {
        "device_id": "",
        "organization_id": "",
        "actor_id": "",
        "backend_url": "http://127.0.0.1:8787",
        "poll_seconds": 2,
        "heartbeat_seconds": 5,
        "focus_checkpoint_seconds": 120,
        "capture_gap_seconds": 30,
        # "application_and_document": app changes plus debounced, noise-normalized
        # document changes within the same app. "application_only": app changes
        # only (titles of long spans go stale). "application_and_title": every raw
        # title change. "application" was the shipped default copied into every
        # config.json, so it follows the default rather than pinning old behavior.
        "change_detection": "application_and_document",
        "document_debounce_polls": 2,
        # A span ends after this long without any keyboard/mouse input anywhere,
        # or when the screen locks; the time until input returns is an away span.
        "away_detection_enabled": True,
        "away_after_seconds": 300,
        "screenshot_interval_seconds": 20,
        "screenshots_enabled": False,
        # Opt-in "full": every monitor at native resolution on span start, each
        # interaction and every screenshot_interval_seconds; stays on device.
        "screen_capture_mode": "off",
        "screen_text_ocr_enabled": False,
        # Ignored: screenshots never leave this device (sync strips the path).
        # Dropping the local path made the files impossible to delete.
        "upload_screenshots": False,
        "excluded_apps": ["1Password", "Bitwarden", "KeePass", "Keychain Access", "Messages", "iMessage", "WhatsApp", "Signal", "Telegram"],
        "excluded_title_patterns": ["password", "private", "incognito", "bank"],
        "excluded_browser_host_patterns": [],
        "window_title_mode": "full",
        "screen_interactions_enabled": True,
        "capture_clicks": True,
        "capture_scrolls": True,
        "scroll_min_interval_seconds": 1.25,
        "interaction_screenshots_enabled": False,
        "capture_ui_labels": True,
        "keyboard_activity_enabled": True,
        "clipboard_behavior_enabled": True,
        "clipboard_link_max_seconds": 7200,
        # Notice clipboard writes that no copy/cut shortcut explains (menu,
        # right-click, drag, apps) from the OS change counter; contents never read.
        "clipboard_write_detection_enabled": True,
        "activity_active_window_seconds": 5,
        "engaged_grace_seconds": 60,
    }
    _DEFAULT_LISTS.update({key: list(cfg[key]) for key in _LIVE_EXCLUSION_KEYS})
    read = read_config_fail_closed(path)
    cfg.update(read.values)
    _set_settings_file_state(cfg, read)
    if read.damaged:
        # Plain message instead of a JSON traceback; the recorder still starts,
        # with the never-record lists failing closed (see shared/config_file).
        print(read.status()["message"], file=sys.stderr, flush=True)
    return cfg


_DEFAULT_LISTS: dict[str, list[str]] = {}


def _set_settings_file_state(cfg: dict, read: ConfigRead) -> None:
    status = read.status()
    cfg["settings_file"] = status
    if read.damaged:
        # Unreadable settings never keep (or turn on) full screen capture.
        cfg["screen_capture_mode"] = "off"
        cfg["screen_text_ocr_enabled"] = False



_LIVE_EXCLUSION_KEYS = ("excluded_apps", "excluded_title_patterns", "excluded_browser_host_patterns")
# Full screen capture is a user choice that must also stop immediately when
# turned off, so it hot-reloads with the exclusions.
_LIVE_CAPTURE_KEYS = ("screen_capture_mode", "screen_text_ocr_enabled", "screenshot_interval_seconds", "screen_capture_max_gb")


def _privacy_config_stamp(path: Path) -> tuple[int, int, int, int, int]:
    info = path.stat()
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def refresh_live_exclusions(config_path: Path, cfg: dict, cache: dict) -> bool:
    """Refresh only the privacy exclusions that are safe to change while running.

    The collector intentionally keeps the rest of its configuration stable for a
    run.  The Privacy tab, however, promises that newly excluded apps/title
    patterns take effect before new evidence is persisted.  A cheap stat check is
    performed on each foreground poll and interaction snapshot; the file is read
    only when it changed.
    """
    try:
        stamp = _privacy_config_stamp(config_path)
    except Exception:
        return False
    if cache.get("stamp") == stamp:
        return False
    read = read_config_fail_closed(config_path)
    # A concurrent atomic replacement must not cache the previous
    # contents under the new version or apply an already stale read.
    if _privacy_config_stamp(config_path) != stamp:
        return False
    if read.damaged:
        # Keep the exclusions already in memory (the last ones read, or the
        # fail-closed ones from startup), and stop full screen capture. The
        # stamp is cached; a repaired or replaced file changes it.
        _set_settings_file_state(cfg, read)
        cache["stamp"] = stamp
        return True
    value = read.values
    for key in _LIVE_EXCLUSION_KEYS:
        raw = value.get(key)
        if isinstance(raw, list) and all(isinstance(item, str) for item in raw):
            cfg[key] = list(raw)
    cfg["screen_capture_mode"] = screen_capture.mode(value)
    cfg["screen_text_ocr_enabled"] = value.get("screen_text_ocr_enabled") is True
    cfg["screenshot_interval_seconds"] = screen_capture.interval_seconds(value)
    cfg["screen_capture_max_gb"] = screen_capture.max_bytes(value) / 1e9
    if EXCLUDE_EVERYTHING in (cfg.get("excluded_title_patterns") or []):
        # Repaired after starting without any readable lists: lists the file
        # does not set go back to their defaults.
        for key in _LIVE_EXCLUSION_KEYS:
            if not isinstance(value.get(key), list):
                cfg[key] = list(_DEFAULT_LISTS.get(key, []))
    _set_settings_file_state(cfg, read)
    cache["stamp"] = stamp
    return True


def _live_public_window(config_path: Path, cfg: dict, cache: dict, window=None) -> dict:
    refresh_live_exclusions(config_path, cfg, cache)
    return _public_window(window if window is not None else active_window(), cfg)


_SCREEN_MANIFESTS: dict[str, dict] = {}
_LAST_PICTURES = screen_capture.LastPictures()


def _save_screen_text(item: dict) -> None:
    from .clipboard.client import Client
    folder = Path(os.getenv("WORKFLOW_OBSERVER_AUTH_DIR", ROOT / "data" / "auth"))
    # Refused by the server unless saving screen text is on in Privacy.
    Client(os.getenv("WORKFLOW_OBSERVER_API", "http://127.0.0.1:8787"), folder).save(item)


_SCREEN_READER = ScreenReader(_save_screen_text)


def take_screen_manifest(event_id: str) -> dict | None:
    return _SCREEN_MANIFESTS.pop(event_id, None)


def _capture(event_id: str, cfg: dict, state: dict | None = None) -> str | None:
    """Full mode passes the config; the legacy call shape is kept otherwise."""
    if not screen_capture.full_mode(cfg):
        return screenshot(event_id)
    path = screenshot(event_id, cfg)
    manifest = _SCREEN_MANIFESTS.get(event_id)
    if path and manifest and state and cfg.get("screen_text_ocr_enabled"):
        _SCREEN_READER.add(manifest, str(state.get("app") or ""), str(state.get("window_title") or ""))
    return path


def _never_record_masks(cfg: dict | None) -> tuple[list, str]:
    """Never-record windows visible anywhere on screen, to black out of captures."""
    windows, status = visible_windows.visible_windows()
    if windows is None:
        return [], status
    return visible_windows.never_record_windows(cfg or {}, windows), status


def screenshot(event_id: str, cfg: dict | None = None) -> str | None:
    # A Wayland desktop cannot be grabbed through XWayland (frames are blank
    # or partial) and never-record windows cannot be located to black them
    # out, so no capture is taken. The capture status says so.
    if foreground_capture_status().get("session_type") == "wayland" or not screens_allowed():
        return None
    masks, mask_status = _never_record_masks(cfg)
    if screen_capture.full_mode(cfg):
        manifest = screen_capture.capture_all_monitors(
            event_id, S_SCREEN, mask_windows=masks, mask_status=mask_status, last=_LAST_PICTURES)
        if manifest is None:
            return None
        if (cfg or {}).get("screen_text_ocr_enabled"):
            manifest["ocr_status"] = "queued"
        _SCREEN_MANIFESTS[event_id] = manifest
        return manifest["images"][0]["path"]
    try:
        import mss
        from PIL import Image
        with mss.mss() as sct:
            monitor = sct.monitors[1]
            shot = sct.grab(monitor)
            image = Image.frombytes("RGB", shot.size, shot.rgb)
            screen_capture.mask_regions(image, monitor, masks)
            path = S_SCREEN / f"{event_id}.jpg"
            image.thumbnail((1600, 1000))
            image.save(path, format="JPEG", quality=70, optimize=True)
            return str(path)
    except Exception:
        return None


def _sanitize_existing_jsonl() -> None:
    """Rewrite legacy local evidence through the current storage sanitizer."""
    path = LOCAL_DIR / "events.jsonl"
    tmp = None
    try:
        with local_evidence_write_lock(LOCAL_DIR):
            if not path.is_file():
                return
            import tempfile
            fd, name = tempfile.mkstemp(prefix=path.name + "-", suffix=".tmp", dir=str(path.parent))
            tmp = Path(name)
            with os.fdopen(fd, "wb") as dst, path.open("rb") as src:
                for line in src:
                    try:
                        event = json.loads(line.decode("utf-8"))
                        if not isinstance(event, dict):
                            raise ValueError("Invalid auxiliary event")
                        safe = sanitize_event_identifiers(event)
                        dst.write((json.dumps(safe, ensure_ascii=False) + "\n").encode("utf-8"))
                    except (ValueError, TypeError, RecursionError, OverflowError):
                        # Unclassifiable pre-existing bytes must remain visible
                        # to deletion verification; never upload them as events.
                        # A line torn by a crash gets its newline back, so the
                        # next appended event is not joined onto it.
                        dst.write(line if line.endswith(b"\n") else line + b"\n")
                dst.flush()
                os.fsync(dst.fileno())
            os.replace(tmp, path)
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
    except Exception:
        try:
            if tmp is not None:
                tmp.unlink(missing_ok=True)
        except OSError:
            pass


def append_local(event: dict) -> None:
    """Append/rotate the auxiliary file while the caller owns its writer lock."""
    path = LOCAL_DIR / "events.jsonl"
    if path.exists() and path.stat().st_size >= MAX_JSONL_BYTES:
        previous = LOCAL_DIR / "events.jsonl.1"
        # Replace directly: deleting the previous file first creates an
        # unnecessary data-loss window if the rename subsequently fails.
        os.replace(path, previous)
    flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as f:
        try:
            if hasattr(os, "fchmod"):
                os.fchmod(f.fileno(), 0o600)
            else:
                os.chmod(path, 0o600)
        except OSError:
            pass
        f.write(json.dumps(event, ensure_ascii=False) + "\n")


# Observations that could not be written (a full disk, a locked file). They wait in memory, newest kept,
# and are written with the next one that succeeds. Each goes through the same checks again.
_UNSAVED: "deque[dict]" = deque(maxlen=1000)
_UNSAVED_LOCK = threading.Lock()


def _save_waiting(outbox: EventOutbox, health: dict[str, int]) -> None:
    with _UNSAVED_LOCK:
        waiting = list(_UNSAVED)
        _UNSAVED.clear()
    for index, event in enumerate(waiting):
        failures = health.get("persistence_errors", 0)
        persist_event(event, outbox, health=health, _retry=True)
        if health.get("persistence_errors", 0) != failures:  # still not possible: it queued itself again
            health["persistence_errors"] = failures  # already counted once
            with _UNSAVED_LOCK:
                _UNSAVED.extend(waiting[index + 1:])
            return


def persist_event(event: dict, outbox: EventOutbox, *, health: dict[str, int] | None = None,
                  _retry: bool = False) -> bool:
    """Return whether the observation reached the durable queue.

    A privacy-suppressed or failed enqueue cannot establish a clipboard
    source link. Auxiliary write failure does not invalidate queued evidence.
    """
    persisted = False
    try:
        # Final local persistence boundary: a direct caller or legacy
        # producer must not bypass the foreground exclusion decision.
        reason = explicit_surface_exclusion_reason(event)
        if reason is not None:
            event = excluded_evidence_record(event, reason=reason)
            event["screenshot_path"] = None
        safe = sanitize_event_identifiers(event)
        with local_evidence_write_lock(LOCAL_DIR):
            deletion_state = read_deletion_state(root=LOCAL_DIR)
            if event_intersects_deleted_range(safe, state=deletion_state):
                # Deletion removes overlapping raw observations; unlike
                # canonical ingestion, do not synthesize a truncated raw copy.
                return False
            # The durable delivery queue is authoritative. An auxiliary-file
            # failure must not discard an otherwise deliverable event.
            outbox.enqueue(safe)
            persisted = True
            append_local(safe)
    except (DeletionStateUnavailable, OSError, sqlite3.Error, ValueError, RecursionError, OverflowError) as exc:
        if health is None:
            raise
        health["persistence_errors"] = health.get("persistence_errors", 0) + 1
        # While the list of deleted periods cannot be read, nothing is kept, not even for later.
        if not persisted and isinstance(exc, (OSError, sqlite3.Error)) and not isinstance(exc, DeletionStateUnavailable):
            with _UNSAVED_LOCK:
                _UNSAVED.append(event)
    if persisted and not _retry and health is not None and _UNSAVED:
        _save_waiting(outbox, health)
    return persisted


def _rejected_event_indexes(response: httpx.Response, count: int) -> set[int]:
    """Accept only explicit per-event FastAPI validation locations.

    Envelope errors, malformed replies, and mixed event/global errors are
    not sufficient to withhold particular evidence. Never persist the
    response details (they can contain the original private input).
    """
    try:
        if len(response.content) > 1024 * 1024:
            return set()
        detail = response.json().get("detail")
        if not isinstance(detail, list) or not detail or len(detail) > 4096:
            return set()
        indexes = set()
        for error in detail:
            loc = error.get("loc") if isinstance(error, dict) else None
            if not isinstance(loc, list) or len(loc) < 3 or loc[:2] != ["body", "events"]:
                return set()
            index = loc[2]
            # OWG's safe_validation_error stringifies every location
            # component; upstream FastAPI returns integer indexes.
            if isinstance(index, str) and 1 <= len(index) <= 3 and index.isascii() and index.isdecimal():
                parsed = int(index)
                if str(parsed) != index:
                    return set()
                index = parsed
            if type(index) is not int or not 0 <= index < count:
                return set()
            indexes.add(index)
        return indexes
    except (ValueError, TypeError, AttributeError, RecursionError):
        return set()


def deliver_outbox_once(outbox: EventOutbox, backend_url: str, *, limit: int = 100,
                        stop: threading.Event | None = None) -> int:
    # The local API accepts at most 500 observations per request. A
    # successful response acknowledges the envelope (including duplicates
    # and policy-filtered observations), not proof of stored work evidence.
    batch = outbox.pending(min(500, limit))
    if not batch:
        return 0
    delivered = 0
    work = [batch]
    # A full 500-event batch can require ten requests to reach a singleton.
    # The bound must allow that progress even if every batch is oversized.
    requests_left = 12
    while work and requests_left and not (stop is not None and stop.is_set()):
        current = work.pop()
        if requests_left != 12:
            current = outbox.still_deliverable(current)
            if not current:
                continue
        requests_left -= 1
        ids = [str(e["event_id"]) for e in current]
        try:
            response = httpx.post(
                f"{backend_url.rstrip('/')}/v1/events",
                json={"events": current},
                timeout=5,
            )
        except (httpx.HTTPError, OSError, ValueError, TypeError):
            outbox.mark_failed(ids, "local_delivery_request_failed")
            break
        if response.status_code == 422:
            rejected = _rejected_event_indexes(response, len(current))
            if rejected:
                outbox.defer_rejected([e for i, e in enumerate(current) if i in rejected],
                                      "server_validation_rejected")
                remaining = [e for i, e in enumerate(current) if i not in rejected]
                if remaining:
                    work.append(remaining)
                continue
        if response.status_code == 413:
            if len(current) == 1:
                outbox.defer_rejected(current, "server_payload_too_large")
            else:
                middle = len(current) // 2
                # Stack order preserves chronological delivery when splitting.
                work.extend((current[middle:], current[:middle]))
            continue
        try:
            response.raise_for_status()
        except httpx.HTTPError:
            # Authorization, server, ambiguous validation and rate-limit
            # failures remain ordinary retries. Do not isolate/acknowledge
            # any event based on these responses or persist their bodies.
            outbox.mark_failed(ids, "local_delivery_http_failure")
            break
        delivered += outbox.acknowledge_sent(current)
    return delivered


def _delivery_worker(outbox: EventOutbox, backend_url: str, stop: threading.Event) -> None:
    delay = 0.25
    while not stop.is_set():
        try:
            delivered = deliver_outbox_once(outbox, backend_url, stop=stop)
        except (OSError, sqlite3.Error):
            # A temporarily unavailable local store must not terminate the
            # sole delivery worker. The durable queue remains authoritative.
            delivered = 0
        if delivered:
            delay = 0.1
            continue
        stop.wait(delay)
        delay = min(3.0, delay * 1.5)


def post_heartbeat(status: dict, backend_url: str) -> None:
    try:
        httpx.post(
            f"{backend_url.rstrip('/')}/v1/heartbeat",
            json=status,
            timeout=2,
        ).raise_for_status()
    except Exception:
        pass


def _stop(*_args):
    global STOP
    STOP = True


def _identity_fields(cfg: dict, *, source: str = "desktop") -> dict:
    return {
        "schema_version": "1.0",
        "organization_id": str(cfg.get("organization_id") or ""),
        "actor_id": str(cfg.get("actor_id") or ""),
        "device_id": str(cfg.get("device_id") or ""),
        "sensor_id": str(cfg.get("sensor_id") or ""),
        "source": source,
    }


# Browser windows whose page host matched the never-record websites list
# ("windows") or was checked and allowed ("checked"), keyed by (app, title
# hash). Interaction snapshots do not look up the page, so they reuse the
# decision made when the window was last polled. Never persisted; reset
# whenever the websites list changes.
_HOST_EXCLUDED_WINDOWS: dict = {"patterns": (), "windows": {}, "checked": {}}
_HOST_EXCLUDED_LIMIT = 256


def _host_excluded_windows(cfg: dict) -> dict:
    patterns = tuple(cfg.get("excluded_browser_host_patterns") or ())
    if _HOST_EXCLUDED_WINDOWS["patterns"] != patterns:
        _HOST_EXCLUDED_WINDOWS.update(patterns=patterns, windows={}, checked={})
    return _HOST_EXCLUDED_WINDOWS["windows"]


def _remember_window(windows: dict, window_key: str) -> None:
    if len(windows) >= _HOST_EXCLUDED_LIMIT:
        windows.pop(next(iter(windows)))
    windows[window_key] = True


def _public_window(w, cfg: dict, *, include_business_context: bool = True) -> dict:
    reason = explicit_surface_exclusion_reason({"app": w.app, "window_title": w.title})
    excluded = reason is not None or should_exclude(
        w.app,
        w.title,
        cfg["excluded_apps"],
        cfg["excluded_title_patterns"],
    )
    context: dict = {}
    address_unchecked = False
    if not excluded and cfg.get("excluded_browser_host_patterns"):
        remembered = _host_excluded_windows(cfg)
        checked = _HOST_EXCLUDED_WINDOWS.setdefault("checked", {})
        window_key = f"{w.app or ''}\0{title_for_mode(w.title or '', 'hash')}"
        if window_key in remembered:
            excluded = True
        elif include_business_context:
            # The page host is only known once the browser is asked for it;
            # the answer is used for this decision and never stored.
            context = capture_business_context(w.app or "", w.title or "")
            page = context.get("page") if isinstance(context.get("page"), dict) else {}
            hostname = str(page.get("hostname") or "").strip()
            if host_is_excluded(hostname, cfg):
                excluded, context = True, {}
                _remember_window(remembered, window_key)
            elif hostname:
                _remember_window(checked, window_key)
            else:
                # An unavailable native address is not a successful check.
                # If an earlier poll allowed this title, revoke that allowance
                # until a subsequent poll observes a real host again.
                checked.pop(window_key, None)
        elif window_key not in checked and is_browser_app(w.app or "", cfg.get("browser_app_patterns")):
            # Fail closed: an interaction in a browser window (new, or with a
            # new title) whose address the poll has not checked yet keeps no
            # title, UI labels or screenshot. Looking the address up here
            # would walk the browser's UI tree inside the input hook.
            address_unchecked = True
    elif not excluded and include_business_context:
        context = capture_business_context(w.app or "", w.title or "")
    mode = cfg.get("window_title_mode", "full")
    withheld = excluded or address_unchecked
    return {
        "app": "Excluded" if excluded else (w.app or "Unknown"),
        "window_title": "" if withheld else title_for_mode(w.title, mode),
        "excluded": excluded,
        **({"excluded_by": reason} if reason is not None else {}),
        # Transient (never copied into an event): no title, labels or screenshot.
        **({"_page_address_unchecked": True} if address_unchecked else {}),
        # In-memory only (event builders copy app/window_title/excluded, never
        # this): a noise-normalized document identity for same-app boundaries.
        # Empty when titles are excluded or the user chose not to record them.
        "document_key": "" if withheld or mode == "none" else document_key(w.title),
        # Additive local business context. Excluded windows never invoke native
        # app/browser automation, and no email/file/page contents are read.
        "business_context": {} if excluded else context,
    }


def _change_key(state: dict, cfg: dict):
    """Key whose change ends a span immediately (application, browser page, raw title)."""
    app = state["app"]
    # Do not merge a generic excluded interval with one whose explicit
    # never-capture provenance requires a stricter structural envelope.
    if app == "Excluded" and state.get("excluded_by") in (
        "private_browser_window", "personal_chat_default",
    ):
        return (app, state["excluded_by"])
    if is_browser_app(app, cfg.get("browser_app_patterns")):
        return (app, normalized_browser_title(state["window_title"]))
    if cfg.get("change_detection") == "application_and_title":
        return (app, state["window_title"])
    return (app,)


def _document_tracking(state: dict, cfg: dict) -> bool:
    return (
        cfg.get("change_detection", "application_and_document") in {"application_and_document", "application"}
        and cfg.get("window_title_mode", "full") != "none"
        and not is_browser_app(state["app"], cfg.get("browser_app_patterns"))
        and not state.get("excluded")
    )


def _excluded_window_event(
    state: dict, *, event_id: str, observed_at: str, event_type: str,
    cfg: dict, session_id: str, duration_seconds: float = 0.0,
) -> dict | None:
    """Build only structural evidence for explicitly excluded foreground state."""
    reason = state.get("excluded_by")
    if state.get("excluded") is not True or reason not in (
        "private_browser_window", "personal_chat_default",
    ):
        return None
    safe = excluded_evidence_record({
        "event_id": event_id, "observed_at": observed_at,
        **_identity_fields(cfg), "session_id": session_id,
        "event_type": event_type, "duration_seconds": duration_seconds,
    }, reason=reason)
    safe["screenshot_path"] = None
    return safe


def _focus_span_event(
    *,
    state: dict,
    started_at: str,
    duration_seconds: float,
    cfg: dict,
    session_id: str,
    screenshot_path: str | None = None,
    activity: dict | None = None,
    boundary_reason: str = "focus_change",
    screen_captures: list[dict] | None = None,
) -> dict:
    excluded = _excluded_window_event(
        state, event_id=str(uuid.uuid4()), observed_at=started_at,
        event_type="focus_span", cfg=cfg, session_id=session_id,
        duration_seconds=max(0.0, float(duration_seconds)),
    ) if state.get("excluded_by") else None
    if excluded is not None:
        return excluded
    activity = dict(activity or {})
    captures = [item for item in (screen_captures or []) if item]
    capture_summary = screen_capture.event_summary(captures[0]) if captures else {}
    if capture_summary:
        capture_summary["screen_capture"]["capture_count"] = len(captures)
        # Every capture is listed: deleting or expiring the span finds its
        # interval captures only through these ids. Checkpoints bound the count.
        capture_summary["screen_capture"]["capture_ids"] = [item["event_id"] for item in captures]
    return {
        "event_id": str(uuid.uuid4()),
        "observed_at": started_at,
        **_identity_fields(cfg),
        "session_id": session_id,
        "app": state["app"],
        "window_title": state["window_title"],
        "event_type": "focus_span",
        "duration_seconds": max(0.0, float(duration_seconds)),
        "screenshot_path": screenshot_path or None,
        "metadata": {
            "source": "desktop",
            "excluded": state["excluded"],
            "screenshot_captured_locally": bool(screenshot_path),
            "change_detection": cfg.get("change_detection", "application"),
            "focus_boundary": boundary_reason,
            "activity": activity,
            "privacy": {"key_identities": False, "typed_values": False},
            **(state.get("business_context") or {}),
            **capture_summary,
        },
    }


def _capture_gap_event(*, started_at: str, duration_seconds: float, cfg: dict, session_id: str) -> dict:
    return {
        "event_id": str(uuid.uuid4()),
        "observed_at": started_at,
        **_identity_fields(cfg),
        "session_id": session_id,
        "app": "Capture gap",
        "window_title": "",
        "event_type": "capture_gap",
        "duration_seconds": max(0.0, float(duration_seconds)),
        "screenshot_path": None,
        "metadata": {
            "source": "desktop",
            "reason": "poll_gap_or_suspend",
            "interpretation": "No foreground application is asserted for this interval.",
            "privacy": {"key_identities": False, "typed_values": False},
        },
    }


def _away_span_event(
    *,
    started_at: str,
    duration_seconds: float,
    cfg: dict,
    session_id: str,
    reason: str,
    idle_source: str,
    boundary_reason: str,
) -> dict:
    return {
        "event_id": str(uuid.uuid4()),
        "observed_at": started_at,
        **_identity_fields(cfg),
        "session_id": session_id,
        "app": "Away",
        "window_title": "",
        "event_type": "away_span",
        "duration_seconds": max(0.0, float(duration_seconds)),
        "screenshot_path": None,
        "metadata": {
            "source": "desktop",
            "reason": reason,
            "away_after_seconds": float(cfg.get("away_after_seconds", 300)),
            "idle_source": idle_source,
            "focus_boundary": boundary_reason,
            "interpretation": (
                "No keyboard or mouse input for at least away_after_seconds, or the screen was locked. "
                "The focus span before it keeps the first away_after_seconds, which covers reading "
                "and thinking without input. Never shared with an organization Gateway."
            ),
            "privacy": {"key_identities": False, "typed_values": False},
        },
    }


# Counters that mean OpenWorkGraph missed or could not see something. Only these
# (and permission changes) produce capture_health evidence; routine counters stay
# in the heartbeat and in the event's diagnostics block.
DEGRADATION_KEYS = (
    "interaction_worker_errors",
    "interaction_queue_dropped",
    "clipboard_queue_dropped",
    "active_window_unavailable",
    "persistence_errors",
    # Screenshots were turned on but none was saved (full disk, no display).
    "screen_capture_failures",
)
HEALTH_REPEAT_SECONDS = 600.0


def _capture_health_event(
    *,
    capture_health: dict[str, int],
    cfg: dict,
    session_id: str,
    diagnostics: dict[str, int] | None = None,
    permissions: dict[str, bool | None] | None = None,
    foreground: dict | None = None,
) -> dict:
    extra = {"foreground_capture": dict(foreground)} if foreground else {}
    return {
        "event_id": str(uuid.uuid4()),
        "observed_at": utcnow(),
        **_identity_fields(cfg),
        "session_id": session_id,
        "app": "OpenWorkGraph",
        "window_title": "",
        "event_type": "capture_health",
        "duration_seconds": 0.0,
        "screenshot_path": None,
        "metadata": {
            "source": "collector",
            "capture_health": dict(capture_health),
            "diagnostics": dict(diagnostics or {}),
            "permissions": dict(permissions or {}),
            "missing_permissions": missing_permissions(dict(permissions or {})),
            **extra,
            "interpretation": "Nonzero counters or missing permissions indicate known capture degradation; zero counters are not proof that no external capture limitation existed.",
            "privacy": {"key_identities": False, "typed_values": False, "clipboard_contents": False},
        },
    }


# Delayed enrichment is only best effort. Never inspect a later foreground
# window to reconstruct a missing interaction-time snapshot.
_INTERACTION_ENRICHMENT_MAX_SECONDS = 2.0


def _interaction_snapshot(w, cfg: dict) -> dict:
    state = _public_window(w, cfg, include_business_context=False)
    # This guard is transient and never included in an evidence event. An
    # empty title cannot distinguish windows, and an excluded window must
    # never acquire an enrichment guard.
    if (not state["excluded"] and not state.get("_page_address_unchecked")
            and state["app"] != "Unknown" and w.title):
        state["_foreground_guard"] = (state["app"], title_for_mode(w.title, "hash"))
        state["_snapshot_mono"] = time.monotonic()
    return state


def _interaction_state(context) -> tuple[dict, bool]:
    if (isinstance(context, dict) and isinstance(context.get("app"), str)
            and context["app"] and context["app"] != "Unknown"
            and isinstance(context.get("window_title"), str)
            and type(context.get("excluded")) is bool):
        return context, True
    # Retain the structural action but do not claim a later application or
    # allow additional target/screen inspection without an observed context.
    return {"app": "Unknown", "window_title": "", "excluded": True}, False


def _interaction_enrichment_status(state: dict, cfg: dict) -> str:
    if state.get("_page_address_unchecked") and not state["excluded"]:
        return "page_address_unchecked"
    if state["excluded"] or not state.get("_foreground_guard"):
        return "unavailable"
    stamp = state.get("_snapshot_mono")
    if type(stamp) not in (int, float) or not 0 <= time.monotonic() - stamp <= _INTERACTION_ENRICHMENT_MAX_SECONDS:
        return "snapshot_stale"
    try:
        w = active_window()
        if (not w.title or should_exclude(w.app, w.title, cfg["excluded_apps"], cfg["excluded_title_patterns"])
                or (w.app, title_for_mode(w.title, "hash")) != state["_foreground_guard"]):
            return "foreground_changed_or_excluded"
    except Exception:
        return "unavailable"
    if not 0 <= time.monotonic() - stamp <= _INTERACTION_ENRICHMENT_MAX_SECONDS:
        return "snapshot_stale"
    return "matched_foreground_best_effort"


def _interaction_event(*, raw: RawInteraction, cfg: dict, session_id: str) -> dict:
    state, observed = _interaction_state(raw.context)
    if state.get("excluded_by"):
        excluded = _excluded_window_event(
            state, event_id=str(uuid.uuid4()), observed_at=_occurred_at(raw.occurred_mono),
            event_type=f"screen_{raw.kind}", cfg=cfg, session_id=session_id,
        )
        if excluded is not None:
            return excluded
    metadata: dict = {
        "source": "desktop",
        "action": raw.kind,
        "x": round(raw.x, 1),
        "y": round(raw.y, 1),
        "context_observed_at_interaction": observed,
        "context_observation_phase": "callback_best_effort" if observed else "unavailable",
    }
    if raw.button:
        metadata["button"] = raw.button
    if raw.dx is not None:
        metadata["dx"] = raw.dx
    if raw.dy is not None:
        metadata["dy"] = raw.dy
    high_fidelity = raw.kind in {"drag", "pointer_trajectory", "hover_dwell"}
    if raw.kind == "hover_dwell":
        metadata.update(duration_ms=raw.duration_ms, ended_by=raw.ended_by or "unknown")
    if raw.kind == "pointer_trajectory":
        # Screen pixels relative to the primary display origin; may be negative on extra monitors.
        metadata.update(points=[list(p) for p in (raw.points or [])][:200], coordinates="screen_pixels")
    if raw.kind == "drag":
        metadata.update(end_x=round(raw.x + (raw.dx or 0.0), 1), end_y=round(raw.y + (raw.dy or 0.0), 1),
                        completion="complete", payload_kinds=[])

    want_target = cfg.get("capture_ui_labels", True) and raw.kind != "pointer_trajectory"
    want_screen = (cfg.get("interaction_screenshots_enabled") or screen_capture.full_mode(cfg)) and not high_fidelity
    status = _interaction_enrichment_status(state, cfg) if want_target or want_screen else "not_requested"
    if want_target:
        metadata["target_observation_status"] = "withheld"
    if want_target and status == "matched_foreground_best_effort":
        target = destination = None
        try:
            target = element_at_position(raw.x, raw.y)
            metadata["target_observation_status"] = "retained" if target else "unavailable"
        except Exception:
            # Optional enrichment failures must not erase the action.
            # Do not persist a native exception message.
            metadata["target_observation_status"] = "failed"
        if raw.kind == "drag":
            metadata["destination_target_observation_status"] = "withheld"
            status = _interaction_enrichment_status(state, cfg)
            if status == "matched_foreground_best_effort":
                try:
                    destination = element_at_position(metadata["end_x"], metadata["end_y"])
                    metadata["destination_target_observation_status"] = "retained" if destination else "unavailable"
                except Exception:
                    metadata["destination_target_observation_status"] = "failed"
        # A target is a delayed observation, not the action's original
        # target. If focus changed during lookup, discard the enrichment.
        if status == "matched_foreground_best_effort":
            status = _interaction_enrichment_status(state, cfg)
        if status == "matched_foreground_best_effort":
            if target:
                metadata["target"] = target
                metadata["target_observation_phase"] = "post_interaction_best_effort"
            if destination:
                metadata["destination_target"] = destination
        else:
            for field in ("target_observation_status", "destination_target_observation_status"):
                if metadata.get(field) == "retained":
                    metadata[field] = "withheld"

    event_id = str(uuid.uuid4())
    shot = None
    capture_summary = {}
    if want_screen:
        metadata["screenshot_observation_status"] = "withheld"
    if want_screen and status == "matched_foreground_best_effort":
        # The same guard applies before the optional screen capture; it is
        # not proof of an atomic window/screen snapshot.
        try:
            shot = _capture(event_id, cfg, state)
            metadata["screenshot_observation_status"] = "retained" if shot else "unavailable"
        except screen_capture.Unchanged:
            metadata["screenshot_observation_status"] = "unchanged"
        except Exception:
            metadata["screenshot_observation_status"] = "failed"
        try:
            manifest = take_screen_manifest(event_id)
            if shot:
                capture_summary = screen_capture.event_summary(manifest)
        except Exception:
            metadata["screenshot_observation_status"] = "manifest_unavailable"
    metadata["post_interaction_context_status"] = status

    return {
        "event_id": event_id,
        "observed_at": _occurred_at(raw.occurred_mono),
        **_identity_fields(cfg),
        "session_id": session_id,
        "app": state["app"],
        "window_title": state["window_title"],
        "event_type": f"screen_{raw.kind}",
        "duration_seconds": 0.0,
        "screenshot_path": shot or None,
        "metadata": metadata | {
            "excluded": state["excluded"],
            "screenshot_captured_locally": bool(shot),
            **capture_summary,
        },
    }


def _clipboard_event(
    *,
    raw: RawClipboardAction,
    cfg: dict,
    session_id: str,
    event_id: str,
    transfer_id: str | None,
    linked_copy_event_id: str | None = None,
    link_age_seconds: float | None = None,
) -> dict:
    state, observed = _interaction_state(raw.context)
    if state.get("excluded_by"):
        excluded = _excluded_window_event(
            state, event_id=event_id, observed_at=_occurred_at(raw.occurred_mono),
            event_type=f"clipboard_{raw.kind}", cfg=cfg, session_id=session_id,
        )
        if excluded is not None:
            return excluded
    metadata: dict = {
        "source": "desktop",
        "action": raw.kind,
        "evidence_channel": "os_clipboard_sequence" if raw.kind == "write" else "keyboard_shortcut",
        "context_observed_at_interaction": observed,
        "context_observation_phase": "callback_best_effort" if observed else "unavailable",
        "clipboard_contents_captured": False,
        "clipboard_source_observed": bool(linked_copy_event_id) if raw.kind == "paste" else True,
        "privacy": {
            "key_identities": False,
            "typed_values": False,
            "clipboard_contents": False,
        },
        "excluded": state["excluded"],
    }
    if raw.kind == "write":
        metadata["interpretation"] = (
            "Something was written to the clipboard without a copy/cut shortcut (menu, right-click, "
            "drag, an app or a script). Only that fact is recorded; contents are never read. Not a paste."
        )
    if raw.clipboard_change_token is not None:
        metadata["clipboard_change_token"] = int(raw.clipboard_change_token)
    if transfer_id:
        metadata["clipboard_transfer_id"] = transfer_id
    if linked_copy_event_id:
        metadata["linked_copy_event_id"] = linked_copy_event_id
        metadata["clipboard_link_basis"] = "observed_source_generation_and_time" if raw.source_generation is not None else "observed_source_time_only"
    if link_age_seconds is not None:
        metadata["clipboard_link_age_seconds"] = round(max(0.0, float(link_age_seconds)), 3)

    return {
        "event_id": event_id,
        "observed_at": _occurred_at(raw.occurred_mono),
        **_identity_fields(cfg),
        "session_id": session_id,
        "app": state["app"],
        "window_title": state["window_title"],
        "event_type": f"clipboard_{raw.kind}",
        "duration_seconds": 0.0,
        "screenshot_path": None,
        "metadata": metadata,
    }


def _interaction_worker(
    q: "queue.Queue[RawInteraction | RawClipboardAction | None]",
    cfg: dict,
    session_id: str,
    outbox: EventOutbox,
    capture_health: dict[str, int],
    config_path: Path | None = None,
) -> None:
    last_clipboard_source: dict | None = None
    latest_clipboard_source_time = 0.0
    # A worker has its own live-privacy view so it does not race with
    # callback/foreground updates to the shared configuration dictionary.
    worker_cfg = dict(cfg)
    exclusion_cache: dict = {}
    link_max_seconds = max(0.0, float(cfg.get("clipboard_link_max_seconds", 7200)))

    while True:
        raw = q.get()
        try:
            if raw is None:
                return
            if config_path is not None:
                refresh_live_exclusions(config_path, worker_cfg, exclusion_cache)
            source_candidate = None
            if isinstance(raw, RawClipboardAction):
                event_id = str(uuid.uuid4())
                transfer_id: str | None = None
                linked_copy_event_id: str | None = None
                link_age_seconds: float | None = None

                if raw.kind in {"copy", "cut", "write"}:
                    transfer_id = str(uuid.uuid4())
                    # A new source invalidates the previous one even if its
                    # evidence cannot be persisted. Do not retain orphan links.
                    last_clipboard_source = None
                    if latest_clipboard_source_time < raw.occurred_mono < float("inf"):
                        latest_clipboard_source_time = raw.occurred_mono
                        source_candidate = {
                            "event_id": event_id,
                            "transfer_id": transfer_id,
                            "occurred_mono": raw.occurred_mono,
                            "generation": raw.source_generation,
                        }
                    # A late or tied source observation is ambiguous. Do not
                    # replace a newer chronological source with an older one.
                elif raw.kind == "paste" and last_clipboard_source is not None:
                    source_time = float(last_clipboard_source["occurred_mono"])
                    age = raw.occurred_mono - source_time
                    # A later callback may reach the queue first, and a
                    # full queue may drop a source. Neither permits a link
                    # to a future or superseded source event.
                    if (source_time > 0 and 0 < age <= link_max_seconds
                            and type(raw.source_generation) is int and raw.source_generation > 0
                            and raw.source_generation == last_clipboard_source["generation"]):
                        transfer_id = str(last_clipboard_source["transfer_id"])
                        linked_copy_event_id = str(last_clipboard_source["event_id"])
                        link_age_seconds = age

                event = _clipboard_event(
                    raw=raw,
                    cfg=worker_cfg,
                    session_id=session_id,
                    event_id=event_id,
                    transfer_id=transfer_id,
                    linked_copy_event_id=linked_copy_event_id,
                    link_age_seconds=link_age_seconds,
                )
            else:
                event = _interaction_event(raw=raw, cfg=worker_cfg, session_id=session_id)
                if raw.kind == "hover_dwell" and not interactive_target((event.get("metadata") or {}).get("target")):
                    # Only a rest on an identifiable, non-secure control is a hover dwell.
                    continue
            persisted = persist_event(event, outbox, health=capture_health)
            if (persisted and source_candidate is not None
                    and explicit_surface_exclusion_reason(event) is None):
                last_clipboard_source = source_candidate
        except Exception:
            capture_health["interaction_worker_errors"] = capture_health.get("interaction_worker_errors", 0) + 1
        finally:
            q.task_done()


def run(config_path: Path) -> int:
    global STOP
    STOP = False
    lock = CollectorLock(LOCAL_DIR)
    if not lock.acquire():
        print(
            f"Another OpenWorkGraph collector is already recording {LOCAL_DIR}; "
            "this one is not starting, so nothing is recorded twice."
        )
        return EXIT_ALREADY_RUNNING
    try:
        _run_locked(config_path)
    finally:
        lock.release()
    return 0


def _run_locked(config_path: Path) -> None:
    global STOP
    cfg = load_config(config_path)
    identity = load_or_create_identity(LOCAL_DIR, cfg)
    cfg.update(identity)
    session_id = str(uuid.uuid4())
    activity_tracker = ActivityTracker()
    capture_health = {key: 0 for key in DEGRADATION_KEYS}
    diagnostics = {
        "capture_gap_count": 0,
        "focus_checkpoint_count": 0,
        "document_boundary_count": 0,
        "away_count": 0,
    }
    permissions = sensor_permissions()
    # Linux only: whether the active window can be read in this session.
    foreground = foreground_capture_status()
    last_permission_check = time.monotonic()
    last_health_evidence: dict[str, int] = dict(capture_health)
    last_health_permissions: list[str] = []
    last_health_foreground = ""  # an unreadable session is stated once at startup
    last_health_evidence_at = 0.0
    _sanitize_existing_jsonl()
    outbox = EventOutbox(LOCAL_DIR / "collector_outbox.db")

    current_state: dict | None = None
    current_key = None
    current_started_wall = ""
    current_started_mono = 0.0
    current_screenshot: str | None = None
    current_captures: list[dict] = []
    last_capture_mono = last_trim_mono = 0.0
    # A same-app document or reference-coverage change is debounced.
    pending_doc = None
    pending_count = 0
    pending_wall = ""
    pending_mono = 0.0
    pending_state: dict | None = None
    # A title that never holds still (a timer, a changing count) confirms no
    # candidate, yet it is no longer the document of the open span either.
    restless_count = 0
    restless_wall = ""
    restless_mono = 0.0
    restless = False  # the open span already follows such a title
    # Away: no input for away_after_seconds, or the screen is locked.
    away = False
    away_started_wall = ""
    away_started_mono = 0.0
    away_reason = ""
    away_idle_source = ""
    last_heartbeat = 0.0
    last_poll_mono = 0.0
    last_poll_wall_epoch = 0.0
    run_started_mono = time.monotonic()
    # Mutable stamp shared by the foreground loop and interaction callbacks.
    # Only exclusion lists are hot-reloaded; all other capture settings remain
    # stable for the run.
    live_exclusion_state: dict = {}

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    delivery_stop = threading.Event()
    delivery = threading.Thread(
        target=_delivery_worker,
        args=(outbox, cfg["backend_url"], delivery_stop),
        daemon=True,
    )
    delivery.start()

    interaction_q: "queue.Queue[RawInteraction | RawClipboardAction | None]" = queue.Queue(maxsize=5000)
    worker = threading.Thread(
        target=_interaction_worker,
        args=(interaction_q, cfg, session_id, outbox, capture_health, config_path),
        daemon=True,
    )
    worker.start()

    def snapshot_context() -> dict | None:
        try:
            refresh_live_exclusions(config_path, cfg, live_exclusion_state)
            state = _interaction_snapshot(active_window(), cfg)
            if state["app"] == "Unknown":
                capture_health["active_window_unavailable"] += 1
            return state
        except Exception:
            capture_health["active_window_unavailable"] += 1
            return None

    def enqueue_interaction(raw: RawInteraction) -> None:
        activity_tracker.record(raw.kind, raw.occurred_mono)
        raw.context = snapshot_context()
        try:
            interaction_q.put(raw, timeout=0.05)
        except queue.Full:
            capture_health["interaction_queue_dropped"] += 1

    # A copy/cut shortcut changes the clipboard counter shortly afterwards; that
    # change is the shortcut's, not a separate write.
    clipboard_shortcut_until = [0.0]
    clipboard_generation_lock = threading.Lock()
    clipboard_source_generation = 0

    def enqueue_clipboard(raw: RawClipboardAction) -> None:
        nonlocal clipboard_source_generation
        # Assign before potentially slow foreground observation and before
        # the bounded queue put. A dropped or reordered source is still a
        # generation change, never permission to reuse an earlier source.
        with clipboard_generation_lock:
            if raw.kind in {"copy", "cut", "write"}:
                clipboard_source_generation += 1
            raw.source_generation = clipboard_source_generation
            if raw.kind in {"copy", "cut"}:
                clipboard_shortcut_until[0] = raw.occurred_mono + max(3.0, 2 * float(cfg.get("poll_seconds", 2)))
        raw.context = snapshot_context()
        try:
            interaction_q.put(raw, timeout=0.05)
        except queue.Full:
            capture_health["clipboard_queue_dropped"] += 1

    sensor = None
    sensor_started = False
    keyboard_sensor = None
    keyboard_started = False
    if cfg.get("screen_interactions_enabled", True):
        depth_cache = {"at": 0.0, "value": capture_depth_signals(LOCAL_DIR)}

        def current_depth() -> dict:
            # Re-read the dashboard's capture-depth choice at most every two seconds.
            now = time.monotonic()
            if now - depth_cache["at"] > 2.0:
                depth_cache.update(at=now, value=capture_depth_signals(LOCAL_DIR))
            return depth_cache["value"]

        sensor = InteractionSensor(
            enqueue_interaction,
            capture_clicks=cfg.get("capture_clicks", True),
            capture_scrolls=cfg.get("capture_scrolls", True),
            scroll_min_interval_seconds=cfg.get("scroll_min_interval_seconds", 1.25),
            depth=current_depth,
            sensitive_at=lambda x, y: bool((element_at_position(x, y) or {}).get("secure")),
        )
        sensor_started = sensor.start()

    if cfg.get("keyboard_activity_enabled", True):
        keyboard_sensor = KeyboardActivitySensor(
            lambda t: activity_tracker.record("key", t),
            clipboard_callback=enqueue_clipboard,
            capture_clipboard_shortcuts=cfg.get("clipboard_behavior_enabled", True),
        )
        keyboard_started = keyboard_sensor.start()

    watch_clipboard = bool(cfg.get("clipboard_behavior_enabled", True) and cfg.get("clipboard_write_detection_enabled", True))
    last_clipboard_token = clipboard_change_token() if watch_clipboard else None

    # What each sensor needs on macOS. A started listener is not proof: macOS
    # withholds events from an untrusted process while the thread still runs.
    mouse_needs = ("accessibility",)
    keyboard_needs = ("accessibility", "input_monitoring")

    def receiving(started: bool, needs: tuple[str, ...]) -> bool:
        return bool(started and all(permissions.get(n) is not False for n in needs))

    def keyboard_receiving() -> bool:
        return receiving(keyboard_started, keyboard_needs)

    def sensor_line(label: str, started: bool, needs: tuple[str, ...], on_text: str) -> str:
        if not started:
            return f"{label}: OFF / unavailable"
        denied = [n.replace("_", " ") for n in needs if permissions.get(n) is False]
        if denied:
            return f"{label}: BLOCKED (macOS {' and '.join(denied)} permission not granted; restart after granting)"
        if permissions and any(permissions.get(n) is None for n in needs):
            return f"{label}: {on_text} (permission not verified)"
        return f"{label}: {on_text}"

    print(f"Workflow Observer collector started. session={session_id}")
    print(f"device={cfg['device_id']} sensor={cfg['sensor_id']}")
    print(f"Durable delivery queue: {outbox.count()} pending event(s) at startup.")
    print("Polling detects focus/tab changes; long unchanged focus is checkpointed into durable spans rather than repeated polling rows.")
    print(f"Focus spans checkpoint every {max(30, float(cfg.get('focus_checkpoint_seconds', 120))):g}s so crashes cannot erase arbitrarily long work periods.")
    print(sensor_line("Screen interaction capture", sensor_started, mouse_needs, "ON (clicks + throttled scrolls)"))
    print(sensor_line("Keyboard activity", keyboard_started, keyboard_needs, "ON (counts only; key identities/text are discarded)"))
    clipboard_started = bool(keyboard_started and cfg.get("clipboard_behavior_enabled", True))
    print(sensor_line("Clipboard behavior", clipboard_started, keyboard_needs, "ON (copy/cut/paste shortcuts only; contents never read)"))
    if permissions:
        print(sensor_line("Window titles and UI labels", True, ("accessibility",), "ON"))
    if foreground:
        print(f"Window titles: ON ({foreground['method']})" if foreground["available"]
              else f"Window titles: UNAVAILABLE ({foreground['message']})")
    print("Typed text and ordinary key identities are never stored. Copied text is saved only while that is on in Privacy. Ctrl+C stops collection.")

    def idle_seconds(now_mono: float) -> tuple[float | None, str]:
        value = system_idle_seconds()
        if value is not None:
            # Where keys are not counted (Linux, or macOS without permission), this clock is the only sign of work.
            # Without it every program would show 0 seconds. It is not counted as a key or click.
            seen = now_mono - value
            if not keyboard_receiving() and seen > (activity_tracker.last_input_mono() or 0.0) + 1 and seen >= run_started_mono:
                activity_tracker.record("presence", seen)
            return value, "os_input_clock"
        # Fall back to OpenWorkGraph's own sensors, but only when they can
        # actually see input; otherwise never guess that the user is away.
        if not (keyboard_receiving() or receiving(sensor_started, mouse_needs)):
            return None, "unavailable"
        last = activity_tracker.last_input_mono()
        return max(0.0, now_mono - max(last or 0.0, run_started_mono)), "collector_input_sensors"

    def emit_focus(end_mono: float, reason: str) -> None:
        activity = activity_tracker.summarize(
            current_started_mono, end_mono,
            active_window_seconds=float(cfg.get("activity_active_window_seconds", 5)),
            engaged_grace_seconds=float(cfg.get("engaged_grace_seconds", 60)),
        )
        persist_event(_focus_span_event(
            state=current_state,
            started_at=current_started_wall,
            duration_seconds=end_mono - current_started_mono,
            cfg=cfg,
            session_id=session_id,
            screenshot_path=current_screenshot,
            activity=activity,
            boundary_reason=reason,
            screen_captures=current_captures,
        ), outbox, health=capture_health)

    def emit_away(end_mono: float, reason: str) -> None:
        persist_event(_away_span_event(
            started_at=away_started_wall,
            duration_seconds=end_mono - away_started_mono,
            cfg=cfg,
            session_id=session_id,
            reason=away_reason,
            idle_source=away_idle_source,
            boundary_reason=reason,
        ), outbox, health=capture_health)

    def capture_screen(capture_id: str, state: dict) -> str | None:
        # A full disk or unavailable display must not stop the recorder.
        try:
            path = _capture(capture_id, cfg, state)
        except screen_capture.Unchanged:
            return None
        except Exception:
            path = None
        if not path:
            capture_health["screen_capture_failures"] += 1
        return path

    def clear_pending() -> None:
        nonlocal pending_doc, pending_count, pending_wall, pending_mono, pending_state
        nonlocal restless_count, restless_wall, restless_mono
        pending_doc, pending_count, pending_wall, pending_mono, pending_state = None, 0, "", 0.0, None
        restless_count, restless_wall, restless_mono = 0, "", 0.0

    def open_span(state: dict, key, wall: str, mono: float) -> None:
        nonlocal current_state, current_key, current_started_wall, current_started_mono, current_screenshot
        nonlocal current_captures, last_capture_mono, restless
        restless = False
        current_state = state
        current_key = key
        current_started_wall = wall
        current_started_mono = mono
        current_screenshot = None
        current_captures = []
        if (cfg.get("screenshots_enabled") or screen_capture.full_mode(cfg)) and not state["excluded"]:
            capture_id = str(uuid.uuid4())
            current_screenshot = capture_screen(capture_id, state)
            manifest = take_screen_manifest(capture_id)
            if manifest:
                current_captures.append(manifest)
            last_capture_mono = mono
        clear_pending()

    def close_span() -> None:
        nonlocal current_state, current_key, current_started_wall, current_started_mono, current_screenshot
        nonlocal current_captures
        current_captures = []
        current_state, current_key = None, None
        current_started_wall, current_started_mono, current_screenshot = "", 0.0, None
        clear_pending()

    while not STOP:
        now_mono = time.monotonic()
        now_dt = datetime.now(timezone.utc)
        now_wall = now_dt.isoformat()
        now_wall_epoch = now_dt.timestamp()
        expected_poll = max(0.5, float(cfg.get("poll_seconds", 2)))
        if screen_capture.full_mode(cfg):
            expected_poll = 0.5  # everything was asked for, so visits of a second count too
        # Privacy exclusions are the only capture settings that hot-reload. Do
        # this before any new foreground state can trigger UI-label lookup or a
        # screenshot for a newly excluded app/title.
        refresh_live_exclusions(config_path, cfg, live_exclusion_state)

        # Detect suspend/lock/stall generically by an unexpectedly large polling
        # gap. Never attribute the unobserved interval to the previously focused app.
        gap_threshold = max(10.0, float(cfg.get("capture_gap_seconds", 30)))
        if last_poll_mono > 0:
            mono_gap = max(0.0, now_mono - last_poll_mono)
            wall_gap = max(0.0, now_wall_epoch - last_poll_wall_epoch)
            if max(mono_gap, wall_gap) > gap_threshold:
                observed_end_mono = min(now_mono, last_poll_mono + expected_poll)
                if current_state is not None and observed_end_mono > current_started_mono:
                    emit_focus(observed_end_mono, "capture_gap")
                if away and observed_end_mono > away_started_mono:
                    emit_away(observed_end_mono, "capture_gap")
                away = False
                gap_duration = max(0.0, wall_gap - expected_poll)
                if gap_duration > 0:
                    gap_start = datetime.fromtimestamp(
                        last_poll_wall_epoch + expected_poll,
                        timezone.utc,
                    ).isoformat()
                    persist_event(_capture_gap_event(
                        started_at=gap_start,
                        duration_seconds=gap_duration,
                        cfg=cfg,
                        session_id=session_id,
                    ), outbox, health=capture_health)
                    diagnostics["capture_gap_count"] += 1
                close_span()

        checkpoint_seconds = max(30.0, float(cfg.get("focus_checkpoint_seconds", 120)))

        # ---- away / back ---------------------------------------------------------------
        idle = None
        if cfg.get("away_detection_enabled", True):
            away_after = max(60.0, float(cfg.get("away_after_seconds", 300)))
            locked = screen_locked()
            idle, idle_source = idle_seconds(now_mono)
            away_now = bool(locked) or (idle is not None and idle >= away_after)
            if away_now and not away:
                if current_state is not None:
                    emit_focus(now_mono, "away")
                close_span()
                away = True
                away_started_wall, away_started_mono = now_wall, now_mono
                away_reason = "screen_locked" if locked else "no_input"
                away_idle_source = idle_source
                diagnostics["away_count"] += 1
            elif away and not away_now:
                emit_away(now_mono, "input_resumed")
                away = False
            elif away and now_mono - away_started_mono >= checkpoint_seconds:
                emit_away(now_mono, "periodic_checkpoint")
                away_started_wall, away_started_mono = now_wall, now_mono

        if away:
            # There is no foreground attribution during an away span.
            # Do not perform native document, browser or window lookup
            # just to discard it (or report a locked screen as degraded).
            state = {"app": "Away", "window_title": "", "excluded": True,
                     "document_key": "", "business_context": {}}
            key = None
        else:
            w = active_window()
            if (w.app or "Unknown") == "Unknown":
                capture_health["active_window_unavailable"] += 1
            state = _public_window(w, cfg)
            key = _change_key(state, cfg)

        if away:
            pass
        elif current_state is None:
            open_span(state, key, now_wall, now_mono)
        elif key != current_key:
            emit_focus(now_mono, "focus_change")
            open_span(state, key, now_wall, now_mono)
        else:
            transition = document_boundary_candidate(current_state, state) if _document_tracking(state, cfg) else None
            if transition is not None:
                candidate, boundary_reason = transition
                if not restless_count:
                    restless_wall, restless_mono = now_wall, now_mono
                restless_count += 1
                if candidate == pending_doc:
                    pending_count += 1
                else:
                    pending_doc, pending_count = candidate, 1
                    pending_wall, pending_mono, pending_state = now_wall, now_mono, state
                needed = max(1, int(cfg.get("document_debounce_polls", 2)))
                # Discovery studies intentionally retain brief document glances:
                # with the normal 2 s poll, one confirmed poll is ~2 s instead of
                # the ordinary ~4 s two-poll debounce.
                try:
                    from shared.discovery_scope import read_state as _read_discovery_state
                    if _read_discovery_state().get("status") == "active":
                        needed = 1
                except Exception:
                    pass
                if pending_count >= needed and pending_state is not None:
                    # Boundaries begin at the first supporting observation, not confirmation.
                    boundary_mono = max(pending_mono, current_started_mono)
                    boundary_wall = pending_wall if pending_mono >= current_started_mono else current_started_wall
                    first_state = pending_state
                    if boundary_mono > current_started_mono:
                        emit_focus(boundary_mono, boundary_reason)
                    # else: the new title appeared exactly when the current span
                    # began (a checkpoint), so relabel it rather than emit an
                    # empty span for the old document.
                    diagnostics["document_boundary_count"] += 1
                    open_span(first_state, key, boundary_wall, boundary_mono)
                elif restless_count > needed + 1 and not restless:
                    # Every look saw another title, so none was confirmed. Leave the old document where its
                    # title was last seen; the new span then follows the title once per checkpoint, not per look.
                    boundary_mono = max(restless_mono, current_started_mono)
                    boundary_wall = restless_wall if restless_mono >= current_started_mono else current_started_wall
                    if boundary_mono > current_started_mono:
                        emit_focus(boundary_mono, boundary_reason)
                    diagnostics["document_boundary_count"] += 1
                    open_span(state, key, boundary_wall, boundary_mono)
                    restless = True
            else:
                clear_pending()

            if current_state is not None and now_mono - current_started_mono >= checkpoint_seconds:
                emit_focus(now_mono, "periodic_checkpoint")
                diagnostics["focus_checkpoint_count"] += 1
                pending = (pending_doc, pending_count, pending_wall, pending_mono, pending_state)
                # A checkpoint may refresh the observed file version without
                # rewriting the evidence attached to the preceding interval.
                followed = restless
                checkpoint_state = state if _document_tracking(state, cfg) and (followed or not pending_count) else current_state
                open_span(checkpoint_state, current_key, now_wall, now_mono)
                restless = followed
                pending_doc, pending_count, pending_wall, pending_mono, pending_state = pending

        if not screen_capture.full_mode(cfg):
            _LAST_PICTURES.forget()
        elif now_mono - last_trim_mono >= TRIM_SECONDS:
            trim_pictures(S_SCREEN, screen_capture.max_bytes(cfg))
            last_trim_mono = now_mono
        # A pause after typing, a click or a scroll: what the person just did is on screen now.
        paused = idle is not None and idle >= screen_capture.PAUSE_SECONDS and now_mono - idle > last_capture_mono
        if (current_state is not None and not away and not current_state["excluded"]
                and screen_capture.full_mode(cfg)
                and (paused or now_mono - last_capture_mono >= screen_capture.interval_seconds(cfg))):
            capture_id = str(uuid.uuid4())
            if capture_screen(capture_id, current_state):
                manifest = take_screen_manifest(capture_id)
                if manifest:
                    current_captures.append(manifest)
            last_capture_mono = now_mono

        if watch_clipboard:
            token = clipboard_change_token()
            if token is not None and last_clipboard_token is not None and token != last_clipboard_token:
                if away:
                    pass  # nobody at the computer: an app or sync wrote it, not the person
                elif now_mono > clipboard_shortcut_until[0]:
                    enqueue_clipboard(RawClipboardAction(kind="write", occurred_mono=now_mono, clipboard_change_token=token))
                else:
                    clipboard_shortcut_until[0] = 0.0
            if token is not None:
                last_clipboard_token = token

        if now_mono - last_permission_check >= 60:
            permissions = sensor_permissions()
            foreground = foreground_capture_status()
            last_permission_check = now_mono

        if now_mono - last_heartbeat >= float(cfg.get("heartbeat_seconds", 5)):
            heartbeat_activity = activity_tracker.summarize(
                current_started_mono, now_mono,
                active_window_seconds=float(cfg.get("activity_active_window_seconds", 5)),
                engaged_grace_seconds=float(cfg.get("engaged_grace_seconds", 60)),
            ) if current_state is not None else {}
            # Nest inside the established `activity` field so older local APIs keep
            # accepting the heartbeat while new dashboards can inspect health.
            heartbeat_activity["capture_health"] = dict(capture_health)
            heartbeat_activity["diagnostics"] = dict(diagnostics)
            heartbeat_activity["permissions"] = dict(permissions)
            if foreground:
                heartbeat_activity["foreground_capture"] = dict(foreground)
            heartbeat_activity["away"] = away
            heartbeat_activity["settings_file"] = dict(cfg.get("settings_file") or {"state": "ok"})
            try:
                outbox_counts = outbox.status_counts(include_breakdown=True)
            except (OSError, sqlite3.Error):
                # An unreadable queue must not stop recording. Say so rather
                # than report an empty queue.
                outbox_counts = {"unavailable": True}
            heartbeat_activity["outbox"] = outbox_counts
            post_heartbeat(
                {
                    "device_id": cfg["device_id"],
                    "sensor_id": cfg["sensor_id"],
                    "organization_id": cfg.get("organization_id", ""),
                    "actor_id": cfg.get("actor_id", ""),
                    "session_id": session_id,
                    "observed_at": now_wall,
                    "app": "Away" if away else state["app"],
                    "window_title": "" if away else state["window_title"],
                    "focus_elapsed_seconds": round(max(0.0, now_mono - (away_started_mono if away else current_started_mono)), 3),
                    "activity": heartbeat_activity,
                    "keyboard_sensor": keyboard_receiving(),
                    "outbox_pending": outbox_counts.get("total", 0),
                },
                cfg["backend_url"],
            )
            # Persist sparse quality evidence only for real degradation: a new kind
            # of problem or a permission change right away, repeats at most every
            # HEALTH_REPEAT_SECONDS. Routine counters never trigger it.
            missing_now = missing_permissions(permissions)
            new_kind = any(capture_health[k] and not last_health_evidence.get(k) for k in DEGRADATION_KEYS)
            grew = capture_health != last_health_evidence
            foreground_changed = foreground.get("reason", "") != last_health_foreground
            if missing_now != last_health_permissions or new_kind or foreground_changed or (
                grew and now_mono - last_health_evidence_at >= HEALTH_REPEAT_SECONDS
            ):
                persist_event(_capture_health_event(
                    capture_health=capture_health,
                    cfg=cfg,
                    session_id=session_id,
                    diagnostics=diagnostics,
                    permissions=permissions,
                    foreground=foreground,
                ), outbox, health=capture_health)
                last_health_evidence = dict(capture_health)
                last_health_permissions = missing_now
                last_health_foreground = foreground.get("reason", "")
                last_health_evidence_at = now_mono
            last_heartbeat = now_mono

        last_poll_mono = now_mono
        last_poll_wall_epoch = now_wall_epoch
        # A document that may have just opened is looked at again sooner, so a visit of three seconds is not missed.
        wait(min(expected_poll, CONFIRM_SECONDS) if pending_count else expected_poll)

    if sensor is not None:
        sensor.stop()
    if keyboard_sensor is not None:
        keyboard_sensor.stop()
    try:
        interaction_q.put(None, timeout=0.5)
        interaction_q.join()
    except Exception:
        capture_health["interaction_worker_errors"] += 1

    end_mono = time.monotonic()
    if current_state is not None:
        emit_focus(end_mono, "shutdown")
    if away:
        emit_away(end_mono, "shutdown")

    if capture_health != last_health_evidence:
        persist_event(_capture_health_event(
            capture_health=capture_health,
            cfg=cfg,
            session_id=session_id,
            diagnostics=diagnostics,
            permissions=permissions,
            foreground=foreground,
        ), outbox, health=capture_health)

    # Do not race a second sender against the existing worker. If its
    # request is still in flight, leave the durable rows for next launch.
    delivery_stop.set()
    delivery.join(timeout=1)
    if not delivery.is_alive():
        for _ in range(5):
            if outbox.count() == 0:
                break
            try:
                if not deliver_outbox_once(outbox, cfg["backend_url"], limit=200):
                    break
            except (OSError, sqlite3.Error):
                break
    print(f"Collector stopped. {outbox.count()} event(s) remain queued for next launch. capture_health={capture_health}")


def main() -> None:
    from shared.settings_path import settings_path

    parser = argparse.ArgumentParser(description="Local-first workflow observation collector")
    parser.add_argument("--config", default=str(settings_path(ROOT)))
    args = parser.parse_args()
    raise SystemExit(run(Path(args.config)))

if __name__ == "__main__":
    main()
