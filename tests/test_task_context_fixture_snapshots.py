"""Snapshotted fixtures: built once per process, yet every test gets its own untouched copy."""
from types import SimpleNamespace

import pytest

import fixture_snapshots

BUILDS = []
TARGET = SimpleNamespace(probe=None)


@pytest.fixture
def tree(tmp_path):
    BUILDS.append("tree")
    path = tmp_path / "evidence" / "a.txt"
    path.parent.mkdir()
    path.write_text("original")
    return {"path": path, "rows": [1]}


@pytest.fixture
def derived(tree):
    BUILDS.append("derived")
    (tree["path"].parent / "b.txt").write_text("derived")
    return [tree["path"], "derived"]


@pytest.fixture
def patched(tree, monkeypatch):
    BUILDS.append("patched")
    monkeypatch.setenv("OWG_SNAPSHOT_PROBE", "1")
    return tree["path"].read_text()


@pytest.mark.parametrize("run", range(3))
def test_changes_never_reach_the_next_test(tree, derived, run):
    folder = tree["path"].parent
    assert sorted(p.name for p in folder.iterdir()) == ["a.txt", "b.txt"]
    assert tree["path"].read_text() == "original" and tree["rows"] == [1] and derived[1] == "derived"
    tree["path"].write_text("changed")
    tree["rows"].append(2)
    (folder / "b.txt").unlink()
    (folder / "left-behind.txt").write_text("x")
    assert BUILDS.count("tree") == BUILDS.count("derived") == 1


def test_a_shorter_chain_does_not_see_later_files(tree):
    assert [p.name for p in tree["path"].parent.iterdir()] == ["a.txt"]


@pytest.mark.parametrize("run", range(2))
def test_fixtures_with_other_dependencies_are_rebuilt_and_see_restored_files(patched, run):
    assert patched == "original" and BUILDS.count("patched") == run + 1


def test_a_plain_temporary_folder_starts_empty(tmp_path):
    assert list(tmp_path.iterdir()) == []


@pytest.fixture
def replayed(tmp_path, monkeypatch):
    BUILDS.append("replayed")
    seen = []

    def patched_answer():
        seen.append(1)
        return seen
    monkeypatch.setattr(TARGET, "probe", patched_answer)
    return tmp_path


@pytest.fixture(scope="module", autouse=True)
def listed():
    original = fixture_snapshots.REPLAYED_PATCHES
    fixture_snapshots.REPLAYED_PATCHES = original | {"replayed"}
    yield
    fixture_snapshots.REPLAYED_PATCHES = original


@pytest.mark.parametrize("run", range(3))
def test_replayed_patches_start_with_their_original_data(replayed, run):
    assert TARGET.probe() == [1]
    assert BUILDS.count("replayed") == 1


def test_replayed_patches_end_with_the_test():
    assert TARGET.probe is None
