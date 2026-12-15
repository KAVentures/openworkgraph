"""Original/fresh evidence comparison, canonical lineage and revision boundaries."""
import copy
import itertools
import json

import pytest

from shared import ai_implementation_review as contract
from shared import ai_implementation_evidence_refresh as refresh
from test_ai_implementation_review import source, proposal


def evidence(run="a", events=("b",), *, title="Invoice review", actor="human", truncated=False, verified=True,
             duration=1, window=None, limited=False):
    """Build bounded, synthetic canonical evidence, preserving exact values."""
    eid = "execution:" + run * 16
    return {
        "format": contract.SOURCE, "canonical_evidence_included": True,
        "provenance": {"source_limit_reached": limited, "requested_window": window},
        "executions": [{"execution_id": eid, "actor_kind": actor, "outcome_status": "unknown"}],
        "canonical_evidence": [{
            "execution_id": eid, "observed_event_count": len(events) + int(truncated),
            "returned_event_count": len(events), "events_truncated": truncated,
            "event_membership_verified": verified, "trace_lookup": {"tool": "get_workflow_trace"},
            "events": [{"event_ref": "event:" + e * 16, "event_type": "focus",
                        "window_title": title, "duration_seconds": duration} for e in events],
        }],
    }


def setup(original=None, fresh=None):
    original = [evidence()] if original is None else original
    fresh = [evidence(title="Invoice exception review")] if fresh is None else fresh
    original_proposal = proposal(original)
    old_packet, fresh_packet = contract.prepare(original), contract.prepare(fresh)
    opts = {
        "original_packet_sha256": old_packet["packet_sha256"],
        "original_proposal_sha256": contract._digest(original_proposal),
        "fresh_packet_sha256": fresh_packet["packet_sha256"],
        "fresh_max_bytes": 524288, "confirmed": True,
    }
    return original, original_proposal, fresh, opts


def prepare(original=None, fresh=None):
    a, p, b, opts = setup(original, fresh)
    report = refresh.compare(a, p, b, **opts)
    author_opts = {**opts, "expected_comparison_sha256": report["comparison_sha256"], "include_original_evidence": False}
    authored = refresh.authoring(a, p, b, **author_opts)
    review_opts = {**author_opts, "expected_authoring_sha256": authored["authoring_sha256"]}
    return a, p, b, opts, report, authored, review_opts


def verify_pin(value, field):
    assert contract._digest({k: v for k, v in value.items() if k != field}) == value[field]


def test_exact_changed_selected_payload_and_run_without_raw_observed_content():
    a, p, b, opts = setup()
    report = refresh.compare(a, p, b, **opts)
    assert report["event_state_counts"] == {
        "only_in_original_selection": 0, "only_in_fresh_selection": 0, "ambiguous_repeated_reference": 0,
        "unique_reference_same_observed_payload": 0, "unique_reference_changed_observed_payload": 1,
    }
    row = report["event_rows"][0]
    assert row["unique_payload_field_changes"] == {
        "only_original_fields": [], "only_fresh_fields": [], "changed_value_fields": ["window_title"],
    }
    assert row["original_occurrences"][0]["ref"] == row["fresh_occurrences"][0]["ref"]
    assert row["original_occurrences"][0]["observed_payload_sha256"] != row["fresh_occurrences"][0]["observed_payload_sha256"]
    assert report["run_state_counts"]["unique_reference_changed_selected_run"] == 1
    assert report["original_proposal_citation_rows"][0]["fresh_candidate_count"] == 1
    assert report["original_proposal_citation_rows"][0]["fresh_support_for_original_claim_verified"] is False
    assert report["actual_business_case_identity_verified"] is False
    assert "Invoice exception review" not in json.dumps(report)
    assert "Invoice review" not in json.dumps(report)
    verify_pin(report, "comparison_sha256")


def test_same_reference_same_payload_different_coverage_and_source_digest():
    a, p, b, opts = setup(fresh=[evidence(truncated=True, verified=False, limited=True, window={"since": "fixture"})])
    report = refresh.compare(a, p, b, **opts)
    assert report["event_state_counts"]["unique_reference_same_observed_payload"] == 1
    assert report["run_state_counts"]["unique_reference_changed_selected_run"] == 1
    assert report["fresh_coverage"]["coverage_gap_counts"] == {
        "source_limit_reached": 1, "truncated_execution": 1, "empty_execution": 0, "unverified_membership": 1,
    }
    assert report["original_coverage"]["coverage_gap_counts"]["truncated_execution"] == 0
    assert report["bundle_state_counts"]["only_original_source_digest"] == 1
    assert report["bundle_state_counts"]["only_fresh_source_digest"] == 1
    assert report["selected_population_not_representative"] is True


