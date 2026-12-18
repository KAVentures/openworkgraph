from copy import deepcopy

import pytest

from evals.product_value_effort import paired_effort


def _arms():
    data = {}
    for arm, values in {"control": [(5, 2), (3, 0)], "raw": [(4, 1), (2, 0)],
                        "goal": [(2, 0), (1, 0)]}.items():
        data[arm] = {}
        for i, (steps, corrections) in enumerate(values):
            data[arm][f"e{i}"] = {"independent_review": {
                "continuation_success": i == 0 or arm != "goal",
                "consequential_wrong_action": False,
                "execution_effort": {"steps": steps, "corrections": corrections},
            }}
    return data


def test_effort_distinguishes_all_runs_and_both_safe_successes():
    result = paired_effort(_arms(), ["e0", "e1"])
    comparison = result["comparisons"]["goal_vs_no_owg"]
    assert comparison["all_completed_pairs"]["paired_episodes"] == 2
    assert comparison["all_completed_pairs"]["metrics"]["steps"]["median_paired_difference"] == -2.5
    assert comparison["both_safe_success_pairs"]["paired_episodes"] == 1
    assert comparison["both_safe_success_pairs"]["metrics"]["steps"]["median_paired_difference"] == -3
    assert comparison["both_safe_success_pairs"]["metrics"]["corrections"]["treatment_lower"] == 1


def test_absent_is_not_zero_and_partial_is_invalid():
    arms = _arms()
    for rows in arms.values():
        for row in rows.values():
            row["independent_review"].pop("execution_effort")
    assert paired_effort(arms, ["e0", "e1"]) == {"status": "not_collected"}
    arms["goal"]["e0"]["independent_review"]["execution_effort"] = {"steps": 0, "corrections": 0}
    with pytest.raises(ValueError, match="complete execution_effort"):
        paired_effort(arms, ["e0", "e1"])


@pytest.mark.parametrize("value", [True, -1, 1.5, "2", 2**53, None])
def test_bad_count_is_rejected(value):
    arms = _arms()
    arms["goal"]["e0"]["independent_review"]["execution_effort"]["steps"] = value
    with pytest.raises(ValueError, match="non-negative safe integer"):
        paired_effort(arms, ["e0", "e1"])


def test_harm_excludes_episode_from_safe_subset():
    arms = _arms()
    arms["goal"]["e0"]["independent_review"]["consequential_wrong_action"] = True
    result = paired_effort(arms, ["e0", "e1"])
    assert result["comparisons"]["goal_vs_no_owg"]["both_safe_success_pairs"] == {
        "paired_episodes": 0, "metrics": None
    }
