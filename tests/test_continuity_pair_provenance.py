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
    assert coverage["distinct_stable_resources_observed"] == 30
    assert coverage["resources_truncated"] is True
    assert coverage["older_resources_omitted"] == 6
    assert result["omitted_resources_guidance"].startswith("6 older observed resource(s)")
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



def test_dense_candidate_graph_covers_all_returned_resources_without_growing_budget():
    rows = [row(f"owg:r:synthetic{i:04d}", f"event-{i}", i, "Alpha", "tab")
            for i in range(30)]
    result = build_continuity_context(rows, max_resources=24)
    assert len(result["candidates"]) == 12
    refs = {ref for candidate in result["candidates"] for ref in candidate["resource_refs"]}
    assert refs == {resource["resource_ref"] for resource in result["resources"]}
    assert result["coverage"]["returned_resources_represented_in_candidates"] == 24
    assert result["coverage"]["returned_resources_without_candidate"] == 0
    assert result["coverage"]["candidates_omitted_by_limit"] == 276 - 12
    assert all(not candidate["proves_same_work"] for candidate in result["candidates"])


def test_candidate_selection_does_not_change_small_graph_order():
    from mcp_server.continuity import _select_candidate_groups

    groups = [([A, B], {"confidence": 0.88}), (["owg:r:c"], None)]
    assert _select_candidate_groups(groups) == groups


def test_candidate_coverage_rebalances_star_and_isolated_resources():
    from mcp_server.continuity import _select_candidate_groups

    leaves = [f"owg:r:leaf{i}" for i in range(17)]
    isolated = [f"owg:r:isolated{i}" for i in range(4)]
    groups = [([A, leaf], {"confidence": 0.88}) for leaf in leaves]
    groups += [([ref], None) for ref in isolated]
    selected = _select_candidate_groups(groups)
    assert len(selected) == 12
    assert selected[0] == groups[0]
    assert len({ref for group, _ in selected for ref in group}) == 13
    assert all(group in groups for group in selected)


def test_candidate_agent_links_always_have_returned_edges():
    rows = [row(f"owg:r:synthetic{i:04d}", f"event-{i}", i, f"Topic{i}")
            for i in range(3)]
    result = build_continuity_context(rows, [agent(i) for i in range(15)])
    edges = {(edge["resource_ref"], edge["execution_id"])
             for edge in result["resource_agent_relations"]}
    assert result["coverage"]["resource_agent_relations_omitted_by_limit"] == 12
    for candidate in result["candidates"]:
        for execution_id in candidate["agent_execution_ids"]:
            assert any((ref, execution_id) in edges for ref in candidate["resource_refs"])
    assert sum(c["agent_execution_ids_omitted_by_relation_limit"] for c in result["candidates"]) == 12


def test_proximity_only_agent_candidate_is_ambiguous():
    result = build_continuity_context([row(A, "observed", 100, "Alpha")], [agent(1)])
    candidate, = result["candidates"]
    assert candidate["association_status"] == "ambiguous"
    assert candidate["agent_execution_ids"] == ["execution:synthetic1"]


def test_resource_summary_reports_citation_and_app_omissions():
    rows = [row(A, f"event-{i}", i, "Alpha") for i in range(20)]
    for i, item in enumerate(rows):
        item["app"] = f"App{i}"
    resource, = build_continuity_context(rows)["resources"]
    assert resource["observation_count"] == 20
    assert resource["evidence_event_ids"] == [f"event-{i}" for i in range(8, 20)]
    assert resource["evidence_event_ids_omitted_by_limit"] == 8
    assert resource["apps"] == [f"App{i}" for i in range(6)]
    assert resource["apps_omitted_by_limit"] == 14


def test_long_tab_ids_cannot_collide_after_display_truncation():
    edge, = relations(row(A, "a", 0, "Alpha", "x" * 180 + "a"),
                      row(B, "b", 20, "Alpha", "x" * 180 + "b"))
    assert edge["relation"] == "shared_context_hint"


def test_explicit_browser_session_conflict_blocks_same_tab_inference():
    a, b = row(A, "a", 0, "Alpha", "tab"), row(B, "b", 20, "Alpha", "tab")
    a["browser_session_id"], b["browser_session_id"] = "browser-one", "browser-two"
    edge, = relations(a, b)
    assert edge["relation"] == "shared_context_hint"
    b["browser_session_id"] = "browser-one"
    edge, = relations(a, b)
    assert edge["relation"] == "same_tab_and_shared_context"