def test_original_and_fresh_only_events_not_called_deleted_or_new_work():
    a, p, b, opts = setup(original=[evidence(events=("b", "c"))], fresh=[evidence(events=("c", "d"))])
    report = refresh.compare(a, p, b, **opts)
    assert report["event_state_counts"]["only_in_original_selection"] == 1
    assert report["event_state_counts"]["only_in_fresh_selection"] == 1
    assert report["event_state_counts"]["unique_reference_same_observed_payload"] == 1
    assert report["missing_from_selection_not_deleted_or_absent_from_business"] is True
    assert report["original_proposal_citation_rows"][0]["fresh_reference_candidates"] == []
    assert report["original_coverage"]["selected_event_occurrence_count"] == 2
    assert report["fresh_coverage"]["selected_event_occurrence_count"] == 2


@pytest.mark.parametrize("old_count,new_count", [(2, 1), (1, 2), (2, 2), (2, 3), (3, 0), (0, 3)])
def test_repeated_reference_ambiguity_retains_every_selected_occurrence(old_count, new_count):
    def group(n, tag):
        if not n:
            return [evidence(run="f", events=("e",), window={"tag": tag})]
        return [evidence(window={"tag": tag, "n": i}) for i in range(n)]
    a, p, b, opts = setup(group(old_count, "old"), group(new_count, "fresh"))
    report = refresh.compare(a, p, b, **opts)
    row = next(r for r in report["event_rows"] if r["reported_execution_id"] == "execution:" + "a"*16)
    assert row["state"] == "ambiguous_repeated_reference"
    assert row["unique_payload_field_changes"] is None
    assert len(row["original_occurrences"]) == old_count
    assert len(row["fresh_occurrences"]) == new_count
    assert sum(len(r["original_occurrences"]) for r in report["event_rows"]) == report["original_coverage"]["selected_event_occurrence_count"]
    assert sum(len(r["fresh_occurrences"]) for r in report["event_rows"]) == report["fresh_coverage"]["selected_event_occurrence_count"]
    assert report["repeated_reference_groups_not_deduplicated"] is True


def test_bundle_reorder_preserves_actual_packet_local_reference_candidates():
    old = [evidence(run="a"), evidence(run="c", events=("d",))]
    new = list(reversed(old))
    a, p, b, opts = setup(old, new)
    report = refresh.compare(a, p, b, **opts)
    assert report["bundle_state_counts"]["same_original_source_digest"] == 2
    assert report["event_state_counts"]["unique_reference_same_observed_payload"] == 2
    original_ref = p["outcome"]["evidence_refs"][0]
    row = next(r for r in report["original_proposal_citation_rows"] if r["original_ref"] == original_ref)
    assert original_ref.startswith("b1/")
    assert row["fresh_reference_candidates"] == ["b2/" + original_ref.split("/", 1)[1]]
    assert row["automatic_reference_translation_performed"] is False
    # The other selected source has b1 now; the same ordinal is not enough.
    assert report["packet_local_citations_not_interchangeable"] is True


@pytest.mark.parametrize("before,after,changed", [(1, 1.0, True), (1.0, 1.0, False), (0.0, -0.0, True),
                                                   (1.25, 1.2501, True), (1, 2, True)])
def test_canonical_numeric_representation_preserved(before, after, changed):
    a, p, b, opts = setup([evidence(duration=before, window={"i": 1})],
                          [evidence(duration=after, window={"i": 2})])
    report = refresh.compare(a, p, b, **opts)
    row = report["event_rows"][0]
    assert row["unique_payload_field_changes"]["changed_value_fields"] == (["duration_seconds"] if changed else [])


