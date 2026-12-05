"""Regression floor for repeated-workflow discovery on planted synthetic workflows."""
from evals.repeated_workflow_discovery import run


def test_planted_workflows_are_recovered_and_ranked_first():
    report = run(7)
    for name, scenario in report["scenarios"].items():
        if name == "interleaved":
            continue  # measured, not a floor: see test below and the eval doc
        for mode in ("default", "navigation_ranked"):
            result = scenario[mode]
            assert result["recall"] == 1.0, (name, mode, result)
            assert result["clean_executions_flagged"] == 0, (name, mode, result)
            assert result["fragment_flags_naming_another_workflow"] == 0, (name, mode, result)
            assert result["precision_at_planted_count"] >= 0.75, (name, mode, result)
    clean = report["scenarios"]["clean"]["default"]
    assert clean["precision"] == 1.0 and clean["clusters_per_recovered_workflow"] == 1.0
    assert report["synthetic_only"] is True


def test_interleaved_cases_are_measured_not_hidden():
    scenario = run(7)["scenarios"]["interleaved"]
    assert scenario["interleaved_sessions"] > 0
    for mode in ("default", "navigation_ranked"):
        result = scenario[mode]
        # Absorption and mixed clusters must be reported so a regression in either
        # direction is visible; the current values are recorded in the eval doc.
        assert {"interleaved_clusters", "interleaved_executions_absorbed"} <= set(result)
        assert result["interleaved_executions_absorbed"] <= scenario["interleaved_sessions"]
    for seed in (1, 2, 3, 7):
        result = run(seed)["scenarios"]["interleaved"]["default"]
        assert result["clean_executions_flagged"] == 0
        assert result["interleaved_absorbed_and_flagged"] >= 2


def test_break_fragments_are_sometimes_flagged_never_misattributed():
    flagged = 0
    for seed in (1, 2, 3, 7):
        report = run(seed)
        for name, scenario in report["scenarios"].items():
            result = scenario["default"]
            assert result["fragment_flags_naming_another_workflow"] == 0, (seed, name)
        flagged += report["scenarios"]["breaks"]["default"]["fragments_flagged_with_correct_parent"]
    assert flagged >= 8
