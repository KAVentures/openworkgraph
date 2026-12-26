"""Opt-in full screen capture: every monitor, native resolution, optional OCR.

Off by default. When the user sets ``screen_capture_mode`` to ``"full"`` the
recorder captures every connected monitor at native resolution when a focus
span starts, on each click/scroll, after each pause in typing or other input,
and every ``screenshot_interval_seconds`` while a span stays open. A monitor
that shows the same as in its last picture is not saved again. With
``screen_text_ocr_enabled`` the text in the pictures is recognized on this
computer (see ``collector/screen_text.py``) and kept in a local sidecar file.
The oldest pictures go when they take more than ``screen_capture_max_gb``.

Everything stays on this device: images, text and the per-capture manifest are
written under the local screenshots folder and are never uploaded by this
module. The user's never-record lists still apply: excluded apps and titles are
never captured, and pausing the recorder stops capture.
"""
from __future__ import annotations

import glob
import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from shared.recording_limits import screens_allowed

MODES = ("off", "full")
FULL_QUALITY = 90
MIN_INTERVAL_SECONDS = 2.0
PAUSE_SECONDS = 1.5  # input that stops this long is a finished word, click or scroll
DEFAULT_MAX_GB = 10.0
CURSOR_SHARE = 1 / 20_000  # a smaller part of the screen than this changed: a blinking cursor, not something new


class Unchanged(Exception):
    """Every monitor shows what its last picture shows, so nothing was saved."""


class LastPictures:
    """What each monitor showed last, in memory only."""

    def __init__(self) -> None:
        self._lock, self._shown = threading.Lock(), {}

    def same(self, monitor: int, image: Any) -> bool:
        from PIL import ImageChops
        grey = image.convert("L")
        with self._lock:
            before = self._shown.get(monitor)
            if before is not None and before.size == grey.size:
                changed = sum(ImageChops.difference(before, grey).histogram()[16:])
                if changed <= grey.width * grey.height * CURSOR_SHARE:
                    return True  # still compared with the saved picture, so that small changes add up
            self._shown[monitor] = grey
            return False

    def forget(self) -> None:
        with self._lock:
            self._shown.clear()


def mode(cfg: dict[str, Any] | None) -> str:
    value = (cfg or {}).get("screen_capture_mode", "off")
    return value if value in MODES else "off"


def full_mode(cfg: dict[str, Any] | None) -> bool:
    return mode(cfg) == "full" and screens_allowed()


def interval_seconds(cfg: dict[str, Any] | None) -> float:
    try:
        value = float((cfg or {}).get("screenshot_interval_seconds", 20))
    except (TypeError, ValueError):
        value = 20.0
    return max(MIN_INTERVAL_SECONDS, value)


def max_bytes(cfg: dict[str, Any] | None) -> int:
    try:
        value = float((cfg or {}).get("screen_capture_max_gb", DEFAULT_MAX_GB))
    except (TypeError, ValueError):
        value = DEFAULT_MAX_GB
    return int(max(0.5, value) * 1e9)


