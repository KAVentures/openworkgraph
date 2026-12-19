"""Local screen-capture files that belong to an event.

Full screen capture writes ``<id>-m<n>.jpg`` per monitor, a ``<id>.json``
manifest and, with OCR, ``<id>.txt`` into the screenshots folder. A focus span
stores its first capture in ``screenshot_path`` and lists every capture taken
while it stayed open in ``metadata.screen_capture.capture_ids``. Every path
that drops an event (deletion, retention, never-record, late delivery into a
deleted range) uses these helpers so none of those files outlives it.
"""
from __future__ import annotations

import glob
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

FULL_CAPTURE_IMAGE_RE = re.compile(r"^(?P<capture>.+)-m\d+\.jpg$")
CAPTURE_ID_RE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z_-]{0,63}$")


def _metadata(value: Any) -> dict[str, Any]:
    if isinstance(value, str):
        try:
            value = json.loads(value or "{}")
        except (TypeError, ValueError):
            return {}
    return value if isinstance(value, dict) else {}


def capture_ids(metadata: Any) -> list[str]:
    """Safe capture ids an event's metadata lists, first capture included."""
    capture = _metadata(metadata).get("screen_capture")
    if not isinstance(capture, dict):
        return []
    ids = capture.get("capture_ids")
    ids = list(ids) if isinstance(ids, list) else []
    if isinstance(capture.get("capture_id"), str):
        ids.append(capture["capture_id"])
    return list(dict.fromkeys(i for i in ids if isinstance(i, str) and CAPTURE_ID_RE.match(i)))


def event_capture_paths(screenshot_path: Any, metadata: Any, capture_dir: Path) -> list[str]:
    """Every local screen capture an event refers to.

    Ids only ever name files inside a capture directory, never the data root:
    the stored screenshot's folder when it is one, otherwise ``capture_dir``.
    """
    paths: list[str] = []
    if isinstance(screenshot_path, str) and screenshot_path:
        paths.append(screenshot_path)
    ids = capture_ids(metadata)
    if not ids:
        return paths
    stored = Path(paths[0]).expanduser().parent if paths else None
    directory = stored if stored is not None and stored.name == "screenshots" else capture_dir
    paths.extend(str(directory / f"{capture_id}-m1.jpg") for capture_id in ids)
    return list(dict.fromkeys(paths))


def capture_set(path: Path) -> list[Path]:
    """The stored screenshot plus the rest of its full-screen capture set."""
    match = FULL_CAPTURE_IMAGE_RE.match(path.name)
    if not match:
        return [path]
    capture = match.group("capture")
    siblings = [p for p in path.parent.glob(f"{glob.escape(capture)}-m*.jpg") if FULL_CAPTURE_IMAGE_RE.match(p.name)
                and FULL_CAPTURE_IMAGE_RE.match(p.name).group("capture") == capture]
    return [path, *siblings, path.parent / f"{capture}.txt", path.parent / f"{capture}.json"]


def remove_capture_files(paths: Iterable[str], root: Path) -> int:
    """Delete only capture paths that resolve inside ``root``.

    Returns the number of images removed; a full capture's manifest and
    recognized-text file go with it.
    """
    root = root.resolve()
    removed = 0
    seen: set[Path] = set()
    for raw in paths:
        try:
            path = Path(raw).expanduser().resolve()
            path.relative_to(root)
        except Exception:
            continue
        for item in capture_set(path):
            if item in seen:
                continue
            seen.add(item)
            try:
                if item.is_file():
                    item.unlink()
                    if item.suffix == ".jpg":
                        removed += 1
            except Exception:
                continue
    return removed


def captured_at(capture_dir: Path, capture_id: str) -> datetime | None:
    """When a capture was taken: its manifest's stamp, else the image's mtime."""
    if not CAPTURE_ID_RE.match(capture_id):
        return None
    try:
        manifest = json.loads((capture_dir / f"{capture_id}.json").read_text(encoding="utf-8"))
        stamp = datetime.fromisoformat(str(manifest.get("captured_at")).replace("Z", "+00:00"))
        if stamp.tzinfo is not None:
            return stamp
    except (OSError, TypeError, ValueError, AttributeError):
        pass
    try:
        return datetime.fromtimestamp((capture_dir / f"{capture_id}-m1.jpg").stat().st_mtime, tz=timezone.utc)
    except (OSError, ValueError, OverflowError):
        return None


__all__ = [
    "CAPTURE_ID_RE", "FULL_CAPTURE_IMAGE_RE", "capture_ids", "capture_set", "captured_at",
    "event_capture_paths", "remove_capture_files",
]
