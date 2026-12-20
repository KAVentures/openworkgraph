from __future__ import annotations

"""Local-only resolver dictionary for observed business and file references."""

from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import threading
import time
from typing import Any

_LOCK = threading.RLock()
_MAX_ITEMS = 5000
_REFRESH_SECONDS = 60
_REMEMBER_LOCK_SECONDS = 0.25
_FORGET_LOCK_SECONDS = 5.0


def _data_dir() -> Path:
    root = Path(__file__).resolve().parents[1]
    path = Path(os.getenv("WORKFLOW_OBSERVER_DATA", root / "data"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def _path() -> Path:
    return _data_dir() / ".local_reference_lookup.json"



@contextmanager
def _mutation_lock(timeout: float):
    """Serialize JSON read-modify-write across current collector/server processes.

    Readers still see an atomically replaced complete file. The lock file
    carries no evidence; the OS releases its advisory lock on process exit.
    Never unlink the lock file during normal use.
    """
    deadline = time.monotonic() + timeout
    if not _LOCK.acquire(timeout=max(0.0, deadline - time.monotonic())):
        raise TimeoutError("Local resolver mutation lock unavailable")
    try:
        lock_path = _path().with_suffix(".lock")
        flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(lock_path, flags, 0o600)
        locked = False
        try:
            while not locked:
                try:
                    if os.name == "nt":
                        import msvcrt
                        os.lseek(fd, 0, os.SEEK_SET)
                        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    locked = True
                except OSError as exc:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("Local resolver mutation lock unavailable") from exc
                    time.sleep(min(0.01, max(0.0, deadline - time.monotonic())))
            yield
        finally:
            # Closing the descriptor releases the lock, including on an
            # exception. Do not truncate or remove the shared lock inode.
            os.close(fd)
    finally:
        _LOCK.release()


def _read() -> dict[str, Any]:
    try:
        value = json.loads(_path().read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except Exception:
        return {}


def _write(value: dict[str, Any]) -> None:
    path = _path()
    fd, tmp = tempfile.mkstemp(prefix=".owg-ref-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, separators=(",", ":"))
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.chmod(tmp, 0o600)
        except Exception:
            pass
        os.replace(tmp, path)
    finally:
        try:
            if os.path.exists(tmp):
                os.unlink(tmp)
        except Exception:
            pass


def _trim(rows: dict[str, Any]) -> None:
    if len(rows) <= _MAX_ITEMS:
        return
    ordered = sorted(rows.items(), key=lambda item: str(item[1].get("updated_at") or ""))
    for key, _ in ordered[: len(rows) - _MAX_ITEMS]:
        rows.pop(key, None)


def _remember(bucket: str, token: str, entry: dict[str, Any]) -> None:
    """Refresh identical lookup entries at bounded intervals.

    updated_at is resolver maintenance/eviction metadata, never a work
    observation timestamp. Read the current store every time so deletion
    and changes to a reference are not masked by a process-local cache.
    """
    try:
        with _mutation_lock(_REMEMBER_LOCK_SECONDS):
            data = _read()
            refs = data.setdefault(bucket, {})
            now = datetime.now(timezone.utc)
            previous = refs.get(token)
            if isinstance(previous, dict) and all(previous.get(k) == v for k, v in entry.items()):
                try:
                    stamp = datetime.fromisoformat(str(previous.get("updated_at") or "").replace("Z", "+00:00"))
                    age = (now - stamp).total_seconds() if stamp.tzinfo is not None else -1
                    if 0 <= age < _REFRESH_SECONDS:
                        return
                except (TypeError, ValueError, OverflowError):
                    pass
            refs[token] = {**entry, "updated_at": now.isoformat()}
            _trim(refs)
            _write(data)
    except TimeoutError:
        # Resolver enrichment is optional; do not block canonical capture.
        # A later authorized observation can restore an unresolved pointer.
        return


def remember_resource_reference(reference: dict[str, Any], locator: str) -> None:
    token = str(reference.get("resource_ref") or "")
    locator = str(locator or "").strip()
    if not token.startswith("owg:r:") or not locator:
        return
    _remember("resources", token, {
        "provider": str(reference.get("provider") or ""),
        "resource_kind": str(reference.get("resource_kind") or ""),
        "host": str(reference.get("host") or ""),
        "resolver_locator": locator[:320],
    })


def remember_file_reference(reference: str, *, path: str, sha256: str, size: int, mtime_ns: int) -> None:
    if not str(reference).startswith("owg:f:") or not path or not sha256:
        return
    _remember("files", str(reference), {
        "path": str(path),
        "sha256": str(sha256).lower(),
        "size": max(0, int(size)),
        "mtime_ns": max(0, int(mtime_ns)),
    })


def resolve_resource_reference(reference: str) -> dict[str, Any] | None:
    value = _read().get("resources", {}).get(str(reference))
    return dict(value) if isinstance(value, dict) else None


def find_observed_resource_references(
    *, provider: str, resource_kind: str, host: str, locator: str,
    limit: int = 8,
) -> list[str]:
    """Find local pointers with an *exact* trusted provider record identity.

    This does not grant access to events and does not prove the observation is
    still retained. The caller must check each match through the normal
    record_graph evidence read and authorization/retention guard. Never return
    native IDs, untrusted titles or local resolver details.
    """
    import re

    requested = (str(provider), str(resource_kind), str(host), str(locator))
    if not all(requested) or len(requested[3]) > 320:
        return []
    entries = _read().get("resources", {})
    if not isinstance(entries, dict):
        return []
    matched: list[str] = []
    for ref, info in entries.items():
        if not re.fullmatch(r"owg:r:[0-9a-f]{32}", str(ref)):
            continue
        if not isinstance(info, dict):
            continue
        candidate = (
            str(info.get("provider") or ""),
            str(info.get("resource_kind") or ""),
            str(info.get("host") or ""),
            str(info.get("resolver_locator") or ""),
        )
        if candidate == requested:
            matched.append(str(ref))
    return sorted(matched)[:max(1, min(int(limit), 8))]


def resolve_file_reference(reference: str) -> dict[str, Any] | None:
    value = _read().get("files", {}).get(str(reference))
    return dict(value) if isinstance(value, dict) else None




LOCAL_REFERENCE_RE = re.compile(r"owg:(?:r:[0-9a-f]{32}|f:[0-9a-f]{24})")


def unreferenced_tokens(conn: sqlite3.Connection, candidates: set[str]) -> set[str]:
    """Check all deleted tokens in one streaming pass over retained evidence."""
    remaining = candidates.copy()
    if remaining:
        for (metadata,) in conn.execute("SELECT metadata_json FROM events"):
            # Preserve SQLite LIKE's ASCII case-insensitive matching.
            remaining.difference_update(LOCAL_REFERENCE_RE.findall(str(metadata or "").lower()))
            if not remaining:
                break
    return remaining


def forget_references(references: set[str] | list[str] | tuple[str, ...]) -> int:
    """Remove selected local-only resolver entries.

    Callers should first ensure the reference is no longer needed by retained
    canonical evidence. This function never touches the canonical event store.
    """
    wanted = {str(item or "").strip() for item in references}
    wanted.discard("")
    if not wanted:
        return 0
    removed = 0
    with _mutation_lock(_FORGET_LOCK_SECONDS):
        data = _read()
        for bucket in ("resources", "files"):
            refs = data.get(bucket)
            if not isinstance(refs, dict):
                continue
            for token in list(wanted):
                if token in refs:
                    refs.pop(token, None)
                    removed += 1
        if removed:
            _write(data)
    return removed

def expand_resource_references(value: Any) -> Any:
    if isinstance(value, list):
        return [expand_resource_references(item) for item in value]
    if not isinstance(value, dict):
        return value
    result = {key: expand_resource_references(child) for key, child in value.items()}
    token = str(result.get("resource_ref") or "")
    if token.startswith("owg:r:") and "resolver_locator" not in result:
        resolved = resolve_resource_reference(token)
        if resolved:
            result["resolver_locator"] = resolved.get("resolver_locator")
            result["resolution"] = "local_full_detail"
    return result


__all__ = [
    "LOCAL_REFERENCE_RE",
    "unreferenced_tokens",
    "remember_resource_reference",
    "remember_file_reference",
    "resolve_resource_reference",
    "find_observed_resource_references",
    "resolve_file_reference",
    "forget_references",
    "expand_resource_references",
]
