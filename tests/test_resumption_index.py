"""Sparse resumption index invariants and exhaustive equivalence."""
from __future__ import annotations

import random

from server.resumption_index import (
    CandidateRank, index_pair_history, project_group_evidence, select_candidate_ranks, select_pointer_evidence,
)


def _identity(i):
    return ("provider", "record", f"ref-{i:04d}")


def test_sparse_index_matches_exhaustive_reference_across_random_histories():
    rng = random.Random(1663)
    nodes = [_identity(i) for i in range(20)]
    possible = [(left, right) for i, left in enumerate(nodes) for right in nodes[i + 1:]]
    for _ in range(500):
        current = set(rng.sample(possible, rng.randrange(len(possible) + 1)))
        history = [set(rng.sample(possible, rng.randrange(20))) for _ in range(rng.randrange(30))]
        visible = {node: f"group-{i // 5}" for i, node in enumerate(nodes[:15])}
        expected_pairs = {}
        expected_groups = {}
        for pair in sorted(current):
            matches = [i for i in range(len(history) - 1, -1, -1) if pair in history[i]]
            if matches:
                expected_pairs[pair] = matches
        for group in sorted(set(visible.values())):
            members = {node for node, name in visible.items() if name == group}
            for i in range(len(history) - 1, -1, -1):
                matches = sorted(pair for pair in current & history[i] if set(pair) <= members)
                if matches:
                    expected_groups.setdefault(group, {})[i] = matches
        actual_pairs, actual_groups = index_pair_history(current, history, visible)
        assert actual_pairs == expected_pairs
        assert actual_groups == expected_groups
        assert all(list(matches) == sorted(matches, reverse=True) for matches in actual_groups.values())


def test_index_preserves_exact_pairs_and_never_uses_hidden_groups():
    a, b, c, d = map(_identity, range(4))
    ab, bc, ac, cd = (a, b), (b, c), (a, c), (c, d)
    pairs, groups = index_pair_history({ab, bc, cd}, [{ac, cd}, {ab, bc}], {a: "g", b: "g"})
    assert pairs == {ab: [1], bc: [1], cd: [0]}
    assert groups == {"g": {1: [ab]}}


def test_empty_and_sparse_history():
    pair = (_identity(0), _identity(1))
    assert index_pair_history({pair}, [], {}) == ({}, {})
    assert index_pair_history(set(), [{pair}], {}) == ({}, {})
    history = [set() for _ in range(20_000)]
    history[100] = {pair}
    history[-1] = {pair}
    assert index_pair_history({pair}, history, {}) == ({pair: [19_999, 100]}, {})


def test_rank_selection_matches_stable_full_sort():
    rng = random.Random(1794)
    for _ in range(500):
        ranks = [CandidateRank(i, rng.choice([.3, .5, .55, .65, .8]), rng.randrange(1, 25),
                               rng.randrange(10), "possible", "test", rng.randrange(3))
                 for i in reversed(range(rng.randrange(200)))]
        limit = rng.randrange(1, 21)
        expected = sorted(ranks, key=lambda x: (-x.confidence, -x.shared_count, x.gap_seconds))[:limit]
        selected, total = select_candidate_ranks(iter(ranks), limit)
        assert selected == expected
        assert total == len(ranks)


def test_rank_selection_counts_all_but_returns_only_limit():
    ranks = (CandidateRank(i, .5, 1, 0, "possible", "test", 0) for i in reversed(range(50_000)))
    selected, total = select_candidate_ranks(ranks, 6)
    assert total == 50_000
    assert [rank.session_index for rank in selected] == list(reversed(range(49_994, 50_000)))


def test_evidence_keeps_specific_pair_when_routine_prefix_would_hide_it():
    nodes = [_identity(i) for i in range(30)]
    shared = set(nodes)
    pair = (nodes[-2], nodes[-1])
    selected, visible = select_pointer_evidence(shared, set(pair), {pair}, 12)
    assert selected[:2] == list(pair)
    assert visible == [pair]
    assert len(selected) == 12
    assert len(set(selected)) == len(selected)