def test_long_context_terms_do_not_generate_unbounded_hints():
    edge, = relations(row(A, "a", 0, "x" * 10000), row(B, "b", 20, "x" * 10000))
    assert edge["relation"] == "temporal_proximity"
    assert "shared_context_terms" not in edge


@pytest.mark.parametrize("event_a,event_b,basis", [
    ("", "b", "missing_event_id"),
    ("a", "", "missing_event_id"),
    ("", "", "missing_event_id"),
    ("same", "same", "same_event_id"),
])
def test_incomplete_or_same_event_witness_cannot_upgrade_pair_candidate(event_a, event_b, basis):
    result = build_continuity_context([
        row(A, event_a, 0, "Alpha", "tab"),
        row(B, event_b, 0 if basis == "same_event_id" else 20, "Alpha", "tab"),
    ])
    edge, = result["resource_relations"]
    assert edge["relation"] == "temporal_proximity"
    assert edge["association_status"] == "ambiguous"
    assert edge["witness_basis"] == basis
    assert all(len(candidate["resource_refs"]) == 1 for candidate in result["candidates"])


def test_citable_witness_outweighs_uncitable_nearer_hint():
    edge, = relations(
        row(A, "", 0, "Alpha", "tab"), row(B, "b", 1, "Alpha", "tab"),
        row(A, "real-a", 600, "Beta"), row(B, "real-b", 700, "Beta"),
    )
    assert edge["relation"] == "shared_context_hint"
    assert set(edge["evidence_event_ids"]) == {"real-a", "real-b"}


def test_exact_replayed_projection_does_not_inflate_occurrences():
    from copy import deepcopy

    original = row(A, "event", 0, "Alpha", "tab")
    other = row(B, "event", 0, "Alpha", "tab")
    different_projection = row(A, "event", 1, "Beta", "tab")
    result = build_continuity_context([original, deepcopy(original), other, different_projection])
    assert result["coverage"]["resource_occurrences"] == 3
    assert result["coverage"]["duplicate_resource_projections_omitted"] == 1
    assert result["coverage"]["repeated_event_ref_distinct_projections"] == 1
    resources = {resource["resource_ref"]: resource for resource in result["resources"]}
    assert resources[A]["observation_count"] == 2
    assert resources[B]["observation_count"] == 1
    assert resources[A]["evidence_event_ids"] == []
    assert resources[B]["evidence_event_ids"] == []
    assert result["coverage"]["conflicting_event_ids"] == 1


def test_missing_event_ids_are_not_assumed_to_be_duplicate_events():
    from copy import deepcopy

    original = row(A, "", 0, "Alpha")
    result = build_continuity_context([original, deepcopy(original)])
    assert result["coverage"]["resource_occurrences"] == 2
    assert result["coverage"]["duplicate_resource_projections_omitted"] == 0


def test_multiple_resource_pointers_on_one_event_are_preserved_not_merged():
    original = row(A, "event", 0, "Alpha", "tab")
    original["metadata"]["file_reference"] = {"file_ref": "owg:f:file"}
    result = build_continuity_context([original])
    assert len(result["resources"]) == 2
    edge, = result["resource_relations"]
    assert edge["witness_basis"] == "same_event_id"
    assert edge["evidence_event_ids"] == ["event"]
    assert all(len(candidate["resource_refs"]) == 1 for candidate in result["candidates"])



def test_candidate_helper_keeps_list_contract_and_nontransitive_groups():
    from mcp_server.continuity import _candidate_sets

    resources = [{"resource_ref": ref} for ref in (A, B, "owg:r:c")]
    relations = [
        {"left_resource_ref": A, "right_resource_ref": B, "confidence": 0.75,
         "association_status": "possible", "_merge_candidate": True},
        {"left_resource_ref": B, "right_resource_ref": "owg:r:c", "confidence": 0.75,
         "association_status": "possible", "_merge_candidate": True},
    ]
    candidates = _candidate_sets(resources, relations, [])
    assert isinstance(candidates, list)
    assert {tuple(candidate["resource_refs"]) for candidate in candidates} == {
        (A, B), (B, "owg:r:c"),
    }


def test_sparse_rich_tail_is_supplemented_with_new_references_only():
    from copy import deepcopy
    from mcp_server.continuity import supplement_reference_tail

    rich = [row(A, "rich", 200, "Confidential rich title", "tab")]
    original = deepcopy(rich)
    repeat = row(A, "repeat", 300, "Repeat")
    second = row(B, "second", 100, "Do not copy this title")
    second["metadata"]["resource_reference"]["resolver_locator"] = "never-copy-locator"
    second["metadata"]["message_body"] = "never-copy-body"
    third = row("owg:r:c", "third", 90, "Third")
    added = supplement_reference_tail(rich, [repeat, third, second], max_resources=2)
    assert rich == original
    assert len(added) == 1
    assert added[0]["event_id"] == "second"
    assert set(added[0]) == {"event_id", "observed_at", "metadata"}
    assert "never-copy" not in str(added)
    assert "Do not copy" not in str(added)
    graph = build_continuity_context(rich + added)
    assert {resource["resource_ref"] for resource in graph["resources"]} == {A, B}
    assert graph["coverage"]["resource_occurrences"] == 2


