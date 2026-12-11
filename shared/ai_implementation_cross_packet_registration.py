"""Atomic registration preview for a deliberately selected set of reviewed ideas.

No semantic or business verification is inferred. Replays exact original
ordinary drafts, rejects any existing or ambiguous proposal lineage, and
prepares only the ordinary unassessed idea records. No planning assumptions,
budget, assessment, approval, skill, or execution authority transfers.
"""
from __future__ import annotations

from . import ai_implementation_cross_packet_portfolio as cross
from . import ai_opportunity_handoff as handoff
from . import ai_implementation_review as contract

PREVIEW = "openworkgraph.implementation-cross-packet-registration-preview.v1"
RESULT = "openworkgraph.implementation-cross-packet-registration-result.v1"
MAX_SELECTED = 16


def prepare(items, inventory_pin, reconciliation_pin, selected, ideas, max_ideas, confirmed):
    cross.require(confirmed is True, "Explicit review of selected original opportunity drafts required")
    cross.pin(reconciliation_pin)
    inv, retained = cross.require_inventory(items, inventory_pin)
    current = cross.reconcile(items, inventory_pin, ideas, True)
    cross.require(current["reconciliation_sha256"] == reconciliation_pin, "Current saved portfolio lineage changed")
    cross.require(type(max_ideas) is int and max_ideas >= 1 and len(ideas) <= max_ideas,
                  "Invalid current portfolio capacity")
    cross.require(isinstance(selected, list) and 1 <= len(selected) <= MAX_SELECTED,
                  "Select one to sixteen distinct reviewed candidates")
    cross.require(len(ideas) + len(selected) <= max_ideas, "Selected opportunities exceed remaining portfolio capacity")
    by_inv = {r["candidate_id"]: r for r in inv["candidate_rows"]}
    by_saved = {r["candidate_id"]: r for r in current["candidate_rows"]}
    selected_ids, rows, records = set(), [], []
    for sel in selected:
        cross.exact(sel, {"candidate_id", "ordinary_preview_sha256"}, "explicit registration selection")
        key = cross.ident(sel["candidate_id"])
        cross.pin(sel["ordinary_preview_sha256"])
        x = by_inv.get(key)
        cross.require(key not in selected_ids and x is not None and x["status"] == "distinct_structurally_reviewed" and
                      x["ordinary_preview_sha256"] == sel["ordinary_preview_sha256"],
                      "Unknown, duplicate or stale original reviewed candidate")
        selected_ids.add(key)
        mapping = by_saved[key]
        cross.require(mapping["mapping_status"] == "not_recorded" and mapping["matching_saved_lineage_count"] == 0,
                      "Selected candidate already exists or its saved lineage is ambiguous")
        cp, packet, ordinary, proposal = retained[key]
        # Use the same producer and confirmation contract as individual idea
        # creation. This is a private internal preparation, not a write.
        draft = {"sources": [cross.decode(s, cross.MAX_TOTAL_BYTES) for s in cp["sources"]],
                 "proposal": proposal, "title": cp["draft"]["title"], "description": cp["draft"]["description"]}
        idea, lineage = handoff.confirm({"draft": draft, "expected_preview_sha256": ordinary["preview_sha256"],
                                        "confirm_create_idea": True})
        cross.require(lineage["packet_sha256"] == packet["packet_sha256"] == x["packet_sha256"] and
                      lineage["proposal_sha256"] == x["proposal_sha256"] and
                      lineage["structural_review_sha256"] == x["structural_review_sha256"] and
                      lineage["preview_sha256"] == x["ordinary_preview_sha256"],
                      "Original ordinary registration lineage changed")
        rows.append({
            "candidate_id": key, "department_label": x["department_label"],
            "packet_sha256": lineage["packet_sha256"], "proposal_sha256": lineage["proposal_sha256"],
            "structural_review_sha256": lineage["structural_review_sha256"],
            "ordinary_preview_sha256": lineage["preview_sha256"],
            "human_entered_title": idea["title"], "human_entered_description": idea["description"],
            "state_on_create": "idea", "assessment_on_create": None, "planning_on_create": None,
            "execution_authorized": False,
        })
        records.append((idea, lineage))
    # Order is an explicit part of the preview and result. The UI defaults to
    # inventory order; a reordered request cannot confirm the old preview.
    preview = cross.seal(PREVIEW, {
        "inventory_sha256": inventory_pin, "reconciliation_sha256": reconciliation_pin,
        "selected_candidate_count": len(rows), "candidate_rows": rows,
        "current_saved_idea_count": len(ideas), "portfolio_capacity": max_ideas,
        "remaining_capacity_after_create": max_ideas - len(ideas) - len(rows),
        "atomic_registration_required": True, "ordinary_exact_preview_replayed": True,
        "all_selected_lineages_not_recorded": True, "unassessed_ideas_only": True,
        "original_private_checkpoint_payloads_not_persisted": True,
        "planning_assumptions_transferred": False, "assessment_transferred": False,
        "approval_transferred": False, "human_review_required": True, **cross.FLAGS,
    }, "registration_preview_sha256")
    return preview, records


def result(preview, created):
    """Project exact committed idea metadata; never attach private sources."""
    cross.require(len(created) == preview["selected_candidate_count"], "Created opportunity population differs")
    rows = []
    ids = set()
    for x, idea in zip(preview["candidate_rows"], created):
        lin = idea["ai_proposal_handoff"]
        key = idea["idea_id"]
        cross.require(isinstance(key, str) and cross.link.IDEA.fullmatch(key) and key not in ids and
                      idea["revision"] == 1 and idea["state"] == "idea" and idea["assessment"] is None and
                      idea.get("planning") is None and idea["execution_authorized"] is False and
                      idea["title"] == x["human_entered_title"] and idea["description"] == x["human_entered_description"] and
                      lin["packet_sha256"] == x["packet_sha256"] and lin["proposal_sha256"] == x["proposal_sha256"] and
                      lin["structural_review_sha256"] == x["structural_review_sha256"] and lin["preview_sha256"] == x["ordinary_preview_sha256"],
                      "Unexpected created ordinary idea lineage")
        ids.add(key)
        rows.append({
            "candidate_id": x["candidate_id"], "idea_id": key, "revision": 1, "state": "idea",
            "packet_sha256": x["packet_sha256"], "proposal_sha256": x["proposal_sha256"],
            "ordinary_preview_sha256": x["ordinary_preview_sha256"], "assessment": None,
            "planning": None, "execution_authorized": False,
        })
    # Called inside the same transaction, before the connection commits.
    # Any unexpected projection raises and rolls back every insertion.
    return cross.seal(RESULT, {
        "inventory_sha256": preview["inventory_sha256"], "reconciliation_sha256": preview["reconciliation_sha256"],
        "registration_preview_sha256": preview["registration_preview_sha256"],
        "created_count": len(rows), "created_rows": rows,
        "all_created_unassessed": True, "atomic_registration": True,
        "portfolio_written": True, "assessment_changed": False, "planning_changed": False,
        "approval_changed": False, "execution_authorized": False,
        "external_model_invoked": False, "external_sharing_authorized": False,
        "original_private_checkpoint_payloads_persisted": False,
    }, "registration_result_sha256")
