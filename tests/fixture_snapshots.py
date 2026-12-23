"""Build each pilot fixture chain once per pytest process, then hand out fresh copies.

The pilot tests share chains of a dozen nested fixtures that write a private evidence
tree under tmp_path. Rebuilding the chain for each of several thousand tests took
hours and exceeded the six-hour CI job limit. Every test still gets its own copy:

* the values are deep-copied for each test, and
* the files are restored from a snapshot, replacing whatever the last test left.

A file tree is restored at the same path because the evidence records absolute paths.
Only plain fixtures that depend on nothing but tmp_path and other snapshotted fixtures
are eligible. Any other fixture (monkeypatch, parameters, teardown) runs as usual and
ends snapshotting for that test, since it may have changed the tree.
"""
from __future__ import annotations

import inspect
import shutil
from copy import deepcopy
from pathlib import Path

import pytest
from _pytest import fixtures as _fixtures

PREFIXES = ("test_task_context_", "test_advisory_", "test_checkpoint_evidence_")
_STORE = "_owg_fixture_snapshots"


class _Store:
    """Snapshots for one pytest process, keyed by the fixtures already set up."""

    def __init__(self, base: Path):
        self.live, self.saved = base / "live", base / "saved"
        self.saved.mkdir(parents=True)
        self.values: dict[tuple, tuple[object, Path]] = {}

    def save(self, key: tuple, value: object) -> None:
        try:
            copy = deepcopy(value)
        except Exception:
            return  # not copyable, so it is rebuilt for every test
        tree = self.saved / str(len(self.values))
        shutil.copytree(self.live, tree, symlinks=True)
        self.values[key] = (copy, tree)

    def restore(self, tree: Path | None) -> None:
        shutil.rmtree(self.live, ignore_errors=True)
        if self.live.exists():
            raise RuntimeError("the previous test's files could not be removed")
        if tree is None:
            self.live.mkdir(mode=0o700)
        else:
            shutil.copytree(tree, self.live, symlinks=True)


class _Test:
    """What has been set up for the running test."""

    def __init__(self):
        self.key: tuple | None = None  # None until tmp_path is set up, and after an ineligible fixture
        self.names: set[str] = set()
        self.pending: Path | None = None  # restored only when something is about to read the files


def _eligible(item) -> bool:
    return item.path.name.startswith(PREFIXES)


def _flush(store: _Store, test: _Test) -> None:
    if test.pending is not None:
        store.restore(test.pending)
        test.pending = None


@pytest.hookimpl(tryfirst=True)
def pytest_fixture_setup(fixturedef, request):
    item = request.node
    if fixturedef.scope != "function" or not isinstance(item, pytest.Function) or not _eligible(item):
        return None
    config = item.config
    store = getattr(config, _STORE, None)
    if store is None:
        store = _Store(config._tmp_path_factory.mktemp("fixture-snapshots"))
        setattr(config, _STORE, store)
    test = item.stash.setdefault(_KEY, _Test())

    def result(value):
        fixturedef.cached_result = (value, fixturedef.cache_key(request), None)
        return value

    if fixturedef.argname == "tmp_path" and fixturedef.func.__module__ == "_pytest.tmpdir":
        store.restore(None)
        test.key = ()
        test.names.add("tmp_path")
        return result(store.live)
    if test.key is None:
        return None
    if (fixturedef.params is not None or inspect.isgeneratorfunction(fixturedef.func)
            or not set(fixturedef.argnames) <= test.names):
        _flush(store, test)
        test.key = None
        return None
    key = (*test.key, fixturedef.func)
    if key in store.values:
        value, test.pending = store.values[key]
        value = result(deepcopy(value))
    else:
        _flush(store, test)
        value = _fixtures.pytest_fixture_setup(fixturedef, request)
        store.save(key, value)
    test.key = key
    test.names.add(fixturedef.argname)
    return value


_KEY = pytest.StashKey[_Test]()


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_call(item):
    test = item.stash.get(_KEY, None)
    if test is not None:
        _flush(getattr(item.config, _STORE), test)
        test.key = None
