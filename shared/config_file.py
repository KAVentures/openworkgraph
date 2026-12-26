from __future__ import annotations

"""Locked read-modify-write of the local ``config.json``.

Several settings (never-record lists, screen capture, AI context, Gateway)
live in the same file. Every writer must go through :func:`update_config`, so
that two saves cannot lose one another's change:

* one process-wide lock serializes writers inside the server;
* an OS advisory lock on ``.<name>.lock`` next to the file serializes writers
  in other local processes (``fcntl`` on macOS/Linux, ``msvcrt`` on Windows);
* the new content is written to a temporary file and atomically replaced.

If the existing file cannot be read as a JSON object, nothing is written and
:class:`ConfigFileUnreadable` is raised. The damaged file is kept as it is, so
a save can never replace the user's other settings with a single section.

Readers of privacy settings use :func:`read_config_fail_closed`. Every
successful read or save keeps a copy of the never-record lists and the AI
context redaction settings in ``config.json.last-good``; while ``config.json``
cannot be read those values come from that copy instead of the defaults, and
with no copy :data:`EXCLUDE_EVERYTHING` tells callers to record nothing that
identifies a window.
"""

import json
import os
import stat
import tempfile
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterator, TypeVar

T = TypeVar("T")

_LOCK = threading.RLock()
_HELD = threading.local()
LOCK_TIMEOUT_SECONDS = 10.0


class ConfigFileUnreadable(RuntimeError):
    """The settings file exists but is not valid JSON; it was left unchanged."""

    def __init__(self, path: Path, reason: str = "") -> None:
        self.path = Path(path)
        self.reason = reason
        super().__init__(
            f"The setting was not saved because the settings file {self.path} is damaged "
            "and cannot be read. The file was left unchanged. Repair or remove it, then try again."
        )


class ConfigFileBusy(RuntimeError):
    """Another local process held the settings file lock for too long."""


def read_config(path: Path) -> dict[str, Any]:
    """Return the settings as a dict: ``{}`` when the file does not exist.

    Raises :class:`ConfigFileUnreadable` when it exists but cannot be read
    or is not a JSON object.
    """
    path = Path(path)
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return {}
    except OSError as exc:
        raise ConfigFileUnreadable(path, type(exc).__name__) from exc
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise ConfigFileUnreadable(path, "invalid JSON") from exc
    if not isinstance(value, dict):
        raise ConfigFileUnreadable(path, "not a JSON object")
    return value


def _lock_path(path: Path) -> Path:
    return path.with_name("." + path.name + ".lock")


@contextmanager
def _file_lock(path: Path, timeout: float) -> Iterator[None]:
    lock_path = _lock_path(path)
    if lock_path.is_symlink():
        raise ConfigFileBusy(f"Unsafe settings lock file {lock_path}")
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(lock_path, flags, 0o600)
    deadline = time.monotonic() + timeout
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ConfigFileBusy(f"Settings lock {lock_path} is not a regular file")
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
                    raise ConfigFileBusy("The settings file is busy; try again.") from exc
                time.sleep(0.02)
        yield
    finally:
        # Closing the descriptor releases the lock on every platform.
        # The lock file itself is never removed while in use.
        os.close(fd)


@contextmanager
def config_lock(path: Path, *, timeout: float = LOCK_TIMEOUT_SECONDS) -> Iterator[None]:
    """Hold the process-wide and cross-process lock for ``path``.

    Re-entrant within one thread: a nested call does not take the file lock
    again (POSIX ``flock`` on a second descriptor would block on itself).
    """
    path = Path(path)
    with _LOCK:
        depth = getattr(_HELD, "depth", 0)
        if depth:
            _HELD.depth = depth + 1
            try:
                yield
            finally:
                _HELD.depth = depth
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        with _file_lock(path, timeout):
            _HELD.depth = 1
            try:
                yield
            finally:
                _HELD.depth = 0


def replace_file(source: str, target: Path) -> None:
    """``os.replace`` that waits up to a second on Windows, where a program that is reading the file blocks it."""
    attempts = 50 if os.name == "nt" else 1
    for attempt in range(attempts):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(0.02)


