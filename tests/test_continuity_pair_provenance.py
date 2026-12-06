from datetime import datetime, timedelta, timezone

import pytest

from mcp_server.continuity import build_continuity_context


BASE = datetime(2026, 1, 1, tzinfo=timezone.utc)
A, B = "owg:r:aaaaaaaa", "owg:r:bbbbbbbb"


def row(ref, event, seconds, title, tab="", duration=0):
    return {
        "event_id": event,
        "observed_at": (BASE + timedelta(seconds=seconds)).isoformat(),
        "duration_seconds": duration,
        "window_title": title,
        "tab_context_id": tab,
        "app": "Browser",
        "metadata": {"resource_reference": {
            "resource_ref": ref, "provider": "github", "resource_kind": "issue",
        }},
    }


def relations(*rows):
    return build_continuity_context(list(rows))["resource_relations"]


def test_distant_shared_terms_do_not_upgrade_nearby_unrelated_events():
    result = build_continuity_context([
        row(A, "old-a", 0, "Alpha migration"),
        row(B, "old-b", 3600, "Alpha migration"),
        row(A, "new-a", 7200, "Unrelated billing"),
        row(B, "new-b", 7210, "Different shipping"),
    ])
    edge, = result["resource_relations"]
    assert edge["relation"] == "temporal_proximity"
    assert edge["gap_seconds"] == 10
    assert set(edge["evidence_event_ids"]) == {"new-a", "new-b"}
    assert "shared_context_terms" not in edge
    assert all(len(item["resource_refs"]) == 1 for item in result["candidates"])


def test_tab_and_terms_must_belong_to_same_observation_pair():
    edge, = relations(
        row(A, "tab-a", 0, "Alpha", "same-tab"),
        row(B, "tab-b", 20, "Beta", "same-tab"),
        row(A, "term-a", 100, "Gamma", "tab-a"),
        row(B, "term-b", 130, "Gamma", "tab-b"),
    )
    assert edge["relation"] == "shared_context_hint"
    assert edge["gap_seconds"] == 30
    assert edge["shared_context_terms"] == ["gamma"]
    assert set(edge["evidence_event_ids"]) == {"term-a", "term-b"}


def test_strongest_pair_reports_its_own_gap_not_unrelated_nearest_gap():
    result = build_continuity_context([
        row(A, "witness-a", 0, "Acme", "tab"),
        row(B, "witness-b", 1200, "Acme", "tab"),
        row(A, "nearest-a", 7200, "Alpha"),
        row(B, "nearest-b", 7201, "Beta"),
    ])
    edge, = result["resource_relations"]
    assert edge["relation"] == "same_tab_and_shared_context"
    assert edge["gap_seconds"] == 1200
    assert set(edge["evidence_event_ids"]) == {"witness-a", "witness-b"}
    assert not edge["proves_same_work"]
    candidate, = result["candidates"]
    assert candidate["association_evidence"][0]["evidence_event_ids"] == edge["evidence_event_ids"]


@pytest.mark.parametrize("duration", [float("inf"), float("-inf"), float("nan"), 1e100, -500, "invalid"])
def test_malformed_duration_does_not_destroy_context_or_manufacture_overlap(duration):
    result = build_continuity_context([
        row(A, "bad-duration", 0, "Alpha", duration=duration),
        row(B, "later", 7200, "Alpha"),
    ])
    assert len(result["resources"]) == 2
    assert result["resource_relations"] == []


def test_real_interval_overlap_is_preserved():
    edge, = relations(
        row(A, "long", 0, "Alpha", duration=2000),
        row(B, "overlap", 1900, "Beta"),
    )
    assert edge["relation"] == "temporal_proximity"
    assert edge["gap_seconds"] == 0


@pytest.mark.parametrize("seconds,expected", [(900, True), (901, False)])
def test_shared_term_window_boundaries(seconds, expected):
    edges = relations(row(A, "a", 0, "Alpha"), row(B, "b", seconds, "Alpha"))
    assert bool(edges) == expected
    if expected:
        assert edges[0]["gap_seconds"] == seconds


def test_equal_strength_prefers_smallest_supported_gap():
    edge, = relations(
        row(A, "a", 0, "Alpha", "tab"),
        row(B, "b", 50, "Alpha", "tab"),
        row(B, "closer", 10, "Alpha", "tab"),
    )
    assert edge["gap_seconds"] == 10
    assert set(edge["evidence_event_ids"]) == {"a", "closer"}
