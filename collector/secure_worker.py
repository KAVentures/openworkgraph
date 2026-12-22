from __future__ import annotations

import argparse
import copy
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import httpx

from server.local_auth import ensure_api_token
from shared.capture_control import prepare_recordable_event as _prepare_recordable, read_state
from shared.capture_files import capture_ids, captured_at, event_capture_paths, remove_capture_files
from shared.settings_path import settings_path

_real_post = httpx.post


def _authenticated_post(url, *args, **kwargs):
    headers = dict(kwargs.pop("headers", {}) or {})
    headers.setdefault("Authorization", f"Bearer {ensure_api_token()}")
    return _real_post(url, *args, headers=headers, **kwargs)


httpx.post = _authenticated_post

from . import main as base  # noqa: E402

_real_persist = base.persist_event
_real_screenshot = base.screenshot
_real_activity_record = base.ActivityTracker.record


def prepare_recordable_event(event):
    """Capture-control boundaries, without leaving dropped evidence's captures on disk.

    A span that began inside a range the user deleted is dropped, and one that
    crosses into it is clipped. Its screenshots, recognized text and manifests
    were already written while it was open, so remove the captures of a dropped
    event and those a clipped span took after its new end.
    """
    prepared = _prepare_recordable(event)
    try:
        return _settle_captures(event, prepared)
    except Exception:
        return prepared


def _settle_captures(event, prepared):
    capture_dir, root = Path(base.S_SCREEN), Path(base.LOCAL_DIR)
    if prepared is None:
        remove_capture_files(event_capture_paths(event.get("screenshot_path"), event.get("metadata"), capture_dir), root)
        return None
    duration = float(prepared.get("duration_seconds") or 0.0)
    if duration >= float(event.get("duration_seconds") or 0.0):
        return prepared
    ids = capture_ids(prepared.get("metadata"))
    start = datetime.fromisoformat(str(prepared.get("observed_at")).replace("Z", "+00:00"))
    end = start + timedelta(seconds=duration)
    dropped = set()
    for capture_id in ids:
        taken = captured_at(capture_dir, capture_id)
        if taken is not None and taken >= end:
            dropped.add(capture_id)
    if not dropped:
        return prepared
    remove_capture_files([str(capture_dir / f"{capture_id}-m1.jpg") for capture_id in dropped], root)
    out = copy.deepcopy(prepared)
    capture = dict(out["metadata"]["screen_capture"])
    kept = [value for value in capture.get("capture_ids") or [] if value not in dropped]
    capture["capture_ids"], capture["capture_count"] = kept, len(kept)
    if capture.get("capture_id") in dropped:
        out["screenshot_path"] = None
    out["metadata"]["screen_capture"] = capture
    if not kept:
        out["metadata"].pop("screen_capture", None)
    return out


def _recording() -> bool:
    try:
        return read_state().get("state") == "recording"
    except Exception:
        return False


def _controlled_persist(event, outbox, **kwargs):
    # Forward keyword options (the capture-health counters) unchanged: the
    # collector loop passes them on every call, and a narrower wrapper made
    # each persist raise in the app's capture worker.
    prepared = prepare_recordable_event(event)
    if prepared is None:
        return False
    return _real_persist(prepared, outbox, **kwargs)


def _controlled_screenshot(event_id: str, *args, **kwargs):
    if not _recording():
        return None
    return _real_screenshot(event_id, *args, **kwargs)


def _controlled_activity_record(self, kind, occurred_mono):
    if not _recording():
        return None
    return _real_activity_record(self, kind, occurred_mono)


base.persist_event = _controlled_persist
base.screenshot = _controlled_screenshot
base.ActivityTracker.record = _controlled_activity_record


def _watch_capture_state(initial_generation: int, done: threading.Event) -> None:
    # The existing collector loop already knows how to shut down cleanly: it
    # closes the current focus span, drains interaction work and retries its
    # durable local outbox. Reuse that path on every platform instead of relying
    # on process signal semantics (notably Windows TerminateProcess behavior).
    time.sleep(0.1)
    while not done.is_set():
        try:
            value = read_state()
            if value.get("state") != "recording" or int(value.get("generation") or 1) != initial_generation:
                base.STOP = True
                return
        except Exception:
            # Fail closed: a control-state read failure stops observation rather
            # than continuing to record without a trustworthy user control.
            base.STOP = True
            return
        done.wait(0.1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Authenticated OpenWorkGraph capture worker")
    root = Path(__file__).resolve().parents[1]
    parser.add_argument("--config", default=str(settings_path(root)))
    args = parser.parse_args()
    state = read_state()
    if state.get("state") != "recording":
        return
    generation = int(state.get("generation") or 1)
    done = threading.Event()
    monitor = threading.Thread(target=_watch_capture_state, args=(generation, done), daemon=True)
    monitor.start()
    try:
        code = base.run(Path(args.config).resolve())
    finally:
        done.set()
        monitor.join(timeout=1)
    raise SystemExit(code or 0)


if __name__ == "__main__":
    main()
