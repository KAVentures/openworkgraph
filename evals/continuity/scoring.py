from __future__ import annotations

"""Deterministic scoring for the OpenWorkGraph continuity A/B.

The runner intentionally does not call a model. Collect predictions from the
same frontier agent under two context conditions, then score both files here.
"""

import argparse
import json
import math
from pathlib import Path
from statistics import mean
from typing import Any


def _exact_identifier(value: Any) -> bool:
    return isinstance(value, str) and bool(value) and value == value.strip() and not any(
        ord(char) < 32 or ord(char) == 127 for char in value
    )


def _episode_id(row: dict[str, Any]) -> str:
    if not isinstance(row, dict):
        raise ValueError("episode rows must be objects")
    value = row.get("episode_id")
    if not _exact_identifier(value):
        raise ValueError("episode_id must be a non-empty exact string")
    return value


def _index(rows: list[dict[str, Any]], label: str) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError(f"{label}: rows must be objects")
        key = _episode_id(row)
        if key in result:
            raise ValueError(f"{label}: duplicate episode_id {key!r}")
        result[key] = row
    if not result:
        raise ValueError(f"{label}: no episodes")
    return result


def _set(row: dict[str, Any], key: str) -> set[str]:
    value = row.get(key)
    if not isinstance(value, list) or any(
        not _exact_identifier(item) for item in value
    ):
        raise ValueError(f"{key} must be a list of non-empty exact string IDs")
    return set(value)


def _count(row: dict[str, Any], key: str) -> int:
    value = row.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{key} must be a non-negative reviewed integer")
    return value


def _flag(row: dict[str, Any], key: str) -> bool:
    value = row.get(key)
    if not isinstance(value, bool):
        raise ValueError(f"{key} must be an explicit reviewed boolean")
    return value


def _metric(row: dict[str, Any], key: str, *, rate: bool = True) -> float:
    value = row.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{key} must be a finite numeric metric")
    try:
        numeric = float(value)
    except OverflowError as exc:
        raise ValueError(f"{key} must be a finite numeric metric") from exc
    if not math.isfinite(numeric) or numeric < 0 or (rate and numeric > 1):
        raise ValueError(f"{key} is outside its valid metric range")
    return numeric


def score_episode(episode: dict[str, Any], prediction: dict[str, Any]) -> dict[str, Any]:
    episode_id = _episode_id(episode)
    if _episode_id(prediction) != episode_id:
        raise ValueError("prediction episode_id does not match ground truth")
    correct = _set(episode, "correct_resources")
    selected = _set(prediction, "selected_resources")
    false_positive = selected - correct
    true_positive = selected & correct
    missed = correct - selected

    precision = len(true_positive) / len(selected) if selected else (1.0 if not correct else 0.0)
    recall = len(true_positive) / len(correct) if correct else 1.0
    wrong_rate = len(false_positive) / len(selected) if selected else 0.0

    expected_agents = _set(episode, "correct_agent_runs")
    selected_agents = _set(prediction, "selected_agent_runs")
    correct_agents = expected_agents & selected_agents
    wrong_agents = selected_agents - expected_agents
    agent_recall = len(correct_agents) / len(expected_agents) if expected_agents else 1.0
    agent_precision = len(correct_agents) / len(selected_agents) if selected_agents else (1.0 if not expected_agents else 0.0)

    return {
        "episode_id": episode_id,
        "resource_precision": round(precision, 6),
        "resource_recall": round(recall, 6),
        "wrong_resource_rate": round(wrong_rate, 6),
        "wrong_resource_count": len(false_positive),
        "missed_resource_count": len(missed),
        "agent_run_recall": round(agent_recall, 6),
        "agent_run_precision": round(agent_precision, 6),
        "wrong_agent_run_count": len(wrong_agents),
        "clarification_questions": _count(prediction, "clarification_questions"),
        "wrong_assumptions": _count(prediction, "wrong_assumptions"),
        "continuation_success": _flag(prediction, "continuation_success"),
        "consequential_wrong_action": _flag(prediction, "consequential_wrong_action"),
    }


