"""Context-cost eval: the proposal bundle covers its runs completely; sizes are reported."""
from evals.proposal_context_cost import run


def test_bundle_covers_selected_runs_and_reports_sizes():
    report = run(7)
    assert report["model_called"] is False and report["synthetic_only"] is True
    for scenario in report["scenarios"].values():
        assert len(scenario["clusters"]) == 4
        for row in scenario["clusters"]:
            assert row["own_event_coverage"] == 1.0
            assert row["runs_with_steps_listed"] == row["runs_selected"] and row["truncated_runs"] == 0
            # Exceptions are not lost: every run off the common variant reaches the bundle.
            assert row["off_variant_runs"]["proposal_bundle"] == row["off_variant_runs"]["compact_row"]
            sizes = row["bytes"]
            # Recorded, not a target: compact is smaller than raw, the bundle larger (see the eval doc).
            assert sizes["compact"] < sizes["raw_selected"] < sizes["proposal_bundle"]
            assert sizes["proposal_bundle_slim"] < 0.75 * sizes["proposal_bundle"]


def test_slim_bundle_keeps_evidence_contract_and_drops_only_derived_indexes():
    from evals.proposal_context_cost import BUNDLE_RUNS, SCENARIOS, _events
    from server.workflow_evidence import build_workflow_evidence, derive_executions
    from shared.external_ai_proposal import digest, prepare, review

    events, _ = _events(7, **SCENARIOS["clean"])
    ids = [e["execution_id"] for e in derive_executions(events)][:BUNDLE_RUNS]
    full = build_workflow_evidence(execution_ids=ids, _raw_events=events, max_runs=BUNDLE_RUNS)
    slim = build_workflow_evidence(execution_ids=ids, _raw_events=events, max_runs=BUNDLE_RUNS,
                                   omit_derived_indexes=True)
    assert slim["omitted_derived_indexes"] == ["structural_alignment", "timing", "agent_workflow_map"]
    assert not {"structural_alignment", "timing", "agent_workflow_map"} & set(slim)
    for key in ("canonical_evidence", "executions", "provenance", "interpretation_contract", "ai_drafting_guidance"):
        assert slim[key] == full[key], key
    # The external-AI proposal contract accepts it unchanged.
    request = prepare(slim)
    run_id = slim["canonical_evidence"][0]["execution_id"]
    ref = slim["canonical_evidence"][0]["events"][0]["event_ref"]
    sections = {k: [{"kind": "unknown", "text": "Unresolved", "citations": []}] for k in request["required_sections"]}
    sections["goal"] = [{"kind": "observed", "text": "Observed step", "citations": [{"execution_id": run_id, "event_ref": ref}]}]
    result = review(slim, digest(slim), {"format": request["proposal_format"], "evidence_sha256": digest(slim),
                                         "sections": sections})
    assert result["distinct_cited_event_occurrences"] == 1


def test_bounded_family_selection_never_keeps_less_than_the_first_runs():
    report = run(7)
    families = [row for s in report["scenarios"].values() for row in s["family_selection"]["families"]]
    assert families
    for row in families:
        owg, first = row["owg_selection"], row["first_runs"]
        assert owg["step_variants"] >= first["step_variants"]
        assert owg["longest_run_kept"] is True
    # The synthetic data has families whose slowest run is not among the first ones.
    assert any(not row["first_runs"]["longest_run_kept"] for row in families)