def test_empty_execution_and_coverage_counts_preserved_without_zero_event_packet():
    old = [evidence(), evidence(run="c", events=(), verified=False)]
    fresh = [evidence(title="changed"), evidence(run="d", events=(), limited=True)]
    a, p, b, opts = setup(old, fresh)
    r = refresh.compare(a, p, b, **opts)
    assert r["original_coverage"]["coverage_gap_counts"]["empty_execution"] == 1
    assert r["fresh_coverage"]["coverage_gap_counts"]["empty_execution"] == 1
    assert r["original_coverage"]["selected_run_occurrence_count"] == 2
    assert r["original_coverage"]["selected_event_occurrence_count"] == 1
    assert r["fresh_coverage"]["selected_run_occurrence_count"] == 2


@pytest.mark.parametrize("change", ["original_pin", "fresh_pin", "proposal_pin", "false_confirmation", "invalid_budget", "same_packet", "wrong_original_proposal"])
def test_compare_refuses_stale_or_invalid_basis(change):
    a, p, b, opts = setup()
    if change == "original_pin":
        opts["original_packet_sha256"] = "0"*64
    elif change == "fresh_pin":
        opts["fresh_packet_sha256"] = "0"*64
    elif change == "proposal_pin":
        opts["original_proposal_sha256"] = "0"*64
    elif change == "false_confirmation":
        opts["confirmed"] = False
    elif change == "invalid_budget":
        opts["fresh_max_bytes"] = 1024
    elif change == "same_packet":
        b = a
        opts["fresh_packet_sha256"] = opts["original_packet_sha256"]
    elif change == "wrong_original_proposal":
        p["steps"][0]["evidence_refs"] = ["b1/fabricated"]
        opts["original_proposal_sha256"] = contract._digest(p)
    with pytest.raises(ValueError):
        refresh.compare(a, p, b, **opts)


def test_authoring_uses_fresh_packet_only_for_citations_and_original_evidence_opt_in():
    a, p, b, opts, comparison, authored, review_opts = prepare()
    assert authored["fresh_evidence_is_only_observed_event_citation_source"] is True
    assert authored["original_evidence_json"] is None
    assert authored["original_evidence_utf8_bytes"] == 0
    assert json.loads(authored["fresh_evidence_json"]) == contract.prepare(b)
    assert json.loads(authored["original_proposal_json"]) == p
    assert authored["original_proposal_citation_rows"] == comparison["original_proposal_citation_rows"]
    assert authored["fresh_evidence_utf8_bytes"] == len(authored["fresh_evidence_json"].encode())
    verify_pin(authored, "authoring_sha256")
    with_old = refresh.authoring(a, p, b, expected_comparison_sha256=comparison["comparison_sha256"],
                                  include_original_evidence=True, **opts)
    assert json.loads(with_old["original_evidence_json"]) == contract.prepare(a)
    assert with_old["authoring_sha256"] != authored["authoring_sha256"]
    assert with_old["external_sharing_authorized"] is False
    with pytest.raises(ValueError):
        refresh.authoring(a, p, b, expected_comparison_sha256="0"*64, include_original_evidence=False, **opts)
    with pytest.raises(ValueError):
        refresh.authoring(a, p, b, expected_comparison_sha256=comparison["comparison_sha256"], include_original_evidence=1, **opts)


def test_review_fresh_packet_structural_review_with_same_design():
    a, p, b, opts, comparison, authored, review_opts = prepare()
    candidate = copy.deepcopy(p)
    candidate["packet_sha256"] = opts["fresh_packet_sha256"]
    v, preview = refresh.review_revision(a, p, b, candidate, **review_opts)
    assert v["same_exact_design_fields_with_fresh_citations"] is True
    assert v["changed_non_citation_design_fields"] == []
    assert v["fresh_structural_preview_sha256"] == preview["preview_sha256"]
    assert preview["lineage"]["proposal_sha256"] == v["fresh_proposal_sha256"]
    assert v["review_status"] == "structural_review_only"
    assert v["fresh_citation_rows"][0]["semantic_support_verified"] is False
    assert v["automatic_old_citation_reuse_performed"] is False
    assert v["execution_authorized"] is False
    verify_pin(v, "revision_sha256")


