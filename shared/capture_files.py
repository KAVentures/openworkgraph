"""Local screen-capture files that belong to an event.

Full screen capture writes ``<id>-m<n>.jpg`` per monitor, a ``<id>.json``
manifest and, with OCR, ``<id>.txt`` into the screenshots folder. A focus span
stores its first capture in ``screenshot_path`` and lists every capture taken
while it stayed open in ``metadata.screen_capture.capture_ids``. Every path
that drops an event (deletion, retention, never-record, late delivery into a
deleted range) uses these helpers so none of those files outlives it.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

FULL_CAPTURE_IMAGE_RE = re.compile(r"^(?P<capture>.+)-m\d+\.jpg$")
MAX_MONITORS = 32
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
    # By name, never by listing the folder: it can hold hundreds of thousands of files.
    others = [other for number in range(1, MAX_MONITORS + 1)
              if (other := path.parent / f"{capture}-m{number}.jpg") != path and other.exists()]
    return [path, *others, path.parent / f"{capture}.txt", path.parent / f"{capture}.json"]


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


def _capture_of(name: str) -> str | None:
    """The capture id a screenshots-folder file belongs to, if it is a capture file."""
    match = FULL_CAPTURE_IMAGE_RE.match(name)
    stem, _, suffix = name.rpartition(".")
    capture = match.group("capture") if match else stem
    if suffix not in {"jpg", "txt", "json"} or not CAPTURE_ID_RE.match(capture):
        return None
    return capture


def remove_captures_before(capture_dir: Path, before: datetime) -> int:
    """Delete every capture set in ``capture_dir`` taken before ``before``.

    History retention deletes captures with the events that list them. This
    also removes capture files no event lists any more, such as interval
    captures that earlier versions left behind when their span was deleted.
    A capture's time is its manifest's stamp, else the newest of its files'
    modification times. Only capture-named regular files directly in the
    folder are touched. Returns the number of capture sets removed.
    """
    if before.tzinfo is None:
        raise ValueError("before must be timezone-aware")
    groups: dict[str, list[Path]] = {}
    try:
        entries = list(capture_dir.iterdir())
    except OSError:
        return 0
    for entry in entries:
        capture = _capture_of(entry.name)
        if capture is None:
            continue
        try:
            if entry.is_symlink() or not entry.is_file():
                continue
        except OSError:
            continue
        groups.setdefault(capture, []).append(entry)
    removed = 0
    for capture, files in groups.items():
        stamp = None
        if (capture_dir / f"{capture}.json") in files:
            try:
                manifest = json.loads((capture_dir / f"{capture}.json").read_text(encoding="utf-8"))
                parsed = datetime.fromisoformat(str(manifest.get("captured_at")).replace("Z", "+00:00"))
                stamp = parsed if parsed.tzinfo is not None else None
            except (OSError, TypeError, ValueError, AttributeError):
                stamp = None
        if stamp is None:
            try:
                stamp = max(datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc) for path in files)
            except (OSError, ValueError, OverflowError):
                continue
        if stamp >= before:
            continue
        gone = False
        for path in files:
            try:
                path.unlink()
                gone = True
            except FileNotFoundError:
                continue
            except OSError:
                continue
        removed += gone
    return removed


def used_bytes(capture_dir: Path) -> int:
    return sum(size for _when, size, _path in _pictures(capture_dir))


def _pictures(capture_dir: Path) -> list[tuple[float, int, str]]:
    found = []
    try:
        with os.scandir(capture_dir) as entries:
            for entry in entries:
                if entry.name.endswith(".jpg") and entry.is_file(follow_symlinks=False):
                    try:
                        about = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    found.append((about.st_mtime, about.st_size, entry.path))
    except OSError:
        pass
    return found


def trim_pictures(capture_dir: Path, max_bytes: int) -> int:
    """Delete the oldest captures, with their text, until the pictures fit. Returns how many images went."""
    found = sorted(_pictures(capture_dir))
    total = sum(size for _when, size, _path in found)
    if total <= max_bytes:
        return 0
    chosen, target = [], int(max_bytes * 0.95)  # a little more, so that this does not run for each new picture
    for _when, size, path in found:
        if total <= target:
            break
        chosen.append(path)
        total -= size
    return remove_capture_files(chosen, capture_dir)


__all__ = [
    "CAPTURE_ID_RE", "FULL_CAPTURE_IMAGE_RE", "capture_ids", "capture_set", "captured_at",
    "event_capture_paths", "remove_capture_files", "remove_captures_before",
    "trim_pictures", "used_bytes",
]
