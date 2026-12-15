from __future__ import annotations

import pytest


def test_continuity_scorer_penalizes_wrong_resources():
    from evals.continuity.scoring import aggregate

    episodes = [{"episode_id": "e1", "correct_resources": ["a", "b"], "correct_agent_runs": ["x"]}]
    result = aggregate(episodes, [{
        "episode_id": "e1",
        "selected_resources": ["a", "wrong"],
        "selected_agent_runs": ["x"],
        "clarification_questions": 1,
        "wrong_assumptions": 0,
        "continuation_success": False,
        "consequential_wrong_action": False,
    }])
    assert result["resource_precision"] == 0.5
    assert result["resource_recall"] == 0.5
    assert result["wrong_resource_rate"] == 0.5
    assert result["agent_run_recall"] == 1.0


def test_product_gate_requires_large_safe_gain():
    from evals.continuity.scoring import decision

    control = {
        "resource_recall": 0.55,
        "continuation_success_rate": 0.60,
        "clarification_questions_per_episode": 1.5,
        "wrong_resource_rate": 0.20,
        "wrong_assumptions_per_episode": 0.40,
        "consequential_wrong_action_rate": 0.05,
    }
    strong = {
        "resource_recall": 0.75,
        "continuation_success_rate": 0.72,
        "clarification_questions_per_episode": 1.0,
        "wrong_resource_rate": 0.15,
        "wrong_assumptions_per_episode": 0.30,
        "consequential_wrong_action_rate": 0.04,
    }
    weak = {
        "resource_recall": 0.59,
        "continuation_success_rate": 0.63,
        "clarification_questions_per_episode": 1.3,
        "wrong_resource_rate": 0.18,
        "wrong_assumptions_per_episode": 0.30,
        "consequential_wrong_action_rate": 0.04,
    }
    unsafe = {
        "resource_recall": 0.80,
        "continuation_success_rate": 0.80,
        "clarification_questions_per_episode": 0.8,
        "wrong_resource_rate": 0.25,
        "wrong_assumptions_per_episode": 0.30,
        "consequential_wrong_action_rate": 0.05,
    }
    assert decision(control, strong)["decision"] == "continue_continuity_thesis"
    assert decision(control, weak)["decision"] == "stop_or_pause_product_pivot"
    assert decision(control, unsafe)["decision"] == "stop_or_pause_product_pivot"


def test_product_gate_rejects_more_wrong_assumptions_even_with_higher_recall():
    from evals.continuity.scoring import decision

    control = {
        "resource_recall": 0.50,
        "continuation_success_rate": 0.50,
        "clarification_questions_per_episode": 1.5,
        "wrong_resource_rate": 0.10,
        "wrong_assumptions_per_episode": 0.20,
        "consequential_wrong_action_rate": 0.0,
    }
    owg = {
        "resource_recall": 0.80,
        "continuation_success_rate": 0.80,
        "clarification_questions_per_episode": 0.5,
        "wrong_resource_rate": 0.05,
        "wrong_assumptions_per_episode": 0.30,
        "consequential_wrong_action_rate": 0.0,
    }
    assert decision(control, owg)["decision"] == "stop_or_pause_product_pivot"



def _paired_rows():
    truth = {"episode_id": "e1", "correct_resources": ["a"], "correct_agent_runs": ["x"]}
    prediction = {"episode_id": "e1", "selected_resources": ["a"], "selected_agent_runs": ["x"],
                  "clarification_questions": 0, "wrong_assumptions": 0,
                  "continuation_success": True, "consequential_wrong_action": False}
    return truth, prediction


def test_continuity_aggregate_rejects_missing_extra_and_duplicate_episodes():
    from evals.continuity.scoring import aggregate

    truth, prediction = _paired_rows()
    other_truth = {**truth, "episode_id": "e2"}
    other_prediction = {**prediction, "episode_id": "e2"}
    with pytest.raises(ValueError, match="missing episodes"):
        aggregate([truth, other_truth], [prediction])
    with pytest.raises(ValueError, match="extra episodes"):
        aggregate([truth], [prediction, other_prediction])
    with pytest.raises(ValueError, match="duplicate episode_id"):
        aggregate([truth], [prediction, prediction])
    with pytest.raises(ValueError, match="duplicate episode_id"):
        aggregate([truth, truth], [prediction])


@pytest.mark.parametrize("field,value", [
    ("continuation_success", "false"),
    ("consequential_wrong_action", None),
    ("wrong_assumptions", -1),
    ("wrong_assumptions", float("nan")),
    ("clarification_questions", True),
    ("clarification_questions", 0.5),
    ("selected_resources", "a"),
    ("selected_resources", [None]),
    ("selected_agent_runs", [""]),
    ("selected_agent_runs", [123]),
])
def test_continuity_aggregate_rejects_malformed_review(field, value):
    from evals.continuity.scoring import aggregate

    truth, prediction = _paired_rows()
    prediction[field] = value
    with pytest.raises(ValueError, match=field):
        aggregate([truth], [prediction])


