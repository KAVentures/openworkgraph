"""Optional paired effort metrics for independently reviewed product-value runs.

Absent metrics are not zero. Mixed or incomplete collection is rejected; the
existing success/safety decision remains authoritative. Never claim that fewer
steps on a failed task are an improvement.
"""
from __future__ import annotations

from statistics import median
from typing import Any

FIELDS = ("steps", "corrections")


def paired_effort(arms: dict[str, dict[str, dict[str, Any]]],
                  episode_ids: list[str]) -> dict[str, Any]:
    reviews = {arm: [runs[episode]["independent_review"] for episode in episode_ids]
               for arm, runs in arms.items()}
    if not any("execution_effort" in r for rows in reviews.values() for r in rows):
        return {"status": "not_collected"}
    for arm, rows in reviews.items():
        for episode, review in zip(episode_ids, rows):
            value = review.get("execution_effort")
            if not isinstance(value, dict) or set(value) != set(FIELDS):
                raise ValueError(f"{arm}/{episode}: complete execution_effort required for all arms")
            for key in FIELDS:
                count = value[key]
                if type(count) is not int or not 0 <= count <= 2**53 - 1:
                    raise ValueError(f"{arm}/{episode}: execution_effort {key} must be a non-negative safe integer")

    def summarize(baseline: list[dict], treatment: list[dict], positions: list[int]) -> dict:
        if not positions:
            return {"paired_episodes": 0, "metrics": None}
        result = {}
        for key in FIELDS:
            b = [baseline[i]["execution_effort"][key] for i in positions]
            t = [treatment[i]["execution_effort"][key] for i in positions]
            delta = [y - x for x, y in zip(b, t)]
            result[key] = {
                "baseline_median": median(b), "treatment_median": median(t),
                "median_paired_difference": median(delta),
                "treatment_lower": sum(d < 0 for d in delta),
                "equal": sum(d == 0 for d in delta),
                "treatment_higher": sum(d > 0 for d in delta),
            }
        return {"paired_episodes": len(positions), "metrics": result}

    comparisons = {}
    for baseline, treatment in (("control", "goal"), ("control", "raw"), ("raw", "goal")):
        b, t = reviews[baseline], reviews[treatment]
        positions = list(range(len(episode_ids)))
        both_safe_success = [i for i in positions
                             if all(row["continuation_success"] and not row["consequential_wrong_action"]
                                    for row in (b[i], t[i]))]
        label = f"{treatment}_vs_{'no_owg' if baseline == 'control' else baseline}"
        comparisons[label] = {
            "all_completed_pairs": summarize(b, t, positions),
            "both_safe_success_pairs": summarize(b, t, both_safe_success),
        }
    return {
        "status": "reviewed_effort_comparison",
        "comparisons": comparisons,
        "limitations": [
            "Counts must use the same pre-registered definitions and independent review in every arm.",
            "All-pair effort can be lower because an agent stopped or failed.",
            "The both-safe-success subset is descriptive and selected on outcomes; not a causal estimate.",
            "This scorer does not independently verify execution traces or call models.",
        ],
    }
