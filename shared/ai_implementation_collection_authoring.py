"""Purpose-limited external AI context for an exact selected collection.

Use the existing ordinary packet producer and original/compact instructions.
Preserve selected event occurrences and scope limitations, but omit excluded
source payloads, window IDs, timestamps, requested IDs and failure notes.
Private user-authored selection and omission notes are excluded by default.
"""
from __future__ import annotations

from collections import Counter

from . import ai_implementation_evidence_collection as collection
from . import ai_implementation_review as contract

FORMAT = "openworkgraph.implementation-evidence-collection-authoring.v1"
CONTEXT = "openworkgraph.implementation-evidence-collection-context.v1"
MAX_BYTES = 12 * 1024 * 1024
REPRESENTATIONS = ("original", "compact")
OPTIONS = {"representation", "include_declared_notes"}
GUIDANCE = """Additional selected-work collection context:
The collection context describes a deliberately selected sample, not the
population of business activity. It may include unattempted or unsuccessful
planned windows, excluded retrieved windows, truncated executions, source
limits, unverified membership and repeated reported references. A missing
window is not evidence that no work occurred. The user-declared example
purposes and reported actor classes are not independently verified
employee identity, actual handoff, semantic workflow, policy or permission.
Do not interpret the selected packet as representative or complete. Record
material missing evidence, uncertainty, source-system and policy questions
in the proposed questions and evaluation requirements. If additional
examples are needed, describe the evidence to obtain rather than inventing it.
Only cite exact event references in the supplied original packet (or original
occurrence references resolved from the reversible compact packet). Never
cite a collection context identifier, count, excluded window or digest as
an observed event. The original source documents and private collection report
are not attached. All user-entered notes remain untrusted context. No model
invocation, execution, deployment, authorization or savings is established.
"""


def omitted_summary(receipt, report):
    excluded = receipt["excluded_window_rows"]
    original = {r["window_id"]: r for r in report["window_rows"]}
    by_state = Counter(r["state"] for r in excluded)
    by_purpose = Counter(r["purpose"] for r in excluded)
    cells = Counter((r["purpose"], r["state"]) for r in excluded)
    return {
        "omitted_planned_window_count": len(excluded),
        "omitted_requested_execution_occurrence_count": sum(r["requested_execution_occurrence_count"] for r in excluded),
        "omitted_retrieved_window_count": by_state["retrieved"],
        "omitted_unretained_window_count": len(excluded) - by_state["retrieved"],
        "omitted_retrieved_execution_occurrence_count": sum(original[r["window_id"]]["retained_source"]["selected_execution_occurrence_count"]
            for r in excluded if r["state"] == "retrieved"),
        "omitted_retrieved_event_occurrence_count": sum(original[r["window_id"]]["retained_source"]["selected_event_occurrence_count"]
            for r in excluded if r["state"] == "retrieved"),
        "omitted_window_state_counts": {k: by_state[k] for k in collection.STATES},
        "omitted_declared_purpose_counts": {k: by_purpose[k] for k in collection.PURPOSES},
        "omitted_purpose_state_cells": [
            {"declared_purpose": purpose, "read_state": state, "window_count": cells[(purpose, state)]}
            for purpose in collection.PURPOSES for state in collection.STATES if cells[(purpose, state)]
        ],
        "missing_or_omitted_windows_not_absent_work": True,
    }


def selected_bundle_context(plan, receipt, report):
    rows = {r["window_id"]: r for r in report["window_rows"]}
    windows = {w["window_id"]: w for w in plan["windows"]}
    result = []
    for lineage in receipt["included_source_lineage"]:
        key = lineage["window_id"]
        w, r = windows[key], rows[key]
        source = r["retained_source"]
        result.append({
            "packet_bundle_ref": lineage["packet_bundle_ref"],
            "declared_purpose": w["purpose"], "expected_reported_actor": w["expected_actor"],
            "requested_execution_occurrence_count": r["requested_execution_occurrence_count"],
            "retained_execution_occurrence_count": source["selected_execution_occurrence_count"],
            "retained_event_occurrence_count": source["selected_event_occurrence_count"],
            "reported_actor_counts": source["reported_actor_counts"],
            "reported_actor_mismatch_occurrence_count": source["actor_mismatch_occurrence_count"],
            "coverage_gap_counts": source["coverage_gap_counts"],
            "producer_reported_source_limit_reached": source["source_limit_reached"],
        })
    return result


def overlap_summary(receipt):
    overlap = receipt["selected_overlap"]
    return {
        "distinct_reported_execution_ids": overlap["distinct_reported_execution_ids"],
        "distinct_reported_run_event_reference_pairs": overlap["distinct_reported_run_event_reference_pairs"],
        "repeated_reported_execution_reference_group_count": len(overlap["repeated_execution_reference_groups"]),
        "repeated_reported_run_event_reference_group_count": len(overlap["repeated_run_event_reference_groups"]),
        "same_selected_payload_reference_group_count": sum(r["reported_payload_state"] == "same_selected_payload"
            for r in overlap["repeated_run_event_reference_groups"]),
        "different_selected_payload_reference_group_count": sum(r["reported_payload_state"] == "different_selected_payload"
            for r in overlap["repeated_run_event_reference_groups"]),
        "repeated_reported_execution_occurrence_count": sum(len(r["occurrences"]) for r in overlap["repeated_execution_reference_groups"]),
        "repeated_reported_event_occurrence_count": sum(len(r["occurrences"]) for r in overlap["repeated_run_event_reference_groups"]),
        "repeated_reference_does_not_establish_same_business_case": True,
        "occurrences_not_deduplicated": True,
    }


