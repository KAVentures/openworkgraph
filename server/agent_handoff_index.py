"""Conservative indexed linkage of observed structural agent handoffs."""
from __future__ import annotations

from collections import defaultdict
from typing import Any, NamedTuple

Witness = tuple[str, str, str]  # organization, explicit trace, exact span


class HandoffEvidence(NamedTuple):
    handoffs: set[Witness]
    starts: set[Witness]


def _token(value: Any) -> str:
    if not isinstance(value, str) or not 0 < len(value) <= 512:
        return ""
    if any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in value):
        return ""
    return value


def handoff_evidence(events: list[dict[str, Any]]) -> HandoffEvidence:
    """Use explicit trace and span identifiers; never fall back to run/session IDs.

    Cross-actor handoffs are possible within a trace. Organizations must agree;
    empty organization IDs denote legacy unscoped evidence. A group with mixed
    organization or explicit trace identities is unsuitable for linkage.
    """
    scopes: set[tuple[str, str]] = set()
    organizations: set[str] = set()
    handoffs: set[Witness] = set()
    starts: set[Witness] = set()
    for event in events:
        if not isinstance(event, dict):
            continue
        org_raw = event.get("organization_id")
        org = _token(org_raw)
        if org_raw not in (None, "") and not org:
            return HandoffEvidence(set(), set())
        organizations.add(org)
        meta = event.get("metadata")
        if not isinstance(meta, dict):
            continue
        trace = meta.get("trace")
        if not isinstance(trace, dict):
            continue
        trace_id = _token(trace.get("trace_id"))
        if not trace_id:
            continue
        scopes.add((org, trace_id))
        span = _token(trace.get("span_id"))
        if not span:
            continue
        witness = (org, trace_id, span)
        if meta.get("operation") == "handoff":
            handoffs.add(witness)
        elif meta.get("operation") == "run_started":
            starts.add(witness)
    if len(organizations) > 1 or len(scopes) > 1:
        return HandoffEvidence(set(), set())
    return HandoffEvidence(handoffs, starts)


def resolve_handoff_parents(
    evidence: list[HandoffEvidence],
) -> tuple[dict[int, int], dict[int, str]]:
    """Resolve only unique nonself parents and discard all edges in cycles.

    An index needs at most three distinct owners per witness: after excluding
    the child itself, two other owners suffice to establish ambiguity. This
    bounds even adversarially repeated handoff spans. No timing inference.
    """
    owners: dict[Witness, set[int]] = defaultdict(set)
    for index, item in enumerate(evidence):
        for witness in item.handoffs:
            bucket = owners[witness]
            if len(bucket) < 3:
                bucket.add(index)
    parents: dict[int, int] = {}
    statuses: dict[int, str] = {}
    for child, item in enumerate(evidence):
        candidates: set[int] = set()
        for witness in item.starts:
            candidates.update(owner for owner in owners.get(witness, ()) if owner != child)
            if len(candidates) > 1:
                break
        if len(candidates) == 1:
            parents[child] = next(iter(candidates))
            statuses[child] = "unique_observed_handoff"
        elif candidates:
            statuses[child] = "ambiguous_handoff"

    # Each child has at most one parent, so directed cycles can be identified
    # in linear time without recursion or graph-wide pairwise searches.
    visited: set[int] = set()
    cyclic: set[int] = set()
    for node in parents:
        if node in visited:
            continue
        path: dict[int, int] = {}
        current = node
        while current in parents and current not in visited and current not in path:
            path[current] = len(path)
            current = parents[current]
        if current in path:
            cyclic.update(item for item, position in path.items() if position >= path[current])
        visited.update(path)
    for child in cyclic:
        del parents[child]
        statuses[child] = "cyclic_handoff"
    return parents, statuses
