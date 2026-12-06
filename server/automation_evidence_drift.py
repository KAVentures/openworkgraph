"""Evidence drift for an idea reviewed from an AI proposal (#1663, P1 drift detection).

At review time only a fingerprint of the pinned evidence is kept: the family keys of its runs,
per distinct step sequence a digest and the hashed set of its steps, and the end of the latest
run. A drift check later derives runs from local evidence observed after that point. A run is
related when it has a reviewed family key or shares most of its steps with a reviewed step
sequence (family keys follow exact structure, so a changed sequence gets a new key); related
runs whose step sequence the review never saw are reported as new step sequences.

Drift is a prompt to re-review, never a policy change: nothing is re-approved, rewritten or
invalidated here, and an empty result does not prove the process is unchanged.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

MAX_IDS = 20
SOURCE_EVENT_LIMIT = 25_000
MIN_STEP_OVERLAP = 0.6  # Jaccard overlap of step sets that makes a later run related


def _step_tokens(steps: Any) -> list[str]:
    return sorted({hashlib.sha256(str(step).encode()).hexdigest()[:16] for step in steps or []})


def _overlap(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def _variant_digest(steps: Any) -> str:
    return hashlib.sha256(json.dumps([str(step) for step in steps or []]).encode()).hexdigest()


def fingerprint(bundle: dict[str, Any]) -> dict[str, Any] | None:
    """Content-free fingerprint of the runs in a pinned evidence export; None without runs."""
    runs = [run for run in bundle.get("executions") or [] if isinstance(run, dict)]
    families = sorted({str(run.get("family_key") or "").strip().lower() for run in runs} - {""})
    ends = sorted(str(run["ended_at"]) for run in runs if run.get("ended_at"))
    if not families or not ends:
        return None
    variants = {_variant_digest(run["steps"]): _step_tokens(run["steps"]) for run in runs if run.get("steps")}
    return {"family_keys": families[:50],
            "step_variant_sha256": sorted(variants),
            "step_variant_tokens": [variants[key] for key in sorted(variants)][:50],
            "latest_run_ended_at": ends[-1], "run_count": len(runs)}


def _ts(value: Any) -> float | None:
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return parsed.timestamp() if parsed.tzinfo else None


def drift(pinned: dict[str, Any], *, _raw_events: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Related runs observed after the pinned evidence, and their step sequences the review never saw."""
    return drift_many({"_": pinned}, _raw_events=_raw_events)["_"]


def drift_many(pinned_by_id: dict[str, dict[str, Any]], *,
               _raw_events: list[dict[str, Any]] | None = None) -> dict[str, dict[str, Any]]:
    """Drift for several fingerprints from one load and one derivation of local evidence.

    Evidence is read once from the earliest fingerprint's latest run onward, so each idea sees
    the same source rows; each still only counts runs that started after its own latest run.
    """
    from .workflow_evidence import _load, derive_executions
    if not pinned_by_id:
        return {}
    checked_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    valid = {key: p for key, p in pinned_by_id.items() if _ts(p.get("latest_run_ended_at")) is not None}
    results = {key: _uncheckable(p, checked_at) for key, p in pinned_by_id.items() if key not in valid}
    if not valid:
        return results
    since = min((str(p["latest_run_ended_at"]) for p in valid.values()), key=lambda v: _ts(v))
    raw = _load(limit=SOURCE_EVENT_LIMIT, since=since, until=None) if _raw_events is None else _raw_events
    executions = derive_executions(raw)
    results.update({key: _compare(pinned, executions, len(raw), checked_at) for key, pinned in valid.items()})
    return results


def _uncheckable(pinned: dict[str, Any], checked_at: str) -> dict[str, Any]:
    """A fingerprint without a timezone-aware end time cannot bound later evidence; say so, never count."""
    return {"format": "openworkgraph.evidence-drift.v1", "checked_at": checked_at,
            "observed_after": str(pinned.get("latest_run_ended_at") or ""), "checkable": False,
            "unknowns": ["the reviewed evidence has no timezone-aware end time, so later runs cannot be told apart"],
            "related_runs": None, "minimum_step_overlap": MIN_STEP_OVERLAP,
            "runs_with_new_step_sequence": None, "new_step_sequence_count": None,
            "new_step_sequence_execution_ids": [], "source_event_rows_considered": 0,
            "source_limit_reached": False, "relatedness_is_derived": True,
            "no_drift_proves_unchanged_process": False, "review_changed": False, "policy_changed": False}


def _compare(pinned: dict[str, Any], executions: list[dict[str, Any]], rows: int, checked_at: str) -> dict[str, Any]:
    since = str(pinned["latest_run_ended_at"])
    cutoff = _ts(since)
    families, known = set(pinned["family_keys"]), set(pinned["step_variant_sha256"])
    reviewed = [set(tokens) for tokens in pinned.get("step_variant_tokens") or []]

    def related(run: dict[str, Any]) -> bool:
        if str(run.get("family_key") or "").lower() in families:
            return True
        tokens = set(_step_tokens(run.get("steps")))
        return any(_overlap(tokens, other) >= MIN_STEP_OVERLAP for other in reviewed)

    later = [run for run in executions
             if (_ts(run.get("started_at")) or 0) > cutoff and related(run)]
    novel = [run for run in later if run.get("steps") and _variant_digest(run["steps"]) not in known]
    return {
        "format": "openworkgraph.evidence-drift.v1",
        "checked_at": checked_at,
        "observed_after": since,
        "checkable": True,
        "related_runs": len(later),
        "minimum_step_overlap": MIN_STEP_OVERLAP,
        "runs_with_new_step_sequence": len(novel),
        "new_step_sequence_count": len({_variant_digest(run["steps"]) for run in novel}),
        "new_step_sequence_execution_ids": sorted(str(run.get("execution_id")) for run in novel)[:MAX_IDS],
        "source_event_rows_considered": rows,
        "source_limit_reached": rows >= SOURCE_EVENT_LIMIT,
        "relatedness_is_derived": True,
        "no_drift_proves_unchanged_process": False,
        "review_changed": False,
        "policy_changed": False,
    }
