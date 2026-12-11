"""Consolidation preservation: each source's tests are mapped to the candidate tree (#1638)."""
from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location(
    "pres", Path(__file__).resolve().parents[1] / "scripts" / "preservation_test_inventory.py")
pres = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(pres)


def _git(repo, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=repo,
                          check=True, capture_output=True, text=True).stdout.strip()


def _commit(repo, files, message):
    for path, text in files.items():
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if text is None:
            target.unlink()
        else:
            target.write_text(text)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", message)
    return _git(repo, "rev-parse", "HEAD")


def test_tests_are_found_moved_missing_or_removed(tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _commit(repo, {"tests/test_old.py": "def test_kept():\n    pass\n\ndef test_dropped():\n    pass\n"}, "base")
    _git(repo, "checkout", "-q", "-b", "source")
    source = _commit(repo, {"tests/test_a.py": "def test_one():\n    pass\n\nasync def test_two():\n    pass\n",
                            "tests/test_old.py": "def test_kept():\n    assert 1\n"}, "source")
    _git(repo, "checkout", "-q", "main")
    _git(repo, "checkout", "-q", "-b", "candidate")
    _commit(repo, {"tests/test_a.py": "def test_one():\n    pass\n", "tests/test_b.py": "def test_two():\n    pass\n",
                   "tests/test_old.py": "def test_kept():\n    pass\n"}, "candidate")
    result = pres.inventory("candidate", "main", {"S": source}, cwd=str(repo))
    item = result["sources"]["S"]
    assert item["counts"] == {"same_file": 2, "moved": 1, "missing": 0}
    assert item["moved"][0]["test"] == "test_two" and item["moved"][0]["candidate_files"] == ["tests/test_b.py"]
    assert item["removed_by_source"] == [{"file": "tests/test_old.py", "test": "test_dropped"}]
    assert result["sources_with_missing_tests"] == [] and result["present_name_is_not_functional_equivalence"]

    _git(repo, "checkout", "-q", "candidate")
    _commit(repo, {"tests/test_b.py": None}, "lose a test")
    lost = pres.inventory("candidate", "main", {"S": source}, cwd=str(repo))
    assert [t["test"] for t in lost["sources"]["S"]["missing"]] == ["test_two"]
    assert lost["sources_with_missing_tests"] == ["S"]


def test_source_already_in_base_is_reported_not_counted_as_zero(tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    sha = _commit(repo, {"tests/test_a.py": "def test_one():\n    pass\n"}, "base")
    item = pres.inventory("main", "main", {"S": sha}, cwd=str(repo))["sources"]["S"]
    assert item["source_already_in_base"] is True and item["counts"] is None