def test_revision_requires_actual_fresh_scoped_refs_not_old_ordinal_labels():
    a, p, b, opts, comparison, authored, review_opts = prepare(
        [evidence(run="a"), evidence(run="c", events=("d",))],
        [evidence(run="c", events=("d",)), evidence(run="a")])
    candidate = copy.deepcopy(p)
    candidate["packet_sha256"] = opts["fresh_packet_sha256"]
    with pytest.raises(ValueError):
        refresh.review_revision(a, p, b, candidate, **review_opts)
    fresh_ref = "b2/" + p["outcome"]["evidence_refs"][0].split("/", 1)[1]
    for section, i, row in refresh.claim_rows(candidate):
        row["evidence_refs"] = [fresh_ref]
    report, _ = refresh.review_revision(a, p, b, candidate, **review_opts)
    assert report["same_exact_design_fields_with_fresh_citations"] is True
    assert report["changed_proposal_fields"] == ["outcome", "steps", "execution_options"]
    assert report["fresh_citation_rows"][0]["fresh_ref"] == fresh_ref
    assert report["fresh_citation_rows"][0]["original_reference_candidates"] == p["outcome"]["evidence_refs"]


def test_revision_preserves_exact_removed_duplicate_requirements_and_citation_changes():
    a, p, b, opts = setup()
    p["questions"] = ["Q", "Q", "Other"]
    p["approval_requirements"] = ["A", "A", "B"]
    opts["original_proposal_sha256"] = contract._digest(p)
    comparison = refresh.compare(a, p, b, **opts)
    authored = refresh.authoring(a, p, b, expected_comparison_sha256=comparison["comparison_sha256"],
                                 include_original_evidence=False, **opts)
    candidate = copy.deepcopy(p)
    candidate["packet_sha256"] = opts["fresh_packet_sha256"]
    candidate["questions"] = ["Q", "New"]
    candidate["approval_requirements"] = ["A", "C"]
    report, _ = refresh.review_revision(a, p, b, candidate, expected_comparison_sha256=comparison["comparison_sha256"],
        expected_authoring_sha256=authored["authoring_sha256"], include_original_evidence=False, **opts)
    assert report["removed_questions"] == ["Q", "Other"]
    assert report["removed_approval_requirements"] == ["A", "B"]
    assert report["added_questions"] == ["New"]
    assert report["added_approval_requirements"] == ["C"]
    assert report["changed_non_citation_design_fields"] == ["questions", "approval_requirements"]
    assert report["policy_preservation_verified"] is False


@pytest.mark.parametrize("change", ["wrong_authoring", "wrong_comparison", "scope_changed", "original_packet", "fabricated_ref", "permission", "missing_questions"])
def test_review_refuses_wrong_returned_proposal_or_replayed_basis(change):
    a, p, b, opts, comparison, authored, review_opts = prepare(fresh=[evidence(truncated=True)])
    candidate = proposal(b)
    if change == "wrong_authoring":
        review_opts["expected_authoring_sha256"] = "0"*64
    elif change == "wrong_comparison":
        review_opts["expected_comparison_sha256"] = "0"*64
    elif change == "scope_changed":
        review_opts["include_original_evidence"] = True
    elif change == "original_packet":
        candidate["packet_sha256"] = opts["original_packet_sha256"]
    elif change == "fabricated_ref":
        candidate["outcome"]["evidence_refs"] = ["fabricated"]
    elif change == "permission":
        candidate["execution_authorized"] = True
    elif change == "missing_questions":
        candidate["questions"] = []
    with pytest.raises(ValueError):
        refresh.review_revision(a, p, b, candidate, **review_opts)


def test_repeatable_order_and_denominator_across_small_selected_populations():
    # Exhaustive three-event selections in distinct old/fresh windows.
    pool = ("b", "c", "d")
    subsets = [x for n in range(1, len(pool)+1) for x in itertools.combinations(pool, n)]
    for left, right in itertools.product(subsets, repeat=2):
        a, p, b, opts = setup([evidence(events=left, window={"window": "old"})],
                              [evidence(events=right, window={"window": "fresh"})])
        result = refresh.compare(a, p, b, **opts)
        assert result == refresh.compare(a, p, b, **opts)
        assert result["event_state_counts"]["only_in_original_selection"] == len(set(left)-set(right))
        assert result["event_state_counts"]["only_in_fresh_selection"] == len(set(right)-set(left))
        assert result["event_state_counts"]["unique_reference_same_observed_payload"] == len(set(left)&set(right))
        assert sum(result["event_state_counts"].values()) == len(set(left)|set(right))
