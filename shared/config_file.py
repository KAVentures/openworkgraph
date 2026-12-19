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
"""

import json
import os
import stat
import tempfile
import threading
import time
from contextlib import contextmanager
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


def _replace(source: str, target: Path) -> None:
    # On Windows a reader that has the file open briefly blocks the replace.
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
        _replace(tmp, path)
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
    return result