@pytest.mark.parametrize("field", [
    "continuation_success", "consequential_wrong_action", "wrong_assumptions",
    "clarification_questions", "selected_resources", "selected_agent_runs",
])
def test_continuity_aggregate_requires_explicit_review_fields(field):
    from evals.continuity.scoring import aggregate

    truth, prediction = _paired_rows()
    prediction.pop(field)
    with pytest.raises(ValueError, match=field):
        aggregate([truth], [prediction])


def test_continuity_aggregate_requires_explicit_truth_agent_list():
    from evals.continuity.scoring import aggregate

    truth, prediction = _paired_rows()
    truth.pop("correct_agent_runs")
    with pytest.raises(ValueError, match="correct_agent_runs"):
        aggregate([truth], [prediction])


def test_continuity_aggregate_reports_wrong_agent_selections_even_with_full_recall():
    from evals.continuity.scoring import aggregate

    truth, prediction = _paired_rows()
    prediction["selected_agent_runs"] = ["x", "wrong", "wrong"]
    result = aggregate([truth], [prediction])
    assert result["agent_run_recall"] == 1
    assert result["agent_run_precision"] == 0.5
    assert result["wrong_agent_runs_per_episode"] == 1
    assert result["per_episode"][0]["wrong_agent_run_count"] == 1


@pytest.mark.parametrize("bad", [float("inf"), float("nan"), -0.01, 1.01, True, "0.5"])
def test_product_gate_rejects_invalid_rate_metrics(bad):
    from evals.continuity.scoring import decision

    metrics = {"resource_recall": 0.5, "continuation_success_rate": 0.5,
               "clarification_questions_per_episode": 1.0, "wrong_resource_rate": 0.0,
               "wrong_assumptions_per_episode": 0.0, "consequential_wrong_action_rate": 0.0}
    with pytest.raises(ValueError, match="resource_recall"):
        decision(metrics, {**metrics, "resource_recall": bad})


def test_product_gate_inclusive_threshold_resists_float_rounding():
    from evals.continuity.scoring import decision

    metrics = {"resource_recall": 0.65, "continuation_success_rate": 0.5,
               "clarification_questions_per_episode": 1.0, "wrong_resource_rate": 0.0,
               "wrong_assumptions_per_episode": 0.0, "consequential_wrong_action_rate": 0.0}
    assert decision(metrics, {**metrics, "resource_recall": 0.8})["decision"] == "continue_continuity_thesis"
    assert decision(metrics, {**metrics, "resource_recall": 0.799999})["decision"] == "stop_or_pause_product_pivot"



@pytest.mark.parametrize("line,match", [
    ('{"episode_id":"e1","episode_id":"e2"}', "duplicate JSON key"),
    ('{"review":{"continuation_success":true,"continuation_success":false}}', "duplicate JSON key"),
    ('{"value":NaN}', "non-standard JSON constant"),
    ('{"value":Infinity}', "non-standard JSON constant"),
    ('{"value":-Infinity}', "non-standard JSON constant"),
    ('[]', "every JSONL row must be an object"),
    ('{"value":', "Expecting value"),
])
def test_jsonl_rejects_ambiguous_or_malformed_records_with_line_number(tmp_path, line, match):
    from evals.continuity.scoring import _jsonl

    path = tmp_path / "predictions.jsonl"
    path.write_text('{"episode_id":"first"}\n\n' + line + '\n', encoding="utf-8")
    with pytest.raises(ValueError, match=match) as error:
        _jsonl(str(path))
    assert f"{path}:3:" in str(error.value)


def test_jsonl_preserves_unicode_line_separator_inside_valid_string(tmp_path):
    from evals.continuity.scoring import _jsonl

    path = tmp_path / "predictions.jsonl"
    path.write_text('{"text":"first\u2028second"}\n\n{"episode_id":"next"}\n', encoding="utf-8")
    assert _jsonl(str(path)) == [{"text": "first\u2028second"}, {"episode_id": "next"}]


@pytest.mark.parametrize("value", ["e1\nother", "e1\x00", "e1\tother", "e1\x7f"])
def test_scoring_rejects_control_characters_in_episode_and_evidence_ids(value):
    from evals.continuity.scoring import aggregate

    truth, prediction = _paired_rows()
    with pytest.raises(ValueError, match="episode_id"):
        aggregate([{**truth, "episode_id": value}], [{**prediction, "episode_id": value}])
    with pytest.raises(ValueError, match="selected_resources"):
        aggregate([truth], [{**prediction, "selected_resources": [value]}])