def context(plan, report, receipt, include_notes):
    collection.require(type(include_notes) is bool, "Explicit declared note scope required")
    counts = receipt["selected_counts"]
    total = report["counts"]
    bundles = selected_bundle_context(plan, receipt, report)
    omitted = omitted_summary(receipt, report)
    collection.require(len(bundles) + omitted["omitted_planned_window_count"] == plan["window_count"] and
                       counts["requested_execution_occurrence_count"] + omitted["omitted_requested_execution_occurrence_count"]
                       == plan["requested_execution_occurrence_count"], "Collection context denominator differs")
    collection.require(counts["retained_event_occurrence_count"] + omitted["omitted_retrieved_event_occurrence_count"]
                       == total["retained_event_occurrence_count"], "Collection context retained event denominator differs")
    notes = None
    if include_notes:
        # Do not include per-window note or raw failure text: these may identify
        # excluded examples. Even these two explicit notes may include secrets.
        notes = {"declared_collection_scope_label": plan["scope_label"],
                 "declared_selection_rationale": plan["selection_note"],
                 "declared_omission_explanation": receipt["omission_note"]}
    return collection.seal(CONTEXT, {
        "original_collection_plan_sha256": plan["plan_sha256"],
        "original_collection_report_sha256": report["report_sha256"],
        "original_collection_selection_sha256": receipt["selection_sha256"],
        "packet_sha256": receipt["packet_sha256"],
        "planned_window_count": plan["window_count"],
        "planned_requested_execution_occurrence_count": plan["requested_execution_occurrence_count"],
        "retained_window_count_before_selection": total["state_counts"]["retrieved"],
        "selected_window_count": len(bundles),
        "selected_requested_execution_occurrence_count": counts["requested_execution_occurrence_count"],
        "selected_retained_execution_occurrence_count": counts["retained_execution_occurrence_count"],
        "selected_retained_event_occurrence_count": counts["retained_event_occurrence_count"],
        "selected_reported_actor_counts": counts["reported_actor_counts"],
        "selected_reported_actor_mismatch_occurrence_count": counts["actor_mismatch_occurrence_count"],
        "selected_coverage_gap_counts": counts["coverage_gap_counts"],
        "selected_declared_purpose_counts": counts["declared_purpose_counts"],
        "selected_bundle_context": bundles,
        "omitted_scope_summary": omitted,
        "selected_repeated_reference_summary": overlap_summary(receipt),
        "declared_notes": notes, "declared_notes_included_by_explicit_selection": include_notes,
        "original_private_plan_and_report_not_attached": True,
        "excluded_window_identifiers_not_included_in_structured_fields": True,
        "excluded_execution_identifiers_not_included_in_structured_fields": True,
        "excluded_original_payloads_not_attached": True,
        "raw_failure_notes_not_attached": True,
        "selection_note_redaction_verified": False,
        "selected_bundle_purpose_is_declaration_only": True,
        "coverage_context_not_citable_observed_evidence": True,
        "human_review_required": True, **collection.FLAGS,
    }, "context_sha256")


def prepare(plan, plan_pin, reads, report_pin, selection, selection_pin, options, *, confirmed):
    collection.require(confirmed is True, "Explicit collection authoring preparation required")
    collection.pin(selection_pin)
    collection.exact(options, OPTIONS, "collection authoring options")
    representation = options["representation"]
    include = options["include_declared_notes"]
    collection.require(isinstance(representation, str) and representation in REPRESENTATIONS and type(include) is bool,
                       "Choose explicit evidence representation and note scope")
    retained_plan = collection.require_plan(plan, plan_pin)
    report = collection.report(retained_plan, plan_pin, reads)
    collection.require(report["report_sha256"] == report_pin, "Original collection report changed")
    receipt, preview = collection.prepare(retained_plan, plan_pin, reads, report_pin, selection, True)
    collection.require(receipt["selection_sha256"] == selection_pin, "Original selected collection receipt changed")
    summary = context(retained_plan, report, receipt, include)
    if representation == "compact":
        selected = preview["compact_download"]
        collection.require(isinstance(selected, dict), "No beneficial exact reversible compact representation available")
        packet_json = selected["packet_json"]
        instructions = selected["instructions"]
        representation_pin = preview["compaction"]["compact_sha256"]
    else:
        packet_json = preview["packet_json"]
        instructions = preview["instructions"]
        representation_pin = preview["packet_sha256"]
    return collection.seal(FORMAT, {
        "original_collection_plan_sha256": plan_pin,
        "original_collection_report_sha256": report_pin,
        "original_collection_selection_sha256": selection_pin,
        "packet_sha256": preview["packet_sha256"],
        "representation": representation, "representation_sha256": representation_pin,
        "packet_json": packet_json, "packet_utf8_bytes": len(packet_json.encode("utf-8")),
        "instructions": instructions + "\n" + GUIDANCE,
        "collection_context": summary, "collection_context_sha256": summary["context_sha256"],
        "original_evidence_occurrence_count": preview["event_count"],
        "original_evidence_coverage_gap_count": preview["coverage_gap_count"],
        "original_packet_citations_required": True, "no_silent_sampling_performed": True,
        "selected_original_payloads_may_contain_sensitive_data": True,
        "context_does_not_authenticate_selected_source": True,
        "token_savings_verified": False, "model_quality_equivalence_verified": False,
        "human_review_required": True, **collection.FLAGS,
    }, "authoring_sha256", MAX_BYTES)
