"""Says the continuity overview once instead of several times. Nothing observed is dropped without a count."""
from __future__ import annotations

from typing import Any

FULL_DETAIL_HINT = 'Counters at zero and repeated evidence are left out. Call again with detail="full" for all of it.'
_SAID_ONCE = {"task_label", "task_identity_inferred", "proves_same_work"}  # association_contract says this for all


def _no_zeros(value: dict[str, Any]) -> dict[str, Any]:
    """Without counters at zero, and without "nothing was cut off" flags. A missing one means zero or no."""
    return {key: item for key, item in value.items()
            if not (type(item) is int and item == 0)
            and not (item is False and key.endswith(("truncated", "_reached", "_unexamined")))}


def _resource(item: dict[str, Any]) -> dict[str, Any]:
    out = _no_zeros(item)
    cited = set(out.get("evidence_event_ids") or [])
    if out.get("last_seen_event_id") in cited:
        out.pop("last_seen_event_id")
    for event, moment in (("pointer_evidence_event_id", "pointer_observed_at"),
                          ("display_hint_event_id", "display_hint_observed_at")):
        if out.get(event) in cited:
            out.pop(event)
            out.pop(moment, None)
    return out


def _pair(relation: dict[str, Any]) -> tuple[Any, Any, Any]:
    return relation.get("left_resource_ref"), relation.get("right_resource_ref"), relation.get("relation")


def _candidate(item: dict[str, Any]) -> dict[str, Any]:
    out = {key: value for key, value in _no_zeros(item).items() if key not in _SAID_ONCE and value != []}
    evidence = [_no_zeros(link) for link in out.get("association_evidence") or [] if isinstance(link, dict)]
    if len(evidence) == 1 and [*_pair(evidence[0])[:2]] == out.get("resource_refs"):
        for key in ("left_resource_ref", "right_resource_ref", "confidence", "association_status"):
            evidence[0].pop(key, None)  # the candidate itself has these
    if evidence:
        out["association_evidence"] = evidence
    return out


def _resumption(value: dict[str, Any]) -> dict[str, Any]:
    out = {key: item for key, item in _no_zeros(value).items() if item != [] or key == "candidates"}
    if isinstance(out.get("coverage"), dict):
        out["coverage"] = _no_zeros(out["coverage"])
    groups = out.get("observed_case_groups")
    if isinstance(groups, list):
        # A group of one is just a resource, and those are listed already.
        linked = [group for group in groups
                  if not (isinstance(group, dict) and group.get("assignment_status") == "independent_resource")]
        out["ungrouped_resources"] = len(groups) - len(linked)
        out["observed_case_groups"] = linked
        if not linked:
            out.pop("observed_case_groups")
    if "association_contract" in out:
        out["association_contract"] = ("Sessions are split at idle gaps and are not tasks. Candidates share stable "
                                       "pointers. That is not proof of the same task. Ask when it is unclear.")
    return out


def compact_continuity(graph: dict[str, Any]) -> dict[str, Any]:
    out = dict(graph)
    out["resources"] = [_resource(item) for item in graph.get("resources") or []]
    explained = {_pair(link) for item in graph.get("candidates") or [] for link in item.get("association_evidence") or []}
    candidates = list(graph.get("candidates") or [])
    linked = [item for item in candidates if len(item.get("resource_refs") or []) > 1 or item.get("agent_execution_ids")]
    out["candidates"] = [_candidate(item) for item in linked]
    if len(linked) < len(candidates):  # one resource on its own: "resources" has it already
        out["resources_without_observed_link"] = len(candidates) - len(linked)
    if "resource_relations" in graph:
        out["resource_relations"] = [_no_zeros(link) for link in graph["resource_relations"] or []
                                     if _pair(link) not in explained]
    for key in ("coverage", "reference_tail", "agent_lookup"):
        if isinstance(graph.get(key), dict):
            out[key] = _no_zeros(graph[key])
    if isinstance(graph.get("resumption"), dict):
        out["resumption"] = _resumption(graph["resumption"])
    out["detail_notice"] = FULL_DETAIL_HINT
    return out
