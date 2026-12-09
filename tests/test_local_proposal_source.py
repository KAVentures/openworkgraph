"""Proposal-only source guard using the real local range-deletion registry."""
import pytest

from shared import evidence_deletion
from shared.local_proposal_source import require_clean_proposal_source


@pytest.fixture
def deleted_range(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    evidence_deletion.add_tombstone("2026-01-01T10:00:00Z", "2026-01-01T11:00:00Z")
    return tmp_path


@pytest.mark.parametrize("observed,duration", [
    ("2026-01-01T09:59:50Z", 20),
    ("2026-01-01T10:00:00Z", 0),
    ("2026-01-01T10:59:59Z", 10),
    ("2026-01-01T09:00:00Z", 7200),
    ("2026-01-01T10:30:00+00:00", 0),
])
def test_overlap_refuses_entire_source(deleted_range, observed, duration):
    rows = [{"observed_at": observed, "duration_seconds": duration, "window_title": "private fixture"}]
    original = [dict(row) for row in rows]
    with pytest.raises(ValueError, match="outside deleted ranges") as error:
        require_clean_proposal_source(rows)
    assert rows == original
    assert "private fixture" not in str(error.value)


@pytest.mark.parametrize("observed,duration", [
    ("2026-01-01T09:59:50Z", 10),
    ("2026-01-01T11:00:00Z", 0),
    ("2026-01-01T12:00:00Z", 60),
    ("2026-01-01T09:00:00Z", 0),
])
def test_adjacent_or_disjoint_rows_are_allowed(deleted_range, observed, duration):
    require_clean_proposal_source([{"observed_at": observed, "duration_seconds": duration}])


@pytest.mark.parametrize("row", [
    {"observed_at": "bad", "duration_seconds": 1},
    {"observed_at": "2026-01-01T12:00:00Z", "duration_seconds": -1},
    {"observed_at": "2026-01-01T12:00:00Z", "duration_seconds": float("nan")},
])
def test_unclassifiable_rows_are_not_released(deleted_range, row):
    with pytest.raises(ValueError, match="outside deleted ranges"):
        require_clean_proposal_source([row])


def test_registry_failure_refuses_before_reading_rows(deleted_range):
    evidence_deletion.state_path().write_text("invalid", encoding="utf-8")

    def unexpected_rows():
        pytest.fail("unavailable registry reached source iteration")
        yield {}

    with pytest.raises(ValueError, match="outside deleted ranges"):
        require_clean_proposal_source(unexpected_rows())


def test_no_tombstones_preserves_ordinary_source(monkeypatch, tmp_path):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    require_clean_proposal_source([{"observed_at": "2026-01-01T10:00:00Z"}])
