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
            sizes = row["bytes"]
            # Recorded, not a target: compact is smaller than raw, the bundle larger (see the eval doc).
            assert sizes["compact"] < sizes["raw_selected"] < sizes["proposal_bundle"]