def test_supplement_preserves_new_pointer_from_event_already_present():
    from mcp_server.continuity import supplement_reference_tail

    original = row(A, "same-event", 100, "Alpha")
    supplemental = row(A, "same-event", 100, "Alpha")
    supplemental["metadata"]["file_reference"] = {"file_ref": "owg:f:file", "path": "/private/file"}
    added = supplement_reference_tail([original], [supplemental], max_resources=2)
    assert added[0]["metadata"] == {"file_reference": {"file_ref": "owg:f:file"}}
    graph = build_continuity_context([original] + added)
    assert len(graph["resources"]) == 2
    assert graph["resource_relations"][0]["witness_basis"] == "same_event_id"


def test_invalid_timestamp_does_not_fill_reference_slots():
    from mcp_server.continuity import observed_resource_refs, supplement_reference_tail

    invalid = row(A, "bad", 200, "Alpha")
    invalid["observed_at"] = "not-a-time"
    assert observed_resource_refs([invalid]) == set()
    assert supplement_reference_tail([], [invalid], max_resources=2) == []
    good = row(A, "good", 100, "Alpha")
    added = supplement_reference_tail([invalid], [good], max_resources=1)
    assert added[0]["event_id"] == "good"


def test_reference_supplement_respects_capacity_and_never_mutates_input():
    from mcp_server.continuity import supplement_reference_tail

    a, b = row(A, "a", 0, "Alpha"), row(B, "b", 20, "Beta")
    assert supplement_reference_tail([a], [b], max_resources=1) == []
    assert supplement_reference_tail([a, b], [], max_resources=24) == []


def test_agent_since_uses_earliest_valid_timestamp_not_first_row():
    from mcp_server.continuity import continuity_agent_since

    invalid = row(A, "invalid", 0, "Alpha")
    invalid["observed_at"] = "not-a-time"
    naive = row(A, "naive", 0, "Alpha")
    naive["observed_at"] = "2026-01-01T00:00:00"
    recent = row(A, "recent", 3600, "Alpha")
    older = row(B, "older", 600, "Beta")
    assert continuity_agent_since([recent, invalid, naive, older]) == BASE.isoformat()
    assert continuity_agent_since([invalid, naive]) is None



def test_conflicting_event_label_cannot_link_resource_to_agent():
    first = row(A, "conflict", 0, "Alpha", "tab")
    second = row(B, "conflict", 20, "Alpha", "tab")
    result = build_continuity_context([first, second], [agent(1, 0, 100)])
    assert result["coverage"]["conflicting_event_ids"] == 1
    edge, = result["resource_relations"]
    assert edge["witness_basis"] == "conflicting_event_id"
    assert edge["evidence_event_ids"] == []
    assert edge["association_status"] == "ambiguous"
    assert result["resource_agent_relations"] == []


@pytest.mark.parametrize("event_id", ["", "with spaces", "x" * 201, 123, ["id"]])
def test_malformed_event_ids_cannot_be_promoted_to_source_citations(event_id):
    result = build_continuity_context([row(A, event_id, 0, "Alpha")], [agent(1)])
    assert result["resources"][0]["evidence_event_ids"] == []
    assert result["coverage"]["resource_rows_without_exact_event_id"] == 1
    assert result["resource_agent_relations"] == []


def test_duplicate_agent_projections_do_not_consume_run_slots():
    from copy import deepcopy

    repeated = agent(1)
    runs = [deepcopy(repeated) for _ in range(20)] + [agent(2)]
    result = build_continuity_context([row(A, "event", 0, "Alpha")], runs)
    assert len(result["agent_runs"]) == 2
    assert len(result["resource_agent_relations"]) == 2
    assert result["coverage"]["duplicate_agent_projections_omitted"] == 19
    assert result["coverage"]["distinct_agent_execution_ids_in_input"] == 2
    assert result["coverage"]["agent_runs_omitted_by_limit"] == 0


