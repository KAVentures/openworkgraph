"""Explicit single-idea planning handoff from reviewed cross-packet scenarios.

Only existing planning metadata can be saved through the existing pipeline
transaction. Replays exact original inputs and current saved idea revisions.
No assessment, approval, skill, business action or new idea is created.
"""
from __future__ import annotations

from fractions import Fraction

from . import ai_implementation_cross_packet_portfolio as cross
from . import ai_implementation_planning as planning

FORMAT = "openworkgraph.implementation-cross-packet-planning-preview.v1"
EDITABLE = {"idea", "assessing", "on_hold"}


def by_id(rows, key):
    result = {}
    for r in rows:
        value = r[key]
        cross.require(value not in result, "Duplicate exact planning identity")
        result[value] = r
    return result


def graph_inventory(ideas):
    result = {}
    for x in ideas:
        key = x["idea_id"]
        cross.require(key not in result, "Duplicate saved idea identity")
        p = x.get("planning") or {}
        cross.require(isinstance(p, dict), "Invalid current saved planning")
        deps = p.get("depends_on", [])
        cross.require(isinstance(deps, list) and len(deps) <= 20 and all(isinstance(d, str) for d in deps)
                      and len(set(deps)) == len(deps), "Invalid existing dependency inventory")
        result[key] = deps
    return result


def reaches(graph, root, target):
    visited, stack = set(), [root]
    while stack:
        node = stack.pop()
        if node == target:
            return True
        if node in visited:
            continue
        visited.add(node)
        cross.require(node in graph, "Existing dependency points outside current saved portfolio")
        stack.extend(graph[node])
    return False


def preview(items, inventory_pin, spec, comparison_pin, reconciliation_pin, candidate_id, budget_estimate, ideas, confirmed):
    cross.require(confirmed is True, "Explicit cross-packet planning preview required")
    cross.pin(comparison_pin)
    cross.pin(reconciliation_pin)
    key = cross.ident(candidate_id)
    comparison = cross.compare(items, inventory_pin, spec, True)
    cross.require(comparison["comparison_sha256"] == comparison_pin, "Original reviewed scenario comparison changed")
    reconciliation = cross.reconcile(items, inventory_pin, ideas, True)
    cross.require(reconciliation["reconciliation_sha256"] == reconciliation_pin, "Current saved portfolio snapshot changed")
    return preview_from_replayed(comparison, reconciliation, key, budget_estimate, ideas)


def preview_from_replayed(comparison, reconciliation, key, budget_estimate, ideas):
    """Internal use only, after the exact comparison and reconciliation replay."""
    inventory_pin = comparison["inventory_sha256"]
    comparison_pin = comparison["comparison_sha256"]
    reconciliation_pin = reconciliation["reconciliation_sha256"]
    cross.require(reconciliation["inventory_sha256"] == inventory_pin, "Replayed inventory lineage differs")
    compared = by_id(comparison["candidate_rows"], "candidate_id")
    matched = by_id(reconciliation["candidate_rows"], "candidate_id")
    row, mapping = compared.get(key), matched.get(key)
    cross.require(row is not None and mapping is not None and row["status"] == "distinct_structurally_reviewed"
                  and mapping["mapping_status"] == "matched", "Select an exact distinct matched candidate")
    a = row["assessment"]
    saved = mapping["saved_idea"]
    cross.require(saved["state"] in EDITABLE and a is not None and
                  a["declared_assessment"]["feasibility"] == "plausible",
                  "Only editable matched candidates with declared plausible feasibility can be updated")
    by_saved_id = by_id(ideas, "idea_id")
    required = []
    prerequisite_rows = []
    for dep in row["declared_transitive_dependency_candidate_ids"]:
        m, x = matched[dep], compared[dep]
        cross.require(m["mapping_status"] == "matched" and x["assessment"] is not None and
                      x["assessment"]["declared_assessment"]["feasibility"] == "plausible",
                      "Resolve every declared direct and transitive prerequisite in the saved portfolio")
        d = m["saved_idea"]
        cross.require(d["state"] != "rejected", "A declared prerequisite is rejected")
        prerequisite_rows.append({"candidate_id": dep, "idea_id": d["idea_id"], "revision": d["revision"],
                                  "state": d["state"], "direct_dependency": dep in row["declared_direct_dependency_candidate_ids"]})
        if dep in row["declared_direct_dependency_candidate_ids"]:
            required.append(d["idea_id"])
    # Do not silently link a candidate with a differently entered idea preview.
    # Such a match is still reported by the read-only reconciliation; a user
    # must review the actual saved idea through existing ordinary governance.
    cross.require(saved["saved_preview_matches_retained_checkpoint"] is True and
                  all(matched[r["candidate_id"]]["saved_idea"]["saved_preview_matches_retained_checkpoint"] is True
                      for r in prerequisite_rows), "Exact saved ordinary preview differs from retained reviewed checkpoint")
    target = by_saved_id[saved["idea_id"]]
    current = target.get("planning") or {}
    cross.require(isinstance(current, dict) and set(current) <= {"owner", "team", "target_quarter", "budget", "depends_on"},
                  "Unrecognized existing planning fields")
    old = {"owner": current.get("owner", ""), "team": current.get("team", ""),
           "target_quarter": current.get("target_quarter", ""), "budget": current.get("budget"),
           "depends_on": current.get("depends_on", [])}
    combined = sorted(set(old["depends_on"]) | set(required))
    cross.require(len(combined) <= 20 and saved["idea_id"] not in combined, "Too many or self-referential dependencies")
    graph = graph_inventory(ideas)
    cross.require(all(d in graph for d in combined), "Existing or proposed dependency unavailable")
    cross.require(not any(reaches(graph, d, saved["idea_id"]) for d in combined), "Proposed dependencies would create a saved portfolio cycle")
    budget = old["budget"]
    if budget_estimate is not None:
        cross.require(budget is None, "Existing budget is preserved; use ordinary review to change it")
        requested = planning._interval([budget_estimate, budget_estimate], "one_time_implementation_cost")
        reviewed = planning._interval(a["declared_assessment"]["ranges"]["one_time_implementation_cost"], "one_time_implementation_cost")
        cross.require(reviewed is not None and reviewed[0] <= requested[0] <= reviewed[1], "Budget estimate outside reviewed implementation cost range")
        amount = float(requested[0])
        cross.require(Fraction(str(amount)) == requested[0], "Exact estimate cannot be represented by existing budget field")
        budget = {"amount": amount, "currency": comparison["currency"], "basis": "estimate"}
    added = sorted(set(combined) - set(old["depends_on"]))
    cross.require(added or budget_estimate is not None, "No new planning changes selected")
    return cross.seal(FORMAT, {
        "inventory_sha256": inventory_pin, "comparison_sha256": comparison_pin,
        "reconciliation_sha256": reconciliation_pin, "candidate_id": key,
        "idea_id": saved["idea_id"], "idea_state": saved["state"], "prior_idea_revision": saved["revision"],
        "previous_planning": old, "proposed_planning": {**old, "depends_on": combined, "budget": budget,
                                                        "expected_revision": saved["revision"]},
        "declared_prerequisite_saved_rows": prerequisite_rows,
        "added_dependency_idea_ids": added, "budget_estimate_added": budget_estimate is not None,
        "requested_budget_estimate_decimal": budget_estimate,
        "existing_unrelated_dependencies_preserved": True,
        "existing_budget_preserved_unless_missing": True, "existing_owner_team_quarter_preserved": True,
        "assessment_changed": False, "approval_changed": False, "new_idea_created": False,
        "human_review_required": True, **cross.FLAGS,
    }, "preview_sha256")
