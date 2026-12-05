"""Regression floor for repeated-workflow discovery on planted synthetic workflows."""
from evals.repeated_workflow_discovery import run


def test_planted_workflows_are_recovered_and_ranked_first():
    report = run(7)
    for name, scenario in report["scenarios"].items():
        for mode in ("default", "navigation_ranked"):
            result = scenario[mode]
            assert result["recall"] == 1.0, (name, mode, result)
            assert result["precision_at_planted_count"] >= 0.75, (name, mode, result)
    clean = report["scenarios"]["clean"]["default"]
    assert clean["precision"] == 1.0 and clean["clusters_per_recovered_workflow"] == 1.0
    assert report["synthetic_only"] is True
