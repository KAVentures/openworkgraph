"""Failed batches split deterministically without separating grouped sources; lanes keep one candidate (#1712)."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "ci_iso", Path(__file__).resolve().parents[1] / "scripts" / "ci_batch_isolation.py")
iso = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(iso)


def test_split_halves_units_and_keeps_groups_together():
    result = iso.split([1, 2, 3, 4, 5], [[2, 4]])
    assert result["units"] == [[1], [2, 4], [3], [5]]
    assert result["next_batches"] == [[1, 2, 4], [3, 5]]
    assert iso.split([1, 2, 3, 4, 5], [[2, 4]]) == result


def test_single_unit_is_isolated():
    assert iso.split([7, 8], [[7, 8]])["isolated"] == [7, 8]
    assert iso.split([7])["isolated"] == [7]


def test_bad_inputs_fail():
    with pytest.raises(ValueError):
        iso.split([1, 1])
    with pytest.raises(ValueError):
        iso.split([1, 2], [[1], [1, 2]])
    with pytest.raises(ValueError):
        iso.split([1], [[9]])


def test_lanes_flag_duplicate_candidates(capsys):
    result = iso.lanes([("integration/a-1", "a"), ("integration/a-2", "a"), ("integration/b-1", "b")])
    assert result["lanes_with_more_than_one_candidate"] == {"a": ["integration/a-1", "integration/a-2"]}
    assert not result["ok"]
    assert iso.main(["lanes", "--candidates", "integration/b-1:b"]) == 0
    assert iso.main(["lanes", "--candidates", "x:a", "y:a"]) == 1