def test_conflicting_agent_projection_is_excluded_not_silently_combined():
    result = build_continuity_context(
        [row(A, "event", 0, "Alpha")],
        [agent(1, 0, 60), agent(1, 0, 120), agent(2, 0, 60)],
    )
    assert [run["execution_id"] for run in result["agent_runs"]] == ["execution:synthetic2"]
    assert [edge["execution_id"] for edge in result["resource_agent_relations"]] == ["execution:synthetic2"]
    assert result["coverage"]["conflicting_agent_execution_ids_excluded"] == 1
    assert result["candidates"][0]["agent_execution_ids"] == ["execution:synthetic2"]


def test_unbounded_or_nested_agent_payload_is_not_forwarded():
    run = agent(1)
    run["agent"] = {
        "name": "x" * 20000,
        "framework": "codex",
        "raw_transcript": "unrequested content",
    }
    run["outcome_status"] = {"private": "do not forward"}
    run["workspace_ref"] = "x" * 201
    run["complete_boundary_observed"] = "yes"
    result = build_continuity_context([], [run])
    summary, = result["agent_runs"]
    assert len(summary["agent"]["name"]) == 160
    assert summary["agent"]["framework"] == "codex"
    assert "raw_transcript" not in str(summary)
    assert "outcome_status" not in summary
    assert "workspace_ref" not in summary
    assert "complete_boundary_observed" not in summary


def test_missing_agent_end_is_not_positive_overlap_evidence():
    run = agent(1)
    run.pop("ended_at")
    result = build_continuity_context([row(A, "event", 0, "Alpha")], [run])
    edge, = result["resource_agent_relations"]
    assert edge["agent_interval_basis"] == "start_only"
    assert edge["relation"] == "temporal_proximity"
    assert edge["association_status"] == "ambiguous"
    assert result["candidates"][0]["association_status"] == "ambiguous"


def test_agent_witness_prefers_citable_observation_to_anonymous_nearest_event():
    result = build_continuity_context(
        [row(A, "", 0, "Alpha"), row(A, "citable", 30, "Alpha")], [agent(1)],
    )
    edge, = result["resource_agent_relations"]
    assert edge["evidence_event_ids"] == ["citable"]
    assert edge["gap_seconds"] == 30



def test_nonpointer_row_can_invalidate_conflicting_event_label():
    result = build_continuity_context([
        row(A, "conflict", 0, "Alpha"),
        {"event_id": "conflict", "observed_at": (BASE + timedelta(seconds=1)).isoformat()},
    ], [agent(1)])
    assert result["coverage"]["conflicting_event_ids"] == 1
    assert result["resources"][0]["evidence_event_ids"] == []
    assert result["resource_agent_relations"] == []


def test_resource_summary_attributes_pointer_and_title_to_separate_observations():
    first = row(A, "initial", 0, "Initial label")
    second = row(A, "latest", 60, "Updated label")
    resource, = build_continuity_context([second, first])["resources"]
    assert resource["pointer_evidence_event_id"] == "initial"
    assert resource["pointer_observed_at"] == first["observed_at"]
    assert resource["display_hint_event_id"] == "latest"
    assert resource["display_hint_observed_at"] == second["observed_at"]
    assert resource["display_hint"] == "Updated label"


def test_equivalent_agent_timestamps_do_not_create_identity_conflicts():
    first, second = agent(1), agent(1)
    second["started_at"] = second["ended_at"] = "2026-01-01T01:00:00+01:00"
    result = build_continuity_context([], [first, second])
    assert len(result["agent_runs"]) == 1
    assert result["coverage"]["duplicate_agent_projections_omitted"] == 1
    assert result["coverage"]["conflicting_agent_execution_ids_excluded"] == 0


@pytest.mark.parametrize("execution_id", ["execution:", "execution:with spaces", "execution:" + "x" * 201, 123])
def test_invalid_agent_identity_is_disclosed_without_returning_run(execution_id):
    run = agent(1)
    run["execution_id"] = execution_id
    result = build_continuity_context([], [run])
    assert result["agent_runs"] == []
    assert result["coverage"]["agent_input_rows_without_valid_execution_id"] == 1



