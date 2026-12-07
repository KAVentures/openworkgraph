"""Exact and bounded citations in local cross-session resumption."""
from __future__ import annotations

import json
import sqlite3

import pytest

from server import work_resumption as module


REF = "owg:r:" + "a" * 32
POINTER = {"resource_reference": {
    "resource_ref": REF, "provider": "github", "resource_kind": "pull_request",
}}
ALL = {"mode": "all_saved"}


def database(rows):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE events(id INTEGER PRIMARY KEY, event_id TEXT, observed_at TEXT, metadata_json TEXT)")
    conn.executemany("INSERT INTO events(event_id, observed_at, metadata_json) VALUES (?, ?, ?)", [
        (event_id, timestamp, json.dumps(metadata)) for event_id, timestamp, metadata in rows
    ])
    return conn


EARLIER = "2026-10-12T09:00:00Z"
CURRENT = "2026-10-14T10:00:00Z"


@pytest.mark.parametrize("event_id", ["x" * 121, " x", "x ", "x\ny", "x\0y", "x\ty", "x\x7f"])
def test_invalid_event_ids_are_not_manufactured_as_citations(event_id):
    with database([(event_id, EARLIER, POINTER), ("latest", CURRENT, POINTER)]) as conn:
        result = module.resumption_candidates(conn, lease=ALL)
    assert result["candidates"] == []
    assert result["coverage"]["excluded_invalid_event_id_pointer_rows"] == 1
    assert result["coverage"]["scan_truncated"] is True


def test_overlong_label_does_not_collide_with_valid_prefix():
    exact = "e" * 120
    with database([
        (exact, EARLIER, POINTER),
        (exact + "suffix", "2026-10-12T09:01:00Z", POINTER),
        ("latest", CURRENT, POINTER),
    ]) as conn:
        result = module.resumption_candidates(conn, lease=ALL)
    candidate, = result["candidates"]
    assert candidate["pointer_tracks"][0]["earlier"]["evidence_event_ids"] == [exact]
    assert result["coverage"]["excluded_invalid_event_id_pointer_rows"] == 1
    assert result["coverage"].get("ambiguous_event_id_collisions", 0) == 0


def test_duplicate_exact_label_on_nonpointer_still_excludes_citation():
    exact = "e" * 120
    with database([
        (exact, EARLIER, POINTER),
        (exact, "2026-10-12T09:01:00Z", {}),
        ("latest", CURRENT, POINTER),
    ]) as conn:
        result = module.resumption_candidates(conn, lease=ALL)
    assert not result["candidates"]
    assert result["coverage"]["ambiguous_event_id_collisions"] == 1


@pytest.mark.parametrize("count,expected_truncated", [(3, False), (4, True)])
def test_pointer_budget_distinguishes_exact_capacity_from_exhaustion(monkeypatch, count, expected_truncated):
    monkeypatch.setattr(module, "MAX_POINTER_ROWS", 3)
    with database([
        (f"event-{i}", CURRENT, POINTER) for i in range(count)
    ]) as conn:
        result = module.resumption_candidates(conn, lease=ALL)
    assert result["coverage"]["pointer_rows_scanned"] == 3
    assert result["coverage"]["pointer_scan_truncated"] is expected_truncated
    assert result["coverage"]["scan_truncated"] is expected_truncated


def test_equal_timestamp_pointer_selection_uses_stable_row_order(monkeypatch):
    monkeypatch.setattr(module, "MAX_POINTER_ROWS", 2)
    with database([
        ("earliest", EARLIER, POINTER),
        ("first-current", CURRENT, POINTER),
        ("second-current", CURRENT, POINTER),
    ]) as conn:
        result = module.resumption_candidates(conn, lease=ALL)
    assert result["coverage"]["pointer_scan_truncated"] is True
    assert result["candidates"] == []
    evidence = result["observed_case_groups"][0]["evidence_event_ids"]
    assert evidence == ["first-current", "second-current"]
