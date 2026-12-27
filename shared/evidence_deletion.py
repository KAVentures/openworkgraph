from __future__ import annotations

import copy
from contextlib import contextmanager
import json
import math
import os
import tempfile
import stat
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .config_file import replace_file

_LOCK = threading.RLock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse(value: str | None) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(timezone.utc)
    except Exception:
        return None


def data_dir() -> Path:
    root = Path(__file__).resolve().parents[1]
    path = Path(os.getenv("WORKFLOW_OBSERVER_DATA", root / "data"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def state_path() -> Path:
    return data_dir() / "evidence_deletions.json"


def audit_path() -> Path:
    return data_dir() / "evidence_deletion_audit.jsonl"


def normalize_range(since: str, until: str) -> tuple[str, str]:
    start = _parse(since)
    end = _parse(until)
    if start is None or end is None:
        raise ValueError("since and until must be timezone-aware ISO timestamps")
    if end <= start:
        raise ValueError("until must be later than since")
    return start.isoformat(), end.isoformat()


def event_overlaps_range(event: dict[str, Any], since: str, until: str) -> bool:
    """Return whether an event contributes evidence inside [since, until)."""
    normalized_since, normalized_until = normalize_range(since, until)
    range_start = _parse(normalized_since)
    range_end = _parse(normalized_until)
    observed = _parse(str(event.get("observed_at") or ""))
    if range_start is None or range_end is None or observed is None:
        return False
    duration = max(0.0, float(event.get("duration_seconds") or 0.0))
    if duration <= 0:
        return range_start <= observed < range_end
    finish = observed + timedelta(seconds=duration)
    return observed < range_end and finish > range_start


def _coalesce(intervals: list[dict[str, Any]]) -> list[dict[str, str]]:
    parsed: list[tuple[datetime, datetime]] = []
    for item in intervals:
        if not isinstance(item, dict):
            continue
        start = _parse(str(item.get("since") or ""))
        end = _parse(str(item.get("until") or ""))
        if start is None or end is None or end <= start:
            continue
        parsed.append((start, end))
    parsed.sort(key=lambda x: x[0])
    merged: list[tuple[datetime, datetime]] = []
    for start, end in parsed:
        if merged and start <= merged[-1][1]:
            previous_start, previous_end = merged[-1]
            merged[-1] = (previous_start, max(previous_end, end))
        else:
            merged.append((start, end))
    return [
        {"since": start.isoformat(), "until": end.isoformat(), "reason": "user_deleted"}
        for start, end in merged
    ]


class DeletionStateUnavailable(RuntimeError):
    """The persisted deletion boundary cannot be safely established."""


def _unique_json_object(pairs):
    value = {}
    for key, child in pairs:
        if key in value:
            raise ValueError("Duplicate deletion registry field")
        value[key] = child
    return value


def _read_interval_state(path: Path, *, prior_audit: Path | None = None) -> dict[str, Any]:
    """Distinguish a genuinely new registry from an unreadable existing one.

    Never convert malformed entries to an empty set of deleted times.
    Keep the original file untouched; callers must stop persistence/sharing
    rather than assume deletion did not happen.
    """
    try:
        # Refuse non-regular files (including dangling symlinks and FIFOs).
        # O_NONBLOCK/O_NOFOLLOW further protect the check-to-open window on
        # platforms that expose them.
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
        flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        if path.is_symlink():
            raise ValueError("Invalid deletion registry file")
        fd = os.open(path, flags)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError("Invalid deletion registry file")
            with os.fdopen(fd, "r", encoding="utf-8", closefd=False) as handle:
                value = json.load(handle, object_pairs_hook=_unique_json_object)
        finally:
            os.close(fd)
        if not isinstance(value, dict) or type(value.get("version")) is not int or value["version"] != 1:
            raise ValueError("Unsupported deletion registry version")
        intervals = value.get("intervals")
        if not isinstance(intervals, list):
            raise ValueError("Invalid deletion interval list")
        for item in intervals:
            if not isinstance(item, dict):
                raise ValueError("Invalid deletion interval")
            start = _parse(item.get("since")) if isinstance(item.get("since"), str) else None
            end = _parse(item.get("until")) if isinstance(item.get("until"), str) else None
            if start is None or end is None or end <= start:
                raise ValueError("Invalid deletion interval")
        return {"version": 1, "intervals": _coalesce(intervals)}
    except FileNotFoundError as exc:
        # An audit is evidence that the missing ordinary registry may have
        # contained prior deletion boundaries. Do not start it over silently.
        if prior_audit is not None:
            try:
                if prior_audit.stat().st_size:
                    raise DeletionStateUnavailable("Deletion registry missing despite prior audit") from exc
            except FileNotFoundError:
                pass
            except OSError as audit_error:
                raise DeletionStateUnavailable("Deletion audit unavailable") from audit_error
        return {"version": 1, "intervals": []}
    except (OSError, ValueError, TypeError, RecursionError, OverflowError) as exc:
        raise DeletionStateUnavailable("Deletion registry unavailable or invalid") from exc


@contextmanager
def _registry_writer(path: Path, *, timeout: float = 5.0):
    """Coordinate read-modify-write across cooperating local processes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_name(path.name + ".lock")
    if lock_path.is_symlink():
        raise DeletionStateUnavailable("Invalid deletion registry lock")
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(lock_path, flags, 0o600)
    deadline = time.monotonic() + timeout
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise DeletionStateUnavailable("Deletion registry lock is not a regular file")
        while True:
            try:
                if os.name == "nt":
                    import msvcrt
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if time.monotonic() >= deadline:
                    raise DeletionStateUnavailable("Deletion registry lock unavailable") from exc
                time.sleep(min(0.01, max(0.0, deadline - time.monotonic())))
        yield
    finally:
        # Descriptor close releases the advisory lock. Never unlink the
        # lock inode during ordinary operation.
        os.close(fd)


def local_evidence_write_lock(root: Path):
    """Serialize recorder auxiliary-file append/rotation with range rewriting.

    The canonical SQLite transaction remains separate. Current-version
    recorder and deletion workers must use this lock for the JSONL pair.
    """
    return _registry_writer(Path(root) / "events.jsonl")


def _write_interval_state(path: Path, value: dict[str, Any]) -> dict[str, Any]:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + "-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        replace_file(tmp_name, path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        # Persist the directory entry where supported; Windows does not
        # expose portable directory fsync through Python.
        if os.name == "posix" and hasattr(os, "O_DIRECTORY"):
            directory_fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
    finally:
        try:
            os.unlink(tmp_name)
        except FileNotFoundError:
            pass
    return copy.deepcopy(value)


def read_state(*, root: Path | None = None) -> dict[str, Any]:
    with _LOCK:
        path = state_path() if root is None else Path(root) / "evidence_deletions.json"
        return _read_interval_state(path, prior_audit=path.with_name("evidence_deletion_audit.jsonl"))


def add_tombstone(since: str, until: str) -> dict[str, Any]:
    normalized_since, normalized_until = normalize_range(since, until)
    with _LOCK:
        path = state_path()
        with _registry_writer(path):
            value = _read_interval_state(path, prior_audit=audit_path())
            value["intervals"] = _coalesce([
                *value["intervals"],
                {"since": normalized_since, "until": normalized_until, "reason": "user_deleted"},
            ])
            return _write_interval_state(path, value)


def timestamp_is_deleted(observed_at: str | None, *, state: dict[str, Any] | None = None) -> bool:
    observed = _parse(observed_at)
    if observed is None:
        return False
    value = state if state is not None else read_state()
    for item in value.get("intervals") or []:
        start = _parse(str(item.get("since") or ""))
        end = _parse(str(item.get("until") or ""))
        if start is not None and end is not None and start <= observed < end:
            return True
    return False


def event_intersects_deleted_range(event: dict[str, Any], *, state: dict[str, Any]) -> bool:
    """Check a previously stored event before export or synchronization.

    Unlike ingestion clipping, an already retained event overlapping a
    tombstone must not be sent: its metadata may describe the deleted
    interval. Unclassifiable observations cannot be established as outside
    the range. Fail closed without treating them as successfully exported.
    """
    intervals = state["intervals"]
    if not intervals:
        return False
    observed = _parse(event.get("observed_at"))
    if observed is None:
        raise ValueError("Unclassifiable stored evidence time")
    try:
        duration = float(event.get("duration_seconds") or 0)
        if not math.isfinite(duration) or duration < 0:
            raise ValueError
        finish = observed + timedelta(seconds=duration)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Unclassifiable stored evidence interval") from exc
    for item in intervals:
        start, end = _parse(item["since"]), _parse(item["until"])
        if start is None or end is None or end <= start:
            raise DeletionStateUnavailable("Invalid deletion interval")
        if (start <= observed < end if duration == 0 else observed < end and finish > start):
            return True
    return False


def prepare_recordable_event(event: dict[str, Any], *, state: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Prevent deleted local evidence from being recreated by late delivery.

    Events whose timestamp falls inside a deleted range are discarded. A duration
    event that starts before a deleted range but crosses into it is clipped at the
    first deletion boundary. We intentionally do not synthesize a post-deletion
    tail because doing so could reconstruct evidence the user asked to remove.
    """
    value = state if state is not None else read_state()
    start = _parse(str(event.get("observed_at") or ""))
    if start is None:
        return dict(event)
    if timestamp_is_deleted(str(event.get("observed_at") or ""), state=value):
        return None

    duration = max(0.0, float(event.get("duration_seconds") or 0.0))
    if duration <= 0:
        return dict(event)
    finish = start + timedelta(seconds=duration)
    boundary: datetime | None = None
    for item in value.get("intervals") or []:
        deleted_start = _parse(str(item.get("since") or ""))
        deleted_end = _parse(str(item.get("until") or ""))
        if deleted_start is None or deleted_end is None:
            continue
        if deleted_start <= start < deleted_end:
            return None
        if start < deleted_start < finish and (boundary is None or deleted_start < boundary):
            boundary = deleted_start
    if boundary is None:
        return dict(event)

    clipped = copy.deepcopy(event)
    clipped["duration_seconds"] = max(0.0, (boundary - start).total_seconds())
    metadata = clipped.get("metadata")
    if not isinstance(metadata, dict):
        metadata = {}
        clipped["metadata"] = metadata
    metadata["local_deletion_clipped"] = True
    metadata["local_deletion_original_duration_seconds"] = duration
    return clipped if clipped["duration_seconds"] > 0 else None


def audit_deletion(
    *,
    since: str,
    until: str,
    deleted_events: int,
    pruned_outbox_events: int,
    skipped_gateway_rows: int,
    screenshots_removed: int,
) -> None:
    normalized_since, normalized_until = normalize_range(since, until)
    record = {
        "deleted_at": _now(),
        "since": normalized_since,
        "until": normalized_until,
        "deleted_events": max(0, int(deleted_events)),
        "pruned_outbox_events": max(0, int(pruned_outbox_events)),
        "skipped_gateway_rows": max(0, int(skipped_gateway_rows)),
        "screenshots_removed": max(0, int(screenshots_removed)),
    }
    path = audit_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
        try:
            os.chmod(path, 0o600)
        except Exception:
            pass
