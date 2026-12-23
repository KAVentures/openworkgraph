"""Owner-managed offline declarations, separate from captured evidence.

One canonical file per declared local day, replaced whole when intervals are
added to it (``add_to_day``). No AI or Gateway reads.
Existing retention and time-range deletion invoke this store explicitly.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import re
import stat
import threading
from typing import Any

from shared import offline_work_log as contract
from shared.evidence_deletion import (DeletionStateUnavailable, _registry_writer,
                                      event_intersects_deleted_range, event_overlaps_range, read_state)
from shared.history_policy import policy_path, read_policy, retention_deletion_paused

from .local_auth import auth_dir

_LOCK = threading.RLock()
_MAX_DAYS = 30
_MAX_FILES = 32
_NAME = re.compile(r"\d{4}-\d{2}-\d{2}\.json")


def _directory(*, create: bool = False) -> Path:
    path = auth_dir() / "offline-work-days"
    if create:
        path.mkdir(mode=0o700, exist_ok=True)
    if path.exists() or path.is_symlink():
        info = path.lstat()
        if not stat.S_ISDIR(info.st_mode) or (os.name == "posix" and info.st_mode & 0o077):
            raise ValueError("unsafe offline declaration directory")
    return path


def _recover(directory: Path) -> None:
    # Only the reserved staging name may be discarded, never a day file.
    pending = directory / ".owg-day-v1.pending"
    try:
        info = pending.lstat()
    except FileNotFoundError:
        return
    if (not stat.S_ISREG(info.st_mode) or info.st_size > contract.MAX_BYTES
            or (os.name == "posix" and info.st_mode & 0o077)):
        raise ValueError("unsafe offline staging file")
    if info.st_nlink == 2:
        # POSIX interruption between exclusive publication and unlink.
        packet = _read_packet(pending)
        published = directory / (packet["local_day"] + ".json")
        if not os.path.samestat(info, published.lstat()):
            raise ValueError("unexpected offline staging link")
    elif info.st_nlink != 1:
        raise ValueError("unexpected offline staging links")
    pending.unlink()


def _read_packet(path: Path) -> dict:
    with path.open("rb") as stream:
        return contract.validate_day_log(contract._read(stream))


@contextmanager
def _journal():
    # Keep the process lock outside the strict day-file inventory. An active
    # writer's staging file must never be treated as an interrupted save.
    with _LOCK:
        try:
            with _registry_writer(auth_dir() / "offline-work-days"):
                _recover(_directory())
                yield
        except DeletionStateUnavailable as exc:
            raise ValueError("offline journal unavailable") from exc


def _publish(target: Path, packet: dict) -> None:
    pending = target.with_name(".owg-day-v1.pending")
    contract.write_new(pending, packet)
    try:
        if os.name == "nt":
            # Windows rename refuses an existing destination.
            pending.rename(target)
        else:
            # POSIX rename can overwrite an existing declaration. Link exclusively.
            os.link(pending, target)
            pending.unlink()
    except OSError:
        _recover(target.parent)
        raise
    if os.name == "posix":
        fd = os.open(target.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _files() -> list[Path]:
    path = _directory()
    if not path.exists():
        return []
    entries = []
    for item in path.iterdir():
        if len(entries) >= _MAX_FILES or not _NAME.fullmatch(item.name):
            raise ValueError("unexpected offline declaration inventory")
        info = item.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_size > contract.MAX_BYTES
                or (os.name == "posix" and info.st_mode & 0o077)):
            raise ValueError("unsafe offline declaration file")
        entries.append(item)
    return sorted(entries)


def _read(path: Path) -> dict:
    packet = _read_packet(path)
    if path.name != packet["local_day"] + ".json":
        raise ValueError("offline declaration filename mismatch")
    return packet


def _cutoff(now: datetime) -> datetime | None:
    # Do not silently use the legacy uninitialized retention fallback.
    if not policy_path().is_file():
        return None
    policy = read_policy()
    if policy.get("onboarding_complete") is not True:
        return None
    retention = policy["human_retention"]
    mode = retention.get("mode")
    if mode == "forever":
        return now - timedelta(days=_MAX_DAYS)
    if mode == "days" and type(retention.get("days")) is int:
        return now - timedelta(days=min(_MAX_DAYS, retention["days"]))
    return None


def _event(row: dict) -> dict:
    return {"observed_at": row["started_at"], "duration_seconds": row["declared_elapsed_seconds"]}


def _eligible(packet: dict, cutoff: datetime | None, now: datetime, boundary: dict) -> bool:
    return cutoff is not None and all(
        cutoff <= contract._instant(row["started_at"]) < contract._instant(row["ended_at"]) <= now
        and not event_intersects_deleted_range(_event(row), state=boundary)
        for row in packet["intervals"])


def _prune(now: datetime) -> int:
    paths = _files()
    if not paths or retention_deletion_paused():
        # Days stay hidden (no cutoff) but are not deleted while damaged.
        return 0
    cutoff, boundary = _cutoff(now), read_state()
    removed = 0
    for path in paths:
        if not _eligible(_read(path), cutoff, now, boundary):
            path.unlink()
            removed += 1
    return removed


def prune() -> int:
    with _journal():
        return _prune(datetime.now(timezone.utc))


def list_days() -> dict:
    with _journal():
        now = datetime.now(timezone.utc)
        _prune(now)
        hidden = retention_deletion_paused()
        return {"days": [] if hidden else [_read(path) for path in reversed(_files())],
                "storage_allowed": _cutoff(now) is not None,
                "max_retention_days": _MAX_DAYS,
                "provenance": "explicit_user_self_report_unverified"}


def _replace(target: Path, packet: dict) -> None:
    """Atomically swap a published day for a new canonical packet.

    The staging file is the same reserved name as a new save, so an
    interruption before the swap leaves the published day and a draft that
    the next journal operation discards.
    """
    pending = target.with_name(".owg-day-v1.pending")
    contract.write_new(pending, packet)
    try:
        os.replace(pending, target)
    except OSError:
        _recover(target.parent)
        raise
    if os.name == "posix":
        fd = os.open(target.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _check_admissible(packet: dict, now: datetime, *, other_days: list[Path]) -> None:
    if not _eligible(packet, _cutoff(now), now, read_state()):
        raise ValueError("declaration outside current retention or deletion boundary")
    # No duplicate time across calendar days/time zones.
    for path in other_days:
        for a in _read(path)["intervals"]:
            for b in packet["intervals"]:
                if event_overlaps_range(_event(a), b["started_at"], b["ended_at"]):
                    raise ValueError("declaration overlaps a saved day")


def add_to_day(*, day: str, zone: str, intervals: Any, confirm_self_report: bool) -> dict:
    """Add intervals to a day's declaration, creating the day when it has none.

    The merged day is rebuilt and validated as one canonical declaration, so
    overlapping intervals are refused, and it replaces the earlier file
    atomically under the journal lock. Retention, range deletion and the
    receipt treat it like any other saved day.
    """
    addition = contract.build_day_log(day=day, zone=zone, intervals=intervals,
                                      confirm_self_report=confirm_self_report)
    with _journal():
        now = datetime.now(timezone.utc)
        _prune(now)
        existing = _files()
        current = [path for path in existing if path.name == day + ".json"]
        if not current:
            return _save_new(addition, now, existing)
        target = current[0]
        previous = _read(target)
        if previous["time_zone"] != zone:
            raise ValueError("day already saved with a different time zone")
        rows = [{key: row[key] for key in ("category", "started_at", "ended_at")}
                for row in previous["intervals"] + addition["intervals"]]
        packet = contract.build_day_log(day=day, zone=zone, intervals=rows, confirm_self_report=True)
        _check_admissible(packet, now, other_days=[path for path in existing if path != target])
        _replace(target, packet)
        later = datetime.now(timezone.utc)
        if not _eligible(packet, _cutoff(later), later, read_state()):
            # Put the earlier day back; pruning judges it on its own.
            _replace(target, previous)
            _prune(later)
            raise ValueError("declaration boundary changed")
        return packet


def save_day(*, day: str, zone: str, intervals: Any, confirm_self_report: bool) -> dict:
    packet = contract.build_day_log(day=day, zone=zone, intervals=intervals,
                                    confirm_self_report=confirm_self_report)
    with _journal():
        now = datetime.now(timezone.utc)
        _prune(now)
        return _save_new(packet, now, _files())


def _save_new(packet: dict, now: datetime, existing: list[Path]) -> dict:
    day = packet["local_day"]
    _check_admissible(packet, now, other_days=existing)
    if len(existing) >= _MAX_FILES:
        raise ValueError("offline declaration capacity reached")
    target = _directory(create=True) / (day + ".json")
    _publish(target, packet)
    # Recheck policy/tombstone after creation. Normal range deletion also
    # uses this store lock, and readers prune against the current boundary.
    if not _eligible(packet, _cutoff(datetime.now(timezone.utc)), datetime.now(timezone.utc), read_state()):
        target.unlink()
        raise ValueError("declaration boundary changed")
    return packet


def delete_day(day: str) -> int:
    if type(day) is not str or not _NAME.fullmatch(day + ".json"):
        raise ValueError("invalid day")
    with _journal():
        for path in _files():
            if path.name == day + ".json":
                path.unlink()
                return 1
        return 0


def _range(since: str, until: str, *, remove: bool) -> int:
    count = 0
    with _journal():
        for path in _files():
            packet = _read(path)
            if any(event_overlaps_range(_event(row), since, until) for row in packet["intervals"]):
                if remove:
                    # Delete the entire immutable day rather than silently
                    # rewriting its self-reported declaration.
                    path.unlink()
                count += 1
    return count


def delete_range(since: str, until: str) -> int:
    return _range(since, until, remove=True)


def count_range(since: str, until: str) -> int:
    return _range(since, until, remove=False)
