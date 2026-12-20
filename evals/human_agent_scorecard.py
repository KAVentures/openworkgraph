"""Offline human baseline versus agent scorecard over explicitly reviewed paired cases.

No evidence extraction, model calls, verification of reviewer identity, or
deployment decisions. Missing slots remain enrolled and missing metrics are
never zero. All report fields are aggregate; no input identifiers are echoed.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
from statistics import median
from typing import Any

ARMS = ("human", "agent")
METRICS = ("elapsed_ms", "errors", "handoffs")
OUTCOMES = ("success", "failure", "unknown")
MAX_CASES = 1000
MAX_INPUT_BYTES = 2 * 1024 * 1024
_HASH = re.compile(r"[0-9a-f]{64}")
_ENROLLMENT_FIELDS = {"case_ref", "starting_state_sha256", "outcome_definition_sha256"}
_RUN_FIELDS = {"case_ref", "arm", "run_ref", "starting_state_sha256",
               "outcome_definition_sha256", "measurement_definition_sha256",
               "reviewer_ref", "executor_ref", "review_evidence_sha256",
               "outcome", "consequential_error", "measurements"}


def _hash(value: Any) -> bool:
    return type(value) is str and _HASH.fullmatch(value) is not None


def _object(value: Any, keys: set[str]) -> bool:
    return isinstance(value, dict) and set(value) == keys


def _valid_measurement(value: Any) -> bool:
    return value is None or (type(value) is int and 0 <= value <= 2**53 - 1)


def _summary(values: list[int]) -> dict:
    return {"known": len(values), "median": median(values) if values else None}


def _safe(row: dict | None) -> bool:
    return bool(row and row["outcome"] == "success" and row["consequential_error"] is False)


def scorecard(packet: Any) -> dict:
    if not _object(packet, {"format", "measurement_definition_sha256", "enrolled_cases", "reviewed_runs"}):
        raise ValueError("invalid paired scorecard packet")
    if packet["format"] != "owg.human-agent-baseline.v1" or not _hash(packet["measurement_definition_sha256"]):
        raise ValueError("invalid format or common measurement definition")
    cases, runs = packet["enrolled_cases"], packet["reviewed_runs"]
    if not isinstance(cases, list) or not 1 <= len(cases) <= MAX_CASES:
        raise ValueError("invalid enrolled case population")
    if not isinstance(runs, list) or len(runs) > 2 * len(cases):
        raise ValueError("invalid run population")
    enrolled = {}
    content_keys = set()
    for case in cases:
        if not _object(case, _ENROLLMENT_FIELDS) or not all(_hash(v) for v in case.values()):
            raise ValueError("invalid case enrollment")
        key = case["case_ref"]
        fingerprint = (case["starting_state_sha256"], case["outcome_definition_sha256"])
        if key in enrolled or fingerprint in content_keys:
            raise ValueError("duplicate enrolled case or frozen case content")
        enrolled[key] = case
        content_keys.add(fingerprint)
    indexed: dict[tuple[str, str], dict] = {}
    run_refs = set()
    for row in runs:
        if not _object(row, _RUN_FIELDS):
            raise ValueError("invalid reviewed run")
        if not all(_hash(row[k]) for k in _RUN_FIELDS - {"arm", "outcome", "consequential_error", "measurements"}):
            raise ValueError("invalid run or review references")
        if row["arm"] not in ARMS or row["case_ref"] not in enrolled:
            raise ValueError("unexpected run arm or unenrolled case")
        case = enrolled[row["case_ref"]]
        slot = (row["case_ref"], row["arm"])
        if slot in indexed or row["run_ref"] in run_refs:
            raise ValueError("duplicate slot or reused run reference")
        if (row["starting_state_sha256"] != case["starting_state_sha256"]
                or row["outcome_definition_sha256"] != case["outcome_definition_sha256"]
                or row["measurement_definition_sha256"] != packet["measurement_definition_sha256"]):
            raise ValueError("paired state, outcome or measurement definition mismatch")
        if row["reviewer_ref"] == row["executor_ref"]:
            raise ValueError("reviewer must be distinct from declared executor")
        if row["outcome"] not in OUTCOMES or (row["consequential_error"] is not None
                and type(row["consequential_error"]) is not bool):
            raise ValueError("invalid reviewed outcome")
        measurements = row["measurements"]
        if not _object(measurements, set(METRICS)) or not all(_valid_measurement(v) for v in measurements.values()):
            raise ValueError("invalid or incomplete measurement fields")
        indexed[slot] = row
        run_refs.add(row["run_ref"])
    population = len(enrolled)
    summary = {}
    for arm in ARMS:
        rows = [indexed.get((case, arm)) for case in enrolled]
        present = [r for r in rows if r is not None]
        outcome = Counter(r["outcome"] for r in present)
        summary[arm] = {
            "enrolled": population,
            "reviewed_runs": len(present),
            "missing_runs": population - len(present),
            "outcomes": {k: outcome[k] for k in OUTCOMES},
            "consequential_errors": sum(r["consequential_error"] is True for r in present),
            "consequential_error_unknown": population - sum(r["consequential_error"] is not None for r in present),
            "reviewed_safe_successes": sum(_safe(r) for r in rows),
            "measurements": {m: _summary([r["measurements"][m] for r in present
                                         if r["measurements"][m] is not None]) for m in METRICS},
        }
    pairs = [(indexed.get((case, "human")), indexed.get((case, "agent"))) for case in enrolled]
    complete = [(h, a) for h, a in pairs if h is not None and a is not None]
    safe = [(h, a) for h, a in complete if _safe(h) and _safe(a)]

    def compare(selected: list[tuple[dict, dict]]) -> dict:
        metrics = {}
        for m in METRICS:
            values = [(h["measurements"][m], a["measurements"][m]) for h, a in selected
                      if h["measurements"][m] is not None and a["measurements"][m] is not None]
            deltas = [a - h for h, a in values]
            metrics[m] = {
                "known_pairs": len(values),
                "unknown_pairs": len(selected) - len(values),
                "human_median": median([h for h, _ in values]) if values else None,
                "agent_median": median([a for _, a in values]) if values else None,
                "median_agent_minus_human": median(deltas) if deltas else None,
                "agent_lower": sum(d < 0 for d in deltas),
                "equal": sum(d == 0 for d in deltas),
                "agent_higher": sum(d > 0 for d in deltas),
            }
        return {"pairs": len(selected), "metrics": metrics}

    return {
        "format": "owg.human-agent-scorecard.v1",
        "status": "descriptive_reviewed_records_only",
        "enrolled_cases": population,
        "arms": summary,
        "complete_pairs": len(complete),
        "missing_pair_slots": population - len(complete),
        "human_safe_agent_not_safe_or_unknown": sum(_safe(h) and not _safe(a) for h, a in pairs),
        "agent_safe_human_not_safe_or_unknown": sum(_safe(a) and not _safe(h) for h, a in pairs),
        "all_reviewed_pairs": compare(complete),
        "both_reviewed_safe_success_pairs": compare(safe),
        "deployment_authorized": False,
        "limitations": [
            "Review identities, frozen case hashes and outcome evidence are supplied declarations, not independently authenticated.",
            "Observed completion and agent-reported success are not sufficient for a reviewed business success.",
            "Use identical elapsed-time, error and handoff definitions and independently verified outcomes in both arms.",
            "Missing runs and unknown measurements are not zero; effort in a failed run may be artificially low.",
            "Both-safe-success comparisons select on outcome and are descriptive, not causal.",
            "Not an employee ranking, labor-cost estimate or deployment authorization.",
        ],
    }


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Review a local paired human/agent scorecard")
    parser.add_argument("--packet", type=Path, required=True)
    args = parser.parse_args()
    try:
        with args.packet.open("rb") as source:
            raw = source.read(MAX_INPUT_BYTES + 1)
        if len(raw) > MAX_INPUT_BYTES:
            raise ValueError("packet exceeds input size limit")
        result = scorecard(json.loads(raw, object_pairs_hook=_unique_pairs))
    except (OSError, ValueError, RecursionError, UnicodeError):
        parser.exit(2, "Invalid or unreadable scorecard packet; no report produced.\n")
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