def mask_regions(image: Any, monitor: dict[str, Any], windows: Any) -> int:
    """Black out the parts of ``windows`` (desktop coordinates) on this monitor.

    Monitor bounds and window bounds share the desktop coordinate space; the
    image may have more pixels than that space (Retina), so scale per axis.
    Returns how many windows were masked on this monitor.
    """
    from PIL import ImageDraw

    left, top = float(monitor.get("left", 0)), float(monitor.get("top", 0))
    width, height = float(monitor.get("width") or image.size[0]), float(monitor.get("height") or image.size[1])
    sx, sy = image.size[0] / width, image.size[1] / height
    draw = ImageDraw.Draw(image)
    masked = 0
    for window in windows or ():
        x0, y0 = max(window.left, left), max(window.top, top)
        x1, y1 = min(window.left + window.width, left + width), min(window.top + window.height, top + height)
        if x1 <= x0 or y1 <= y0:
            continue
        # Round outward so no edge pixel of an excluded window survives.
        box = (int((x0 - left) * sx), int((y0 - top) * sy),
               int(-(-(x1 - left) * sx // 1)) - 1, int(-(-(y1 - top) * sy // 1)) - 1)
        draw.rectangle(box, fill=(0, 0, 0))
        masked += 1
    return masked


def capture_all_monitors(
    event_id: str, directory: Path, *, grabber: Any = None,
    mask_windows: Any = None, mask_status: str = "not_checked", last: LastPictures | None = None,
) -> dict[str, Any] | None:
    """Capture every monitor; return the manifest, or None when nothing was captured.

    ``grabber`` is an ``mss``-compatible object for tests; normally ``mss.mss()``.
    ``mask_windows`` are never-record windows to black out before each image is
    saved or its text is read; ``mask_status`` says whether they could be
    listed at all on this system. With ``last``, monitors that did not change are
    left out, and ``Unchanged`` is raised when none did.
    """
    try:
        from PIL import Image

        if grabber is None:
            import mss

            grabber = mss.mss()
        with grabber as sct:
            # monitors[0] is the union of all screens; 1..n are the real monitors.
            monitors = list(sct.monitors[1:]) or list(sct.monitors[:1])
            images: list[dict[str, Any]] = []
            masked = 0
            for index, monitor in enumerate(monitors, start=1):
                shot = sct.grab(monitor)
                image = Image.frombytes("RGB", shot.size, shot.rgb)
                masked += mask_regions(image, monitor, mask_windows)
                if last is not None and last.same(index, image):
                    continue
                path = directory / f"{event_id}-m{len(images) + 1}.jpg"
                image.save(path, format="JPEG", quality=FULL_QUALITY, optimize=True)
                images.append({"path": str(path), "monitor": index,
                               "width": int(shot.size[0]), "height": int(shot.size[1])})
    except Exception:
        if last is not None:
            last.forget()  # what was seen may not have been saved
        _discard_partial(event_id, directory)
        return None
    if not images:
        if last is not None and monitors:
            raise Unchanged
        return None
    manifest: dict[str, Any] = {
        "mode": "full",
        "event_id": event_id,
        # Lets a span clipped by a later deletion drop the captures after its end.
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "monitor_count": len(monitors),
        "images": images,
        "ocr_status": "disabled",
        "never_record_masking": {"status": mask_status, "masked_regions": masked},
        "text_path": None,
        "text_characters": 0,
        "stored": "local_only",
    }
    try:
        (directory / f"{event_id}.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    except OSError:
        # A full disk must not stop the recorder or leave untracked files.
        if last is not None:
            last.forget()
        _discard_partial(event_id, directory)
        return None
    return manifest


def _discard_partial(event_id: str, directory: Path) -> None:
    """Remove what a failed capture already wrote.

    A capture without its manifest is referenced by no event, so retention and
    deletion could never find it again.
    """
    stem = glob.escape(event_id)
    for path in (*directory.glob(f"{stem}-m*.jpg"), directory / f"{event_id}.txt", directory / f"{event_id}.json"):
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


def event_summary(manifest: dict[str, Any] | None) -> dict[str, Any]:
    """Counts for event metadata; paths and recognized text stay in the local manifest."""
    if not manifest:
        return {}
    return {"screen_capture": {
        "mode": "full",
        "capture_id": manifest["event_id"],
        "monitor_count": manifest["monitor_count"],
        "ocr_status": manifest["ocr_status"],
        "text_captured": bool(manifest["text_characters"]),
        # Counts only: whether never-record windows elsewhere on screen could be
        # found, and how many regions were blacked out.
        "never_record_masking": dict(manifest.get("never_record_masking") or {"status": "not_checked"}),
        "stored": "local_only",
    }}


__all__ = ["LastPictures", "MODES", "Unchanged", "capture_all_monitors", "event_summary", "full_mode", "interval_seconds", "max_bytes",
           "mode"]
