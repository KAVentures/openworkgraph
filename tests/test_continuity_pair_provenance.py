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



def test_sweep_matches_exhaustive_pair_oracle():
    import random
    from mcp_server.continuity import _eligible_pairs, _gap_seconds

    rng = random.Random(1663)
    for _ in range(100):
        def observations():
            starts = sorted(rng.randint(0, 100000) for _ in range(rng.randint(0, 40)))
            return [
                {"observed_at": BASE + timedelta(seconds=start),
                 "ended_at": BASE + timedelta(seconds=start + rng.choice([0, 1, 1800, 10000]))}
                for start in starts
            ]
        left, right = observations(), observations()
        expected = {
            (i, j)
            for i, a in enumerate(left)
            for j, b in enumerate(right)
            if _gap_seconds((a["observed_at"], a["ended_at"]),
                            (b["observed_at"], b["ended_at"])) <= 1800
        }
        actual = [(i, j) for i, j, _, _ in _eligible_pairs(left, right)]
        assert len(actual) == len(set(actual))
        assert set(actual) == expected


def test_sweep_preserves_boundary_and_nested_intervals():
    from mcp_server.continuity import _eligible_pairs

    def interval(start, end):
        return {"observed_at": BASE + timedelta(seconds=start),
                "ended_at": BASE + timedelta(seconds=end)}
    left = [interval(0, 10000), interval(1, 2), interval(3, 4)]
    right = [interval(1804, 1804), interval(1805, 1805), interval(11800, 11800), interval(11801, 11801)]
    assert {(i, j) for i, j, _, _ in _eligible_pairs(left, right)} == {
        (0, 0), (0, 1), (0, 2), (2, 0)
    }


def test_equal_witness_tie_retains_original_pair_order():
    edge, = relations(
        row(A, "first-a", 0, "Alpha", "tab"),
        row(A, "second-a", 1, "Alpha", "tab"),
        row(B, "first-b", 0, "Alpha", "tab"),
        row(B, "second-b", 1, "Alpha", "tab"),
    )
    assert set(edge["evidence_event_ids"]) == {"first-a", "first-b"}


def test_graph_coverage_reports_resource_and_candidate_limits():
    rows = [row(f"owg:r:synthetic{i:04d}", f"event-{i}", i, "Alpha", "tab")
            for i in range(30)]
    result = build_continuity_context(rows, max_resources=24)
    coverage = result["coverage"]
    assert len(result["resources"]) == 24
    assert coverage["distinct_stable_resources_in_input"] == 30
    assert coverage["resources_omitted_by_limit"] == 6
    assert len(result["resource_relations"]) == 24
    assert coverage["resource_relations_omitted_by_limit"] == 276 - 24
    assert len(result["candidates"]) == 12
    assert coverage["candidates_omitted_by_limit"] == 276 - 12
    assert coverage["graph_is_complete_history"] is False


def agent(i, start=0, end=0):
    return {"execution_id": f"execution:synthetic{i}",
            "started_at": (BASE + timedelta(seconds=start)).isoformat(),
            "ended_at": (BASE + timedelta(seconds=end)).isoformat()}


def test_agent_relation_cites_exact_supporting_resource_observation():
    result = build_continuity_context([
        row(A, "near-run", 10, "Alpha"),
        row(A, "recent-but-unrelated", 10000, "Beta"),
    ], [agent(1, 0, 20)])
    edge, = result["resource_agent_relations"]
    assert edge["evidence_event_ids"] == ["near-run"]
    assert edge["agent_interval_basis"] == "reported_start_and_end"
    assert edge["gap_seconds"] == 0
    assert edge["proves_same_work"] is False


@pytest.mark.parametrize("end", ["invalid", None, (BASE - timedelta(days=1)).isoformat()])
def test_missing_or_reversed_agent_end_cannot_create_false_interval(end):
    run = agent(1, 7200, 7200)
    run["ended_at"] = end
    result = build_continuity_context([
        row(A, "distant", 0, "Alpha"),
        row(B, "near-start", 7199, "Beta"),
    ], [run])
    edge, = result["resource_agent_relations"]
    assert edge["resource_ref"] == B
    assert edge["agent_interval_basis"] == "start_only"
    assert edge["evidence_event_ids"] == ["near-start"]
    assert result["last_observed"]["observed_at"] == run["started_at"]


def test_agent_and_edge_limits_are_disclosed():
    rows = [row(f"owg:r:synthetic{i:04d}", f"event-{i}", i, "Alpha")
            for i in range(3)]
    result = build_continuity_context(rows, [agent(i) for i in range(15)])
    coverage = result["coverage"]
    assert len(result["agent_runs"]) == 12
    assert coverage["agent_runs_with_valid_ids_in_input"] == 15
    assert coverage["agent_runs_omitted_by_limit"] == 3
    assert len(result["resource_agent_relations"]) == 24
    assert coverage["resource_agent_relations_omitted_by_limit"] == 12


def test_invalid_resource_timestamp_and_agent_start_reported():
    invalid = row(A, "bad-time", 0, "Alpha")
    invalid["observed_at"] = "not-a-time"
    run = agent(1)
    run["started_at"] = "not-a-time"
    result = build_continuity_context([invalid, row(B, "valid", 0, "Beta")], [run])
    assert result["coverage"]["resource_rows_with_invalid_timestamp"] == 1
    assert result["coverage"]["returned_agent_runs_without_valid_start"] == 1
    assert [resource["resource_ref"] for resource in result["resources"]] == [B]
    assert result["resource_agent_relations"] == []


def test_small_graph_reports_zero_omissions():
    result = build_continuity_context([row(A, "a", 0, "Alpha")])
    assert all(value == 0 for key, value in result["coverage"].items() if key.endswith("_omitted_by_limit"))



def test_sweep_selects_same_witness_as_exhaustive_reference():
    from random import Random
    from mcp_server.continuity import _pair_relation, _resource_relations

    rng = Random(1663)

    def observations(side):
        span = rng.choice([0, 1000, 100000])
        starts = sorted(rng.randint(0, span) for _ in range(rng.randrange(40)))
        return [
            {
                "observed_at": BASE + timedelta(seconds=start),
                "ended_at": BASE + timedelta(
                    seconds=start + rng.choice([0, 1, 120, 1800, 10000])
                ),
                "tab_context_id": rng.choice(["x", "y", ""]),
                "tokens": set(rng.sample(["alpha", "beta", "gamma", "delta"], rng.randrange(5))),
                "event_id": f"{side}{index}",
            }
            for index, start in enumerate(starts)
        ]

    for _ in range(1000):
        left, right = observations("L"), observations("R")
        eligible = []
        for li, a in enumerate(left):
            for ri, b in enumerate(right):
                witness = _pair_relation(a, b)
                if witness is not None:
                    eligible.append((
                        (-witness["confidence"], witness["gap_seconds"], li, ri),
                        witness,
                    ))
        expected = []
        if eligible:
            best = min(eligible, key=lambda item: item[0])[1]
            expected.append({
                "left_resource_ref": A,
                "right_resource_ref": B,
                **best,
                "gap_seconds": round(best["gap_seconds"], 1),
            })
        actual = _resource_relations(
            [{"resource_ref": A}, {"resource_ref": B}],
            {A: {"observations": left}, B: {"observations": right}},
        )
        assert actual == expected
