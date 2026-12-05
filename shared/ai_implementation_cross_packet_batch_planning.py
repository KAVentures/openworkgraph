"""Atomic portfolio planning for a selected subset of reviewed opportunities.

Reuses the ordinary single-idea preview, exactly once per selected row
against one replayed comparison and one current saved snapshot. Checks the
union of all proposed links, including existing links outside the inventory.
No assessment, approval, budget grant, implementation or execution follows
from this artifact. Only explicit selected missing-budget estimates and
direct declared dependency links can be changed.
"""
from __future__ import annotations

from collections import Counter

from . import ai_implementation_cross_packet_portfolio as cross
from . import ai_implementation_cross_packet_planning as single
from . import ai_implementation_review as contract

PREVIEW = "openworkgraph.implementation-cross-packet-batch-planning-preview.v1"
RESULT = "openworkgraph.implementation-cross-packet-batch-planning-result.v1"
SELECTION_FIELDS = {"candidate_id", "budget_estimate"}
MAX_SELECTED = 16


def graph_check(graph):
    """Validate all edges and cycles, not only individual proposed additions."""
    active, done = set(), set()
    for key, deps in graph.items():
        cross.require(key not in deps and all(d in graph for d in deps), "Saved dependency graph contains a missing or self dependency")
    # Explicit iterative DFS avoids recursion at the ordinary portfolio limit.
    for root in sorted(graph):
        if root in done:
            continue
        stack = [(root, iter(graph[root]))]
        active.add(root)
        while stack:
            node, children = stack[-1]
            child = next(children, None)
            if child is None:
                stack.pop()
                active.remove(node)
                done.add(node)
            else:
                cross.require(child not in active, "Combined selected changes would create a saved portfolio dependency cycle")
                if child not in done:
                    active.add(child)
                    stack.append((child, iter(graph[child])))
    return True


def graph_pin(graph):
    return contract._digest([{"idea_id": key, "depends_on": sorted(graph[key])} for key in sorted(graph)])


def dependency_review(comparison, reconciliation, future, selected_ids):
    """Expose declared direct links still missing, including unselected rows.

    A target with a matched declared prerequisite is not evidence that the
    prerequisite's own saved dependencies have been installed. Show every
    declared edge without auto-writing unselected candidates.
    """
    mapped = single.by_id(reconciliation["candidate_rows"], "candidate_id")
    rows = []
    for row in comparison["candidate_rows"]:
        if row["status"] != "distinct_structurally_reviewed":
            continue
        key = row["candidate_id"]
        target = mapped[key]
        for dep in row["declared_direct_dependency_candidate_ids"]:
            other = mapped[dep]
            a, b = target["saved_idea"], other["saved_idea"]
            if target["mapping_status"] != "matched" or other["mapping_status"] != "matched":
                state = "unresolved_saved_lineage"
            elif not a["saved_preview_matches_retained_checkpoint"] or not b["saved_preview_matches_retained_checkpoint"]:
                state = "saved_preview_differs"
            elif b["state"] == "rejected":
                state = "prerequisite_rejected"
            elif b["idea_id"] in future[a["idea_id"]]:
                state = "link_present_after_selected_changes"
            else:
                state = "declared_link_not_saved"
            rows.append({"candidate_id": key, "prerequisite_candidate_id": dep,
                         "target_selected_for_update": key in selected_ids, "disposition": state})
    return rows