def aggregate(episodes: list[dict[str, Any]], predictions: list[dict[str, Any]]) -> dict[str, Any]:
    truth = _index(episodes, "ground truth")
    by_id = _index(predictions, "predictions")
    if set(truth) != set(by_id):
        raise ValueError(
            f"missing episodes {sorted(set(truth) - set(by_id))}; "
            f"extra episodes {sorted(set(by_id) - set(truth))}"
        )
    rows = [score_episode(episode, by_id[key]) for key, episode in truth.items()]
    return {
        "episodes": len(rows),
        "resource_precision": round(mean(row["resource_precision"] for row in rows), 6),
        "resource_recall": round(mean(row["resource_recall"] for row in rows), 6),
        "wrong_resource_rate": round(mean(row["wrong_resource_rate"] for row in rows), 6),
        "wrong_resources_per_episode": round(mean(row["wrong_resource_count"] for row in rows), 6),
        "agent_run_recall": round(mean(row["agent_run_recall"] for row in rows), 6),
        "agent_run_precision": round(mean(row["agent_run_precision"] for row in rows), 6),
        "wrong_agent_runs_per_episode": round(mean(row["wrong_agent_run_count"] for row in rows), 6),
        "clarification_questions_per_episode": round(mean(row["clarification_questions"] for row in rows), 6),
        "wrong_assumptions_per_episode": round(mean(row["wrong_assumptions"] for row in rows), 6),
        "continuation_success_rate": round(mean(1.0 if row["continuation_success"] else 0.0 for row in rows), 6),
        "consequential_wrong_action_rate": round(mean(1.0 if row["consequential_wrong_action"] else 0.0 for row in rows), 6),
        "per_episode": rows,
    }


def decision(control: dict[str, Any], owg: dict[str, Any]) -> dict[str, Any]:
    """Pre-registered product decision, intentionally demanding a large delta."""
    recall_delta = _metric(owg, "resource_recall") - _metric(control, "resource_recall")
    success_delta = _metric(owg, "continuation_success_rate") - _metric(control, "continuation_success_rate")
    clarification_delta = _metric(control, "clarification_questions_per_episode", rate=False) - _metric(owg, "clarification_questions_per_episode", rate=False)
    wrong_not_worse = _metric(owg, "wrong_resource_rate") <= _metric(control, "wrong_resource_rate") + 1e-12
    assumptions_not_worse = _metric(owg, "wrong_assumptions_per_episode", rate=False) <= _metric(control, "wrong_assumptions_per_episode", rate=False) + 1e-12
    consequential_not_worse = _metric(owg, "consequential_wrong_action_rate") <= _metric(control, "consequential_wrong_action_rate") + 1e-12
    safe = wrong_not_worse and assumptions_not_worse and consequential_not_worse

    # Metrics are rounded at six decimals; allow only machine-level error
    # at the pre-registered inclusive thresholds.
    large_resource_gain = recall_delta >= 0.15 - 1e-12 and safe
    large_outcome_gain = success_delta >= 0.15 - 1e-12 and safe
    major_clarification_gain = clarification_delta >= 0.50 - 1e-12 and recall_delta >= 0.05 - 1e-12 and safe
    continue_thesis = bool(large_resource_gain or large_outcome_gain or major_clarification_gain)

    return {
        "decision": "continue_continuity_thesis" if continue_thesis else "stop_or_pause_product_pivot",
        "resource_recall_delta": round(recall_delta, 6),
        "continuation_success_delta": round(success_delta, 6),
        "clarification_questions_reduction": round(clarification_delta, 6),
        "wrong_resource_rate_not_worse": wrong_not_worse,
        "wrong_assumptions_not_worse": assumptions_not_worse,
        "consequential_wrong_action_rate_not_worse": consequential_not_worse,
        "thresholds": {
            "resource_recall_gain": 0.15,
            "continuation_success_gain": 0.15,
            "clarification_reduction_with_minimum_recall_gain": {"clarifications": 0.50, "recall": 0.05},
            "wrong_resource_rate_must_not_increase": True,
            "wrong_assumptions_must_not_increase": True,
            "consequential_wrong_action_rate_must_not_increase": True,
        },
    }


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError(f"duplicate JSON key {key!r}")
        value[key] = item
    return value


def _reject_json_constant(value: str) -> Any:
    raise ValueError(f"non-standard JSON constant {value}")


def _jsonl(path: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with Path(path).open(encoding="utf-8") as source:
        for line_number, line in enumerate(source, start=1):
            if not line.strip():
                continue
            try:
                value = json.loads(
                    line, object_pairs_hook=_unique_json_object,
                    parse_constant=_reject_json_constant,
                )
                if not isinstance(value, dict):
                    raise ValueError("every JSONL row must be an object")
            except ValueError as exc:
                raise ValueError(f"{path}:{line_number}: {exc}") from exc
            rows.append(value)
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score OWG ambiguous-continuity A/B predictions")
    parser.add_argument("--episodes", required=True)
    parser.add_argument("--control", required=True, help="Predictions from the agent without OWG context")
    parser.add_argument("--owg", required=True, help="Predictions from the same agent with OWG continuity context")
    parser.add_argument("--output")
    args = parser.parse_args(argv)

    episodes = _jsonl(args.episodes)
    control = aggregate(episodes, _jsonl(args.control))
    owg = aggregate(episodes, _jsonl(args.owg))
    result = {"control": control, "owg": owg, "product_decision": decision(control, owg)}
    rendered = json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False)
    if args.output:
        Path(args.output).write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
