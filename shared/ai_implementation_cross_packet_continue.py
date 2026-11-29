"""Continue one matched saved opportunity through existing product surfaces.

This read-only operation checks the current saved lineage against the exact
retained reviewed checkpoint. Opening an idea is navigation. Preparing a
shadow draft transfers original evidence and proposal only, not saved
assessments, approvals, planning data, deployment or business permissions.
"""
from __future__ import annotations

from . import ai_implementation_cross_packet_portfolio as cross

FORMAT = "openworkgraph.implementation-cross-packet-continuation.v1"
PURPOSES = {"open_saved_idea", "prepare_shadow_draft"}


def prepare(items, inventory_pin, reconciliation_pin, candidate_id, purpose, ideas, confirmed):
    cross.require(confirmed is True, "Explicit selected continuation required")
    cross.pin(reconciliation_pin)
    key = cross.ident(candidate_id)
    cross.require(isinstance(purpose, str) and purpose in PURPOSES, "Unknown continuation purpose")
    inv, _ = cross.require_inventory(items, inventory_pin)
    recon = cross.reconcile(items, inventory_pin, ideas, True)
    cross.require(recon["reconciliation_sha256"] == reconciliation_pin, "Current saved portfolio snapshot changed")
    original = next((r for r in inv["candidate_rows"] if r["candidate_id"] == key), None)
    mapped = next((r for r in recon["candidate_rows"] if r["candidate_id"] == key), None)
    cross.require(original is not None and original["status"] == "distinct_structurally_reviewed" and mapped is not None and
                  mapped["mapping_status"] == "matched", "Select an exact distinct matched saved opportunity")
    saved = mapped["saved_idea"]
    selection, checkpoint, packet = None, None, None
    if purpose == "prepare_shadow_draft":
        # A saved idea whose original preview differs may still be opened for
        # inspection. It may not be presented as the exact current shadow basis.
        cross.require(saved["saved_preview_matches_retained_checkpoint"] is True,
                      "Saved ordinary preview differs from retained reviewed checkpoint")
        cross.require(saved["state"] != "rejected", "Rejected saved opportunity cannot be continued into a shadow draft here")
        selection, checkpoint, packet = cross.select(items, inventory_pin, key, True)
        cross.require(selection["ordinary_preview_sha256"] == original["ordinary_preview_sha256"] and
                      selection["packet_sha256"] == mapped["packet_sha256"] and
                      selection["proposal_sha256"] == mapped["proposal_sha256"],
                      "Original selected shadow proposal lineage changed")
    return cross.seal(FORMAT, {
        "inventory_sha256": inventory_pin, "reconciliation_sha256": reconciliation_pin,
        "portfolio_lineage_snapshot_sha256": recon["portfolio_lineage_snapshot_sha256"],
        "purpose": purpose, "candidate_id": key,
        "packet_sha256": original["packet_sha256"], "proposal_sha256": original["proposal_sha256"],
        "structural_review_sha256": original["structural_review_sha256"],
        "ordinary_preview_sha256": original["ordinary_preview_sha256"],
        "saved_idea_id": saved["idea_id"], "saved_idea_revision": saved["revision"], "saved_idea_state": saved["state"],
        "saved_preview_matches_retained_checkpoint": saved["saved_preview_matches_retained_checkpoint"],
        "saved_assessment_exists": saved["has_assessment"],
        "shadow_selection": selection, "original_shadow_inputs_returned": checkpoint is not None,
        "shadow_draft_human_review_required": purpose == "prepare_shadow_draft",
        "saved_idea_reference_is_navigation_context_only": True,
        "shadow_package_bound_to_saved_idea": False,
        "shadow_draft_written": False, "ordinary_editor_written": False,
        "saved_assessment_transferred": False, "saved_planning_transferred": False,
        "saved_approval_transferred": False, "new_idea_created": False,
        "current_snapshot_not_future_state": True,
        "human_review_required": True, **cross.FLAGS,
    }, "continuation_sha256"), checkpoint, packet