def prepare(items, inventory_pin, spec, comparison_pin, reconciliation_pin, selected, ideas, confirmed):
    cross.require(confirmed is True, "Explicit selected planning preview required")
    cross.pin(comparison_pin)
    cross.pin(reconciliation_pin)
    cross.require(isinstance(selected, list) and 1 <= len(selected) <= MAX_SELECTED,
                  "Select one to sixteen distinct planning updates")
    comparison = cross.compare(items, inventory_pin, spec, True)
    cross.require(comparison["comparison_sha256"] == comparison_pin, "Original reviewed scenario comparison changed")
    reconciliation = cross.reconcile(items, inventory_pin, ideas, True)
    cross.require(reconciliation["reconciliation_sha256"] == reconciliation_pin, "Current saved portfolio snapshot changed")
    original_graph = single.graph_inventory(ideas)
    graph_check(original_graph)
    future_graph = {k: list(v) for k, v in original_graph.items()}
    keys, saved_ids, previews = set(), set(), []
    for choice in selected:
        cross.exact(choice, SELECTION_FIELDS, "selected planning update")
        key = cross.ident(choice["candidate_id"])
        cross.require(key not in keys, "Duplicate selected candidate")
        keys.add(key)
        row = single.preview_from_replayed(comparison, reconciliation, key, choice["budget_estimate"], ideas)
        idea_id = row["idea_id"]
        cross.require(idea_id not in saved_ids, "Two selected candidates map to the same saved idea")
        saved_ids.add(idea_id)
        future_graph[idea_id] = row["proposed_planning"]["depends_on"]
        previews.append(row)
    graph_check(future_graph)
    edges = dependency_review(comparison, reconciliation, future_graph, keys)
    return cross.seal(PREVIEW, {
        "inventory_sha256": inventory_pin, "comparison_sha256": comparison_pin,
        "reconciliation_sha256": reconciliation_pin, "selected_count": len(previews),
        "selected_updates": selected, "planning_previews": previews,
        "current_dependency_graph_sha256": graph_pin(original_graph),
        "proposed_dependency_graph_sha256": graph_pin(future_graph),
        "declared_direct_link_review": edges,
        "declared_direct_link_disposition_counts": dict(sorted(Counter(r["disposition"] for r in edges).items())),
        "added_dependency_count": sum(len(r["added_dependency_idea_ids"]) for r in previews),
        "missing_budget_estimate_count": sum(r["budget_estimate_added"] for r in previews),
        "whole_proposed_graph_cycle_checked": True, "unselected_candidates_not_updated": True,
        "existing_unrelated_dependencies_preserved": True,
        "existing_budget_preserved_unless_missing": True, "existing_owner_team_quarter_preserved": True,
        "atomic_save_required": True, "combined_portfolio_capacity_or_savings": None,
        "assessment_changed": False, "approval_changed": False, "new_idea_created": False,
        "human_review_required": True, **cross.FLAGS,
    }, "batch_planning_preview_sha256")


def result(preview, saved, before, final_graph):
    """Verify exact post-write rows and graph while the write transaction is open."""
    cross.require(len(saved) == preview["selected_count"], "Saved planning population differs")
    cross.require(graph_pin(final_graph) == preview["proposed_dependency_graph_sha256"], "Saved dependency graph differs from preview")
    graph_check(final_graph)
    rows = []
    for p, idea, old in zip(preview["planning_previews"], saved, before):
        expected = {k: v for k, v in p["proposed_planning"].items() if k != "expected_revision"}
        cross.require(old["idea_id"] == idea["idea_id"] == p["idea_id"] and
                      old["revision"] == p["prior_idea_revision"] and idea["revision"] == old["revision"] + 1 and
                      idea["state"] == old["state"] == p["idea_state"] and
                      idea["assessment"] == old["assessment"] and idea.get("score") == old.get("score") and
                      idea.get("ai_proposal_handoff") == old.get("ai_proposal_handoff") and
                      idea["title"] == old["title"] and idea.get("description") == old.get("description") and
                      idea.get("source") == old.get("source") and idea.get("process_reference") == old.get("process_reference") and
                      idea.get("planning") == expected and idea["execution_authorized"] is False,
                      "Saved ordinary planning record differs from exact preview")
        history = idea["history"]
        cross.require(bool(history) and history[-1].get("action") == "planning_saved" and
                      history[-1].get("revision") == idea["revision"] and history[-1].get("planning") == expected and
                      history[-1].get("previous_planning") == old.get("planning"), "Ordinary planning audit history differs")
        rows.append({"candidate_id": p["candidate_id"], "idea_id": idea["idea_id"], "revision": idea["revision"],
                     "state": idea["state"], "planning_preview_sha256": p["preview_sha256"],
                     "added_dependency_idea_ids": p["added_dependency_idea_ids"], "budget_estimate_added": p["budget_estimate_added"],
                     "assessment_changed": False, "approval_changed": False, "execution_authorized": False})
    return cross.seal(RESULT, {
        "inventory_sha256": preview["inventory_sha256"], "comparison_sha256": preview["comparison_sha256"],
        "reconciliation_sha256": preview["reconciliation_sha256"],
        "batch_planning_preview_sha256": preview["batch_planning_preview_sha256"],
        "saved_dependency_graph_sha256": preview["proposed_dependency_graph_sha256"],
        "saved_count": len(rows), "saved_rows": rows,
        "atomic_save": True, "unselected_candidates_updated": False, "portfolio_written": True,
        "assessment_changed": False, "approval_changed": False, "new_idea_created": False,
        "execution_authorized": False, "external_sharing_authorized": False, "deployment_verified": False,
    }, "batch_planning_result_sha256")
