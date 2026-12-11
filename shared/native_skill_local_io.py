"""Bounded local native skill artifact I/O for isolated projects."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import stat
from contextlib import contextmanager
from uuid import uuid4

MAX_FILE = 8 * 1024 * 1024
HEX = re.compile(r"[a-f0-9]{64}\Z")
NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
BINARY = getattr(os, "O_BINARY", 0)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def pin(value, label="retained pin"):
    require(isinstance(value, str) and HEX.fullmatch(value), "Invalid " + label)
    return value


def exact(value, fields, label):
    require(isinstance(value, dict) and set(value) == set(fields),
            "Invalid " + label + " fields")


def decode_json(raw, max_bytes=MAX_FILE):
    require(isinstance(raw, bytes) and 0 < len(raw) <= max_bytes,
            "Invalid local JSON byte size")

    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, "Duplicate JSON key")
            result[key] = value
        return result

    def invalid_constant(_):
        raise ValueError("Nonfinite JSON number")

    value = json.loads(raw.decode("utf-8", errors="strict"),
                       object_pairs_hook=pairs, parse_constant=invalid_constant)
    canonical(value)
    return value


def seal(fmt, body, field):
    value = {"format": fmt, **body}
    return {**value, field: sha(canonical(value))}


def verify(doc, expected, fmt, field):
    pin(expected)
    require(isinstance(doc, dict) and doc.get("format") == fmt
            and doc.get(field) == expected
            and sha(canonical({k: v for k, v in doc.items() if k != field})) == expected,
            "Exact retained document pin differs")
    return doc


def path_value(value):
    raw = os.fspath(value)
    require(isinstance(raw, str) and 0 < len(raw) <= 4096
            and not any(ord(c) < 32 or ord(c) == 127 for c in raw),
            "Invalid explicitly selected local path")
    return Path(os.path.abspath(raw))


def real_directory(value):
    path = path_value(value)
    st = path.lstat()
    require(stat.S_ISDIR(st.st_mode) and not path.is_symlink(),
            "Choose a real local directory")
    require(path.resolve(strict=True) == path,
            "Directory path has symlink ancestors")
    return path


def same_identity(a, b):
    return (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino)


def same_snapshot(a, b):
    return same_identity(a, b) and (a.st_size, a.st_mtime_ns, a.st_ctime_ns) == (
        b.st_size, b.st_mtime_ns, b.st_ctime_ns)


def read_file(value, limit=MAX_FILE):
    require(type(limit) is int and 0 < limit <= MAX_FILE, "Invalid local read budget")
    path = path_value(value)
    real_directory(path.parent)
    initial = path.lstat()
    require(stat.S_ISREG(initial.st_mode) and not path.is_symlink()
            and 0 < initial.st_size <= limit, "Choose a bounded regular local file")
    fd = os.open(path, os.O_RDONLY | NOFOLLOW | BINARY)
    try:
        before = os.fstat(fd)
        require(stat.S_ISREG(before.st_mode) and same_snapshot(before, initial),
                "Local file changed before opening")
        chunks = []
        remaining = before.st_size + 1
        while remaining:
            chunk = os.read(fd, min(remaining, 64 * 1024))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        raw = b"".join(chunks)
        after = os.fstat(fd)
        require(len(raw) == before.st_size and same_snapshot(before, after)
                and same_snapshot(after, path.lstat()),
                "Local file changed while reading")
        return raw
    finally:
        os.close(fd)


def read_json(value, limit=MAX_FILE):
    return decode_json(read_file(value, limit), limit)


def present(path):
    try:
        path.lstat()
        return True
    except FileNotFoundError:
        return False


def disjoint(*paths):
    resolved = [path_value(p) for p in paths]
    for i, a in enumerate(resolved):
        for b in resolved[i + 1:]:
            require(not a.is_relative_to(b) and not b.is_relative_to(a),
                    "Keep project, package and private transaction directories separate")


def new_directory(value):
    path = path_value(value)
    real_directory(path.parent)
    require(not present(path), "Destination already exists")
    path.mkdir(mode=0o700, exist_ok=False)
    require(real_directory(path) == path, "New directory identity changed")
    return path


def write_new(value, raw):
    require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_FILE,
            "Invalid local output bytes")
    path = path_value(value)
    real_directory(path.parent)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | NOFOLLOW | BINARY, 0o600)
    try:
        view = memoryview(raw)
        while view:
            written = os.write(fd, view)
            require(written > 0, "Local write did not progress")
            view = view[written:]
        os.fsync(fd)
    finally:
        os.close(fd)
    return path


def sync_directory(path):
    # Directory fsync is unavailable on some filesystems/Windows.
    fd = None
    try:
        fd = os.open(path, os.O_RDONLY)
        os.fsync(fd)
    except OSError:
        pass
    finally:
        if fd is not None:
            os.close(fd)


def write_json(value, document):
    return write_new(value, canonical(document) + b"\n")


def project_target(project, skill_name):
    require(isinstance(skill_name, str)
            and re.fullmatch(r"[a-z](?:[a-z0-9-]{0,62}[a-z0-9])?", skill_name)
            and "--" not in skill_name, "Invalid native skill name")
    root = real_directory(project)
    parent = real_directory(root / ".claude")
    skills = real_directory(parent / "skills")
    target = real_directory(skills / skill_name)
    return root, skills, target


def check_target(target, raw, extra=()):
    target = real_directory(target)
    require({p.name for p in target.iterdir()} == {"SKILL.md", *extra},
            "Unexpected installed skill contents; review manually")
    file = target / "SKILL.md"
    require(read_file(file) == raw, "Installed skill bytes changed; review manually")
    return file


@contextmanager
def project_lock(skills):
    skills = real_directory(skills)
    lock = skills / ".owg-native-version-lock"
    try:
        lock.mkdir(mode=0o700, exist_ok=False)
    except FileExistsError as exc:
        raise ValueError("Native version lock exists; inspect stopped project manually") from exc
    identity = lock.lstat()
    try:
        yield
    finally:
        if present(lock) and same_identity(identity, lock.lstat()):
            lock.rmdir()


def replace_exact_skill(target, previous, following):
    """Replace only the selected SKILL.md, with pre/post byte checks.

    Cooperative lock and stopped-client confirmation are required.
    Non-cooperating concurrent writers are outside scope.
    """
    target = real_directory(target)
    original_identity = target.lstat()
    file = check_target(target, previous)
    original_stat = file.lstat()
    temp = target / (".owg-version-" + uuid4().hex + ".tmp")
    created = False
    try:
        write_new(temp, following)
        created = True
        require(same_identity(original_identity, target.lstat()),
                "Installed skill directory identity changed")
        check_target(target, previous, (temp.name,))
        require(same_snapshot(original_stat, file.lstat()),
                "Installed skill changed during transition")
        os.replace(temp, file)
        created = False
        sync_directory(target)
        require(same_identity(original_identity, target.lstat()),
                "Installed skill directory changed after transition")
        check_target(target, following)
    finally:
        if created and present(temp):
            require(not temp.is_symlink() and temp.is_file(), "Unexpected transition temporary file")
            temp.unlink()