def test_evidence_prioritizes_complete_pairs_before_unpaired_specific_identities():
    nodes = [_identity(i) for i in range(12)]
    pairs = {(nodes[8], nodes[9]), (nodes[10], nodes[11])}
    selected, visible = select_pointer_evidence(set(nodes), set(nodes), pairs, 5)
    assert selected == nodes[8:12] + nodes[:1]
    assert visible == sorted(pairs)


def test_evidence_does_not_promote_routine_or_nonshared_pair():
    a, b, c, d = map(_identity, range(4))
    selected, visible = select_pointer_evidence({a, b, c}, {b, c, d},
                                                {(a, b), (b, d), (c, c)}, 2)
    assert selected == [b, c]
    assert visible == []


def test_evidence_selection_invariants_over_randomized_budgets():
    rng = random.Random(1794)
    nodes = [_identity(i) for i in range(30)]
    possible = [(a, b) for i, a in enumerate(nodes) for b in nodes[i + 1:]]
    for _ in range(1000):
        shared = set(rng.sample(nodes, rng.randrange(31)))
        specific = set(rng.sample(nodes, rng.randrange(31)))
        pairs = set(rng.sample(possible, rng.randrange(100)))
        limit = rng.randrange(0, 15)
        selected, visible = select_pointer_evidence(shared, specific, pairs, limit)
        selected_set = set(selected)
        assert len(selected) == len(selected_set) == min(limit, len(shared))
        assert selected_set <= shared
        eligible = {pair for pair in pairs if set(pair) <= (shared & specific)}
        assert visible == sorted(pair for pair in eligible if set(pair) <= selected_set)
        if limit >= 2 and eligible:
            assert visible
        if selected_set - specific:
            assert shared & specific <= selected_set
        assert (selected, visible) == select_pointer_evidence(
            set(reversed(sorted(shared))), set(reversed(sorted(specific))),
            set(reversed(sorted(pairs))), limit,
        )


def test_group_projection_prioritizes_historical_witness_outside_lexical_prefix():
    members = [_identity(i) for i in range(30)]
    chain = list(zip(members, members[1:]))
    events = {pair: {f"event-{i:02d}"} for i, pair in enumerate(chain)}
    historical = {chain[-1]}
    projected = project_group_evidence(set(members), events, historical, 24, 50)
    assert projected.members[:2] == members[-2:]
    assert chain[-1] in projected.visible_pairs
    assert "event-28" in projected.event_ids
    assert len(projected.members) == 24
    assert projected.observed_pair_count == 29
    assert projected.evidence_truncated is True
    assert set(projected.event_ids) == {event for pair in projected.visible_pairs for event in events[pair]}


def test_group_projection_keeps_full_small_component_and_only_exact_events():
    a, b, c, d = map(_identity, range(4))
    events = {(a, b): {"ab"}, (b, c): {"bc"}, (c, d): {"outside"}, (a, a): {"self"}}
    projected = project_group_evidence({a, b, c}, events, {(c, d)}, 24, 12)
    assert projected.members == [a, b, c]
    assert projected.visible_pairs == [(a, b), (b, c)]
    assert projected.observed_pair_count == 2
    assert projected.event_ids == ["ab", "bc"]
    assert projected.evidence_truncated is False


def test_group_projection_rejects_empty_edges_and_discloses_event_cap():
    a, b, c = map(_identity, range(3))
    projected = project_group_evidence({a, b, c},
                                       {(a, b): {"a", "b", "c"}, (b, c): set()},
                                       {(b, c)}, 24, 2)
    assert projected.visible_pairs == [(a, b)]
    assert projected.observed_pair_count == 1
    assert projected.event_ids == ["a", "b"]
    assert projected.evidence_truncated is True
