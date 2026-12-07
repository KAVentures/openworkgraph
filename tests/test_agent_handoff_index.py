"""Exact handoff linkage, ambiguity, and bounded indexing regressions."""
from __future__ import annotations

from random import Random

from server.agent_handoff_index import HandoffEvidence, handoff_evidence, resolve_handoff_parents


def witness(i):
    return "org", "trace", f"span-{i}"


def evidence(handoffs=(), starts=()):
    return HandoffEvidence({witness(i) for i in handoffs}, {witness(i) for i in starts})


def event(operation, *, trace="trace", span="span", org="org", actor="actor"):
    return {"actor_id": actor, "organization_id": org, "session_id": "fallback", "metadata": {
        "operation": operation, "trace": {"trace_id": trace, "run_id": "fallback", "span_id": span},
    }}


def test_exact_trace_span_links_across_actors_but_not_organizations():
    rows = [
        [event("handoff", actor="parent")],
        [event("run_started", actor="child")],
        [event("run_started", org="other")],
        [event("run_started", trace="other")],
    ]
    assert resolve_handoff_parents([handoff_evidence(group) for group in rows]) == (
        {1: 0}, {1: "unique_observed_handoff"},
    )


def test_missing_or_malformed_explicit_trace_cannot_use_run_or_session_fallback():
    for malformed in (None, "", " trace", "trace\n", 42, "x" * 513):
        rows = [event("handoff", trace=malformed), event("run_started", trace=malformed)]
        assert handoff_evidence(rows) == HandoffEvidence(set(), set())


def test_mixed_trace_or_organization_group_is_not_a_link_witness():
    assert handoff_evidence([event("handoff"), event("tool_call", trace="other")]) == HandoffEvidence(set(), set())
    assert handoff_evidence([event("handoff"), event("tool_call", org="other")]) == HandoffEvidence(set(), set())


def test_ambiguous_parent_is_not_resolved_by_input_order():
    for group in ([evidence([1]), evidence([1]), evidence(starts=[1])],
                  [evidence([1], [1]), evidence([1]), evidence([1])]):
        parents, statuses = resolve_handoff_parents(group)
        assert not parents
        assert list(statuses.values()) == ["ambiguous_handoff"]


def test_multiple_start_witnesses_may_agree_but_cannot_choose_between_parents():
    assert resolve_handoff_parents([evidence([1, 2]), evidence(starts=[1, 2])])[0] == {1: 0}
    assert resolve_handoff_parents([evidence([1]), evidence([2]), evidence(starts=[1, 2])]) == (
        {}, {2: "ambiguous_handoff"},
    )


def test_cycles_are_not_reported_as_parent_child_relationships():
    rows = [evidence([1], [3]), evidence([2], [1]), evidence([3], [2]), evidence(starts=[3])]
    assert resolve_handoff_parents(rows) == (
        {3: 2}, {0: "cyclic_handoff", 1: "cyclic_handoff", 2: "cyclic_handoff", 3: "unique_observed_handoff"},
    )


def test_self_handoff_not_a_parent_and_repeated_span_cannot_hide_ambiguity():
    assert resolve_handoff_parents([evidence([1], [1])]) == ({}, {})
    rows = [evidence([1]) for _ in range(10_000)] + [evidence(starts=[1])]
    assert resolve_handoff_parents(rows) == ({}, {10_000: "ambiguous_handoff"})


def test_long_chain_uses_iterative_cycle_detection():
    count = 10_000
    rows = [evidence([i], [i - 1] if i else []) for i in range(count)]
    parents, statuses = resolve_handoff_parents(rows)
    assert parents == {i: i - 1 for i in range(1, count)}
    assert set(statuses.values()) == {"unique_observed_handoff"}


def test_index_matches_exhaustive_oracle_over_random_histories():
    rng = Random(1794)
    for _ in range(1000):
        rows = [evidence(rng.sample(range(20), rng.randrange(5)), rng.sample(range(20), rng.randrange(4)))
                for _ in range(rng.randrange(35))]
        parents = {}
        statuses = {}
        for child, item in enumerate(rows):
            matching = [i for i, parent in enumerate(rows) if i != child and item.starts & parent.handoffs]
            if len(matching) == 1:
                parents[child] = matching[0]
                statuses[child] = "unique_observed_handoff"
            elif len(matching) > 1:
                statuses[child] = "ambiguous_handoff"
        cyclic = set()
        for child in parents:
            current = parents[child]
            seen = set()
            while current in parents and current not in seen:
                if current == child:
                    cyclic.add(child)
                    break
                seen.add(current)
                current = parents[current]
        for child in cyclic:
            del parents[child]
            statuses[child] = "cyclic_handoff"
        assert resolve_handoff_parents(rows) == (parents, statuses)
