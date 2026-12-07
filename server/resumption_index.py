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