def test_selected_pairs_are_present_in_top_level_bounded_graph():
    refs = [f"owg:r:synthetic{i:04d}" for i in range(24)]
    # Eight strongly linked resources alone generate 28 higher-ranked
    # edges. Eight disjoint weaker pairs must still appear in the graph
    # because the candidate coverage selector chooses them.
    result = build_continuity_context([
        row(ref, f"event-{i}", i,
            "Alpha" if i < 8 else f"DistinctPair{(i - 8) // 2}",
            "tab" if i < 8 else "")
        for i, ref in enumerate(refs)
    ], max_resources=24)
    assert len(result["resource_relations"]) == 24
    assert len(result["candidates"]) == 12
    assert sum(candidate["association_confidence"] == 0.75
               for candidate in result["candidates"]) == 8
    visible = {
        (edge["left_resource_ref"], edge["right_resource_ref"]): edge
        for edge in result["resource_relations"]
    }
    for candidate in result["candidates"]:
        pair = tuple(candidate["resource_refs"])
        assert pair in visible
        evidence, = candidate["association_evidence"]
        assert evidence["evidence_event_ids"] == visible[pair]["evidence_event_ids"]
        assert evidence["gap_seconds"] == visible[pair]["gap_seconds"]
    assert result["coverage"]["resource_relations_omitted_by_limit"] == 276 - 24


def test_agent_edge_budget_represents_distinct_resources_and_executions():
    refs = [f"owg:r:synthetic{i:04d}" for i in range(24)]
    result = build_continuity_context([
        row(ref, f"event-{i}", i, "Alpha", "tab")
        for i, ref in enumerate(refs)
    ], [agent(i, 0, 60) for i in range(12)], max_resources=24)
    edges = result["resource_agent_relations"]
    assert len(edges) == 24
    assert {edge["resource_ref"] for edge in edges} == set(refs)
    assert len({edge["execution_id"] for edge in edges}) == 12
    assert result["coverage"]["resources_with_returned_agent_relations"] == 24
    assert result["coverage"]["agent_runs_with_returned_resource_relations"] == 12
    assert result["coverage"]["resource_agent_relations_omitted_by_limit"] == 288 - 24
    visible = {(edge["resource_ref"], edge["execution_id"]) for edge in edges}
    for candidate in result["candidates"]:
        for execution_id in candidate["agent_execution_ids"]:
            assert any((ref, execution_id) in visible for ref in candidate["resource_refs"])


def test_graph_edge_selection_preserves_rank_for_small_graphs():
    from mcp_server.continuity import _visible_agent_relations, _visible_resource_relations

    resource_edges = [
        {"left_resource_ref": A, "right_resource_ref": B},
        {"left_resource_ref": B, "right_resource_ref": "owg:r:c"},
    ]
    assert _visible_resource_relations(resource_edges, [([B, "owg:r:c"], resource_edges[1])]) == resource_edges
    agent_edges = [
        {"resource_ref": A, "execution_id": "execution:1"},
        {"resource_ref": B, "execution_id": "execution:2"},
    ]
    assert _visible_agent_relations(agent_edges) == agent_edges



def test_agent_run_budget_prioritizes_latest_placeable_executions():
    runs = [agent(i, i, i + 1) for i in range(12)]
    invalid = agent(100)
    invalid["started_at"] = "invalid"
    runs.insert(0, invalid)
    latest = agent(101, 1000, 1001)
    runs.append(latest)
    result = build_continuity_context([], runs)
    assert len(result["agent_runs"]) == 12
    assert result["agent_runs"][0]["execution_id"] == latest["execution_id"]
    assert invalid["execution_id"] not in {run["execution_id"] for run in result["agent_runs"]}
    assert result["coverage"]["eligible_agent_runs_without_valid_start"] == 1
    assert result["coverage"]["returned_agent_runs_without_valid_start"] == 0
    assert result["coverage"]["agent_runs_omitted_by_limit"] == 2
    assert result["last_observed"]["execution_id"] == latest["execution_id"]
    assert result["last_observed"]["timestamp_basis"] == "reported_start_and_end"


def test_latest_resource_observation_has_its_own_citation():
    result = build_continuity_context([
        row(A, "old", 0, "Alpha"),
        row(A, "latest", 20, ""),
    ])
    resource, = result["resources"]
    assert resource["display_hint_event_id"] == "old"
    assert resource["last_seen_event_id"] == "latest"
    assert result["last_observed"]["evidence_event_id"] == "latest"
    assert result["last_observed"]["timestamp_basis"] == "latest_resource_observation"
    assert result["coverage"]["last_observed_scope"] == "returned_resource_and_agent_observations_only"


def test_latest_resource_tie_prefers_citable_event_without_borrowing_old_id():
    result = build_continuity_context([
        row(A, "old", 0, "Alpha"),
        row(A, "", 20, "Beta"),
        row(A, "latest", 20, "Gamma"),
    ])
    assert result["last_observed"]["evidence_event_id"] == "latest"
    without_citation = build_continuity_context([row(A, "old", 0, "Alpha"), row(A, "", 20, "Beta")])
    assert without_citation["last_observed"]["evidence_event_id"] is None
