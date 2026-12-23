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

A fixture named in REPLAYED_PATCHES may also use monkeypatch, but only for setattr with
plain functions. Those are applied again for each test, with their captured data copied.
Do not list a fixture whose patches keep state such as a clock.
"""
from __future__ import annotations

import inspect
import shutil
import types
from copy import deepcopy
from pathlib import Path

import pytest
from _pytest import fixtures as _fixtures

from evals import task_context_pilot_replay as replay

PREFIXES = ("test_task_context_", "test_advisory_", "test_checkpoint_evidence_")
REPLAYED_PATCHES = frozenset({"registered_pair"})
_STORE = "_owg_fixture_snapshots"


def _fresh(function: types.FunctionType) -> types.FunctionType:
    """The same function with its own copy of the data it captured."""
    cells = tuple(types.CellType(deepcopy(cell.cell_contents)) for cell in function.__closure__ or ())
    copy = types.FunctionType(function.__code__, function.__globals__, function.__name__,
                              function.__defaults__, cells or None)
    copy.__kwdefaults__ = function.__kwdefaults__
    return copy


class _Store:
    """Snapshots for one pytest process, keyed by the fixtures already set up."""

    def __init__(self, base: Path):
        self.live, self.saved = base / "live", base / "saved"
        self.saved.mkdir(parents=True)
        self.values: dict[tuple, tuple[object, Path, list]] = {}

    def save(self, key: tuple, value: object, patches: list) -> None:
        try:
            copy = deepcopy(value)
            patches = [(target, name, _fresh(function)) for target, name, function in patches]
        except Exception:
            return  # not copyable, so it is rebuilt for every test
        tree = self.saved / str(len(self.values))
        shutil.copytree(self.live, tree, symlinks=True)
        self.values[key] = (copy, tree, patches)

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
        self.monkeypatch = False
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
        replay.clear()  # a test may patch what an earlier result was computed with
        test.key = ()
        test.names.add("tmp_path")
        return result(store.live)
    if fixturedef.argname == "monkeypatch" and fixturedef.func.__module__ == "_pytest.monkeypatch":
        test.monkeypatch = True
        return None
    if test.key is None:
        return None
    replayed = fixturedef.argname in REPLAYED_PATCHES and test.monkeypatch
    allowed = test.names | {"monkeypatch"} if replayed else test.names
    if (fixturedef.params is not None or inspect.isgeneratorfunction(fixturedef.func)
            or not set(fixturedef.argnames) <= allowed):
        _flush(store, test)
        test.key = None
        return None
    key = (*test.key, fixturedef.func)
    if key in store.values:
        value, test.pending, patches = store.values[key]
        for target, name, function in patches:
            request.getfixturevalue("monkeypatch").setattr(target, name, _fresh(function))
        value = result(deepcopy(value))
    else:
        _flush(store, test)
        patcher = request.getfixturevalue("monkeypatch") if replayed else None
        before = len(patcher._setattr) if replayed else 0
        value = _fixtures.pytest_fixture_setup(fixturedef, request)
        patches = [(target, name, getattr(target, name)) for target, name, _ in
                   (patcher._setattr[before:] if replayed else ())]
        if replayed and (patcher._setitem or patcher._cwd or patcher._savesyspath
                         or not all(isinstance(function, types.FunctionType) for *_, function in patches)):
            raise RuntimeError(f"{fixturedef.argname} changes more than plain functions; "
                               "remove it from REPLAYED_PATCHES")
        store.save(key, value, patches)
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
