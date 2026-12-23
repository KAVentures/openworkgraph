"""Reuse a read-only recomputation while every byte it read is still identical.

Pilot operators check their sources twice, and each operator calls the ones below it, so
the lowest checks ran thousands of times over unchanged files. This keeps the checking and
drops the repeated arithmetic. Before a result is reused, every file the first computation
opened is read again and compared by content, identity and permissions, every directory it
listed is listed again, and every path it was given must still resolve through the same
directories. Any difference, or anything that cannot be tracked, means a full recomputation.

To be kept, a result must come from sources that did not change while it was computed.
POSIX change times show that. Elsewhere the sources are compared before and after the
second full computation, so reuse starts with the third.

Refusals are never kept. Nothing is written to disk or shared between processes.
"""
from __future__ import annotations

import functools
import hashlib
import os
import pickle
import stat
import sys
import threading
import time
from collections import OrderedDict
from pathlib import Path

MAX_RESULTS = 256
MAX_BYTES = 256 * 1024 * 1024
# A file changed this close to the start may have changed after it was read.
SETTLE_NS = 50_000_000
CHANGE_TIMES = os.name == 'posix'
_WRITES = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
_UNTRACKED = ('os.', 'shutil.', 'subprocess.', 'socket.', 'sqlite3.', 'tempfile.')
_READ_ONLY = {'os.listdir', 'os.scandir', 'os.fspath'}

_local = threading.local()
_lock = threading.Lock()
_results: OrderedDict = OrderedDict()
_seen: OrderedDict = OrderedDict()
_installed = False


class _Record:
    __slots__ = ('files', 'folders', 'noted', 'valid')

    def __init__(self):
        self.files, self.folders, self.noted, self.valid = set(), set(), set(), True

    def include(self, files, folders, noted):
        self.files.update(files)
        self.folders.update(folders)
        self.noted.update(noted)


def _records():
    return getattr(_local, 'records', None) or ()


def _audit(event, args):
    records = _records()
    if not records or getattr(_local, 'checking', False):
        return
    if event == 'open':
        path, _, flags = args
        if isinstance(path, int):
            return  # a descriptor whose own opening was already recorded
        kind = 'files'
        valid = isinstance(flags, int) and not flags & _WRITES
    elif event in ('os.listdir', 'os.scandir'):
        path, kind, valid = args[0], 'folders', True
    elif event.startswith(_UNTRACKED) and event not in _READ_ONLY:
        for record in records:
            record.valid = False
        return
    else:
        return
    try:
        path = os.fsdecode(path)
        valid = valid and os.path.isabs(path)
    except TypeError:
        valid = False
    for record in records:
        if valid:
            getattr(record, kind).add(path)
        else:
            record.valid = False


def note(path):
    """Record a path whose existence, not content, decided a result."""
    for record in _records():
        record.noted.add(os.path.abspath(path))


def _identity(path):
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return None
    link = os.readlink(path) if stat.S_ISLNK(info.st_mode) else None
    return info.st_dev, info.st_ino, info.st_mode, info.st_uid, link


def _destination(path):
    return _identity(path), os.path.realpath(path)


def _file(path):
    info = os.lstat(path)
    with open(path, 'rb') as handle:
        raw = handle.read()
    return ((info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_nlink, info.st_size,
             info.st_mtime_ns, info.st_ctime_ns), hashlib.sha256(raw).digest())


def _state(files, folders, noted):
    """The present state of everything a computation depended on."""
    parents = set()
    for path in (*files, *folders, *noted):
        parent = os.path.dirname(path)
        while parent not in parents:
            parents.add(parent)
            parent = os.path.dirname(parent)
    return ({path: _file(path) for path in files},
            {path: (_identity(path), sorted(os.listdir(path))) for path in folders},
            {path: _destination(path) for path in noted},
            {path: _identity(path) for path in parents})


def _settled(state, started):
    newest = max((row[0][7] for row in state[0].values()), default=0)
    for path in state[1]:
        newest = max(newest, os.lstat(path).st_ctime_ns)
    return newest < started - SETTLE_NS


def _paths(value):
    if isinstance(value, Path):
        yield os.path.abspath(value)
    elif isinstance(value, (tuple, list, set, frozenset)):
        for item in value:
            yield from _paths(item)
    elif isinstance(value, dict):
        yield from _paths(tuple(value.values()))
    elif hasattr(value, 'paths'):  # an explicit batch of output candidates
        yield from _paths(value.paths)


def _install():
    global _installed
    with _lock:
        if not _installed:
            sys.addaudithook(_audit)
            _installed = True


def clear():
    with _lock:
        _results.clear()
        _seen.clear()


def _lookup(key):
    with _lock:
        saved = _results.get(key)
        if saved is not None:
            _results.move_to_end(key)
    if saved is None:
        return None
    names, state, raw = saved
    _local.checking = True
    try:
        same = _state(*names) == state
    except OSError:
        same = False
    finally:
        _local.checking = False
    if same:
        for record in _records():
            record.include(*names)
        return saved
    with _lock:
        if _results.get(key) is saved:
            del _results[key]
    return None


def _before(key):
    """The sources a repeated computation is about to read, where change times cannot be used."""
    names = None if CHANGE_TIMES else _seen.get(key)
    if names is None:
        return None
    _local.checking = True
    try:
        return names, _state(*names)
    except OSError:
        return None
    finally:
        _local.checking = False


def _save(key, record, result, started, before):
    if not record.valid:
        return
    names = tuple(frozenset(value) for value in (record.files, record.folders, record.noted))
    _local.checking = True
    try:
        state = _state(*names)
        if CHANGE_TIMES:
            if not _settled(state, started):
                return
        elif before != (names, state):
            with _lock:
                _seen[key] = names
                while len(_seen) > MAX_RESULTS:
                    _seen.popitem(last=False)
            return
        raw = pickle.dumps(result, protocol=pickle.HIGHEST_PROTOCOL)
    except Exception:
        return  # not trackable or not copyable, so it is computed every time
    finally:
        _local.checking = False
    with _lock:
        _results[key] = (names, state, raw)
        while len(_results) > MAX_RESULTS or (
                len(_results) > 1 and sum(len(row[2]) for row in _results.values()) > MAX_BYTES):
            _results.popitem(last=False)


def unchanged_sources(function):
    """Reuse the result of a pure, read-only function of its arguments and local files."""
    @functools.wraps(function)
    def wrapper(*args, **kwargs):
        try:
            key = (function.__module__, function.__qualname__, os.getcwd(),
                   pickle.dumps((args, sorted(kwargs.items())), protocol=pickle.HIGHEST_PROTOCOL))
        except Exception:
            return function(*args, **kwargs)
        _install()
        saved = _lookup(key)
        if saved is not None:
            return pickle.loads(saved[2])
        before = _before(key)
        record = _Record()
        record.noted.update(_paths((args, kwargs)))
        outer = _records()
        _local.records = (*outer, record)
        started = time.time_ns()
        try:
            result = function(*args, **kwargs)
        finally:
            _local.records = outer
        for parent in outer:
            parent.noted.update(record.noted)
        _save(key, record, result, started, before)
        return result

    return wrapper