def write_config(path: Path, value: dict[str, Any]) -> None:
    """Atomically replace ``path``; callers must hold :func:`config_lock`."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".config-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        replace_file(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def update_config(path: Path, mutate: Callable[[dict[str, Any]], T]) -> T:
    """Read ``path``, let ``mutate`` change the dict in place, write it back.

    The whole sequence holds :func:`config_lock`. If ``mutate`` raises, nothing
    is written. Returns whatever ``mutate`` returns.
    """
    path = Path(path)
    with config_lock(path):
        cfg = read_config(path)
        result = mutate(cfg)
        write_config(path, cfg)
        _write_last_good(path, cfg)
    return result


# --- last known good privacy settings --------------------------------------------

# Settings whose loss would record what the user asked never to record, or
# send it to an AI tool unredacted. Only these are kept in the last-good copy.
PRIVACY_KEYS = ("excluded_apps", "excluded_title_patterns", "excluded_browser_host_patterns", "ai_context")
# A title pattern that matches every window, including an untitled one. Used
# while config.json is damaged and no last-good copy exists: every capture
# path already treats a title-pattern match as "never record", so this keeps
# only the structural activity an excluded window keeps.
EXCLUDE_EVERYTHING = "(?s).*"
_LAST_GOOD_FORMAT = 1
_LAST_GOOD_SEEN: dict[str, str] = {}


def last_good_path(path: Path) -> Path:
    path = Path(path)
    return path.with_name(path.name + ".last-good")


def _privacy_subset(cfg: dict[str, Any]) -> dict[str, Any]:
    return {key: cfg[key] for key in PRIVACY_KEYS if key in cfg}


def _encoded(subset: dict[str, Any]) -> str:
    return json.dumps(subset, sort_keys=True, ensure_ascii=False)


def _write_last_good(path: Path, cfg: dict[str, Any]) -> None:
    """Atomically record the privacy settings of ``cfg``; caller holds the lock."""
    subset = _privacy_subset(cfg)
    encoded = _encoded(subset)
    target = last_good_path(path)
    if _LAST_GOOD_SEEN.get(str(target)) == encoded and target.is_file():
        return
    if read_last_good(path) != subset:
        write_config(target, {"format": _LAST_GOOD_FORMAT, "settings": subset})
    _LAST_GOOD_SEEN[str(target)] = encoded


def read_last_good(path: Path) -> dict[str, Any] | None:
    """The privacy settings saved from the last readable config, or None."""
    try:
        value = read_config(last_good_path(path))
    except ConfigFileUnreadable:
        return None
    settings = value.get("settings")
    if value.get("format") != _LAST_GOOD_FORMAT or not isinstance(settings, dict):
        return None
    return _privacy_subset(settings)


def remember_last_good(path: Path, cfg: dict[str, Any]) -> None:
    """Keep the last-good copy current after a successful read of ``path``.

    Cheap when nothing changed. Otherwise the file is read again under the
    settings lock, so a reader holding an older read cannot overwrite the copy
    a concurrent save just wrote. Failure to update the copy is not an error:
    the previous copy stays.
    """
    path = Path(path)
    target = str(last_good_path(path))
    if _LAST_GOOD_SEEN.get(target) == _encoded(_privacy_subset(cfg)) and os.path.isfile(target):
        return
    try:
        with config_lock(path, timeout=1.0):
            if path.exists():
                _write_last_good(path, read_config(path))
    except (ConfigFileUnreadable, ConfigFileBusy, OSError):
        return


@dataclass(frozen=True)
class ConfigRead:
    """What a privacy-relevant reader may rely on.

    ``values`` is the parsed config when it was readable. When it was damaged
    it holds only the privacy settings from the last-good copy (``last_good``
    is True) or, without a copy, :data:`EXCLUDE_EVERYTHING` as the only title
    pattern.
    """

    values: dict[str, Any] = field(default_factory=dict)
    damaged: bool = False
    last_good: bool = False
    reason: str = ""

    def status(self) -> dict[str, Any]:
        """A plain, content-free description for status endpoints."""
        if not self.damaged:
            return {"state": "ok", "damaged": False}
        if self.last_good:
            protection = "last_saved_lists"
            message = ("The settings file config.json is damaged and cannot be read. Until it is repaired "
                       "or removed, the never-record lists from the last time it could be read are used, "
                       "screen capture is off and other settings use their defaults.")
        else:
            protection = "everything_excluded"
            message = ("The settings file config.json is damaged and cannot be read, and no earlier copy "
                       "of the never-record lists exists. Until it is repaired or removed, only active "
                       "time is recorded: no app names, window titles, web addresses, labels or screenshots.")
        return {"state": "damaged", "damaged": True, "reason": self.reason,
                "never_record_lists": protection, "message": message}


def read_config_fail_closed(path: Path) -> ConfigRead:
    """Read ``path`` for privacy decisions without ever widening what is recorded.

    A missing file is a normal fresh install (``{}``, defaults apply). A file
    that exists but cannot be read falls back to the last-good copy, and with
    no copy to :data:`EXCLUDE_EVERYTHING`.
    """
    path = Path(path)
    try:
        cfg = read_config(path)
    except ConfigFileUnreadable as exc:
        good = read_last_good(path)
        if good is not None:
            return ConfigRead(values=good, damaged=True, last_good=True, reason=exc.reason)
        return ConfigRead(values={"excluded_title_patterns": [EXCLUDE_EVERYTHING]},
                          damaged=True, last_good=False, reason=exc.reason)
    if path.exists():
        remember_last_good(path, cfg)
    return ConfigRead(values=cfg)
