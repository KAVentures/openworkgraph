"""Sparse indexes for bounded, already-authorized resumption evidence."""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence, Set
from heapq import nsmallest
from typing import NamedTuple

Identity = tuple[str, str, str]
Pair = tuple[Identity, Identity]


def index_pair_history(
    current_pairs: Set[Pair],
    earlier_pairs: Sequence[Set[Pair]],
    visible_groups: Mapping[Identity, str],
) -> tuple[dict[Pair, list[int]], dict[str, dict[int, list[Pair]]]]:
    """Index exact shared pairs by earlier session and visible component.

    Session indices are newest-first; pair order within each session is
    deterministic. No transitive pair or time-based relation is introduced.
    Work is proportional to the scanned intersections, not every combination
    of current pair and earlier session.
    """
    pair_history: dict[Pair, list[int]] = {}
    group_history: dict[str, dict[int, list[Pair]]] = {}
    for index in range(len(earlier_pairs) - 1, -1, -1):
        for pair in sorted(current_pairs & earlier_pairs[index]):
            pair_history.setdefault(pair, []).append(index)
            group = visible_groups.get(pair[0])
            if group is not None and visible_groups.get(pair[1]) == group:
                group_history.setdefault(group, {}).setdefault(index, []).append(pair)
    return pair_history, group_history


class CandidateRank(NamedTuple):
    session_index: int
    confidence: float
    shared_count: int
    gap_seconds: int
    status: str
    assignment_status: str
    correlated_pair_count: int


def select_candidate_ranks(
    ranks: Iterable[CandidateRank], limit: int,
) -> tuple[list[CandidateRank], int]:
    """Select the strongest bounded candidates without expanding their evidence.

    Preserve existing stable ordering: confidence, shared pointer count, then
    rounded gap. Equal keys retain input order (newest session first).
    """
    total = 0

    def counted():
        nonlocal total
        for rank in ranks:
            total += 1
            yield rank

    selected = nsmallest(
        limit, counted(),
        key=lambda rank: (-rank.confidence, -rank.shared_count, rank.gap_seconds),
    )
    return selected, total


def select_pointer_evidence(
    shared: Set[Identity],
    specific: Set[Identity],
    corroborated: Set[Pair],
    limit: int,
) -> tuple[list[Identity], list[Pair]]:
    """Prioritize complete exact-pair witnesses, then nonroutine identities.

    The output budget is for identities, not edges. Only return a visible pair
    if both endpoints are selected and both are nonroutine shared identities.
    Ordering is deterministic navigation, never an additional confidence score.
    """
    if limit <= 0:
        return [], []
    specific = shared & specific
    pairs = sorted(pair for pair in corroborated
                   if pair[0] != pair[1] and pair[0] in specific and pair[1] in specific)
    chosen: list[Identity] = []
    selected: set[Identity] = set()

    def add(identity: Identity) -> None:
        if identity not in selected:
            selected.add(identity)
            chosen.append(identity)

    for left, right in pairs:
        missing = int(left not in selected) + int(right not in selected)
        if len(chosen) + missing <= limit:
            add(left)
            add(right)
        if len(chosen) == limit:
            break

    for identities in (specific, shared - specific):
        for identity in sorted(identities):
            if len(chosen) == limit:
                break
            add(identity)
        if len(chosen) == limit:
            break

    return chosen, [pair for pair in pairs if pair[0] in selected and pair[1] in selected]


class GroupEvidence(NamedTuple):
    members: list[Identity]
    visible_pairs: list[Pair]
    event_ids: list[str]
    observed_pair_count: int
    evidence_truncated: bool


def project_group_evidence(
    members: Set[Identity],
    pair_events: Mapping[Pair, Set[str]],
    historically_shared: Set[Pair],
    member_limit: int,
    evidence_limit: int,
) -> GroupEvidence:
    """Project a component with citations that refer only to visible members.

    Retain the full observed-edge count separately. Prefer corroborated
    historical pairs in oversized components; never turn connectivity or
    an omitted edge into direct evidence.
    """
    pairs = {
        pair for pair, events in pair_events.items()
        if events and pair[0] != pair[1] and pair[0] in members and pair[1] in members
    }
    if len(members) <= member_limit:
        selected = sorted(members)
    else:
        selected, _ = select_pointer_evidence(
            members, members, (pairs & historically_shared) or pairs, member_limit,
        )
    selected_set = set(selected)
    visible = sorted(pair for pair in pairs
                     if pair[0] in selected_set and pair[1] in selected_set)
    events = sorted({event_id for pair in visible for event_id in pair_events[pair]})
    return GroupEvidence(
        selected, visible, events[:evidence_limit], len(pairs),
        len(visible) < len(pairs) or len(events) > evidence_limit,
    )
