"""Context size and coverage of the external-AI proposal bundle vs raw retrieval (#1663).

For each planted workflow found by discovery, compares what an external AI would
receive under three retrieval styles on the same synthetic data:

* ``compact``: the ``find_repeated_workflows`` candidate row only;
* ``proposal_bundle``: the existing evidence export for up to 12 runs plus the
  proposal request (what the proposal contract sends);
* ``raw_selected``: every raw event of the sessions those runs came from;
* ``raw_all``: every raw event in the window (unrestricted retrieval).

Coverage is the share of the selected runs' own events that appear in the bundle,
and whether every run's observed steps are listed. Size is UTF-8 JSON bytes; tokens
are estimated as bytes / 4. ``family_selection`` compares bounded family retrieval
(one run per step variant, then the longest run) with taking the first runs. Synthetic data only; no model is called, so this
measures what context is available, not answer quality.

Run with: python -m evals.proposal_context_cost [seed]
"""
from __future__ import annotations

import json
import sys
from typing import Any

from evals.repeated_workflow_discovery import SCENARIOS, _events
from unittest import mock

from mcp_server import compact
from server.workflow_evidence import (_run_seconds, _step_variant, _variant_covering, build_workflow_evidence,
                                     derive_executions, list_workflow_evidence_candidates)
from shared.external_ai_proposal import prepare

BUNDLE_RUNS = 12


def _bytes(value: Any) -> int:
    return len(json.dumps(value, sort_keys=True, default=str).encode())


def measure(events: list[dict[str, Any]], clusters: int) -> dict[str, Any]:
    executions = {e["execution_id"]: e for e in derive_executions(events)}
    # Run the real local MCP tool, answering its one data request from these events
    # with the same parameters it sends to the local service.
    def families(path, params):
        assert path == "/v1/workflow-evidence/families"
        return list_workflow_evidence_candidates(_raw_events=events, **params)
    # Audit and access-check hooks need a running local service; the tests stub them the same way.
    with mock.patch.object(compact.secure_runtime, "secure_get", families), \
            mock.patch.object(compact.core, "_begin", lambda _name: None), \
            mock.patch.object(compact.core, "_finish", lambda _name, value: value):
        tool = compact.find_repeated_workflows()
    compact_rows = tool["candidate_clusters"]
    found = families("/v1/workflow-evidence/families", {"limit": 100, "min_runs": 2, "min_cluster_quality": 0.0,
                                                         "rank_by_navigation": True, "source_event_limit": 25_000})
    raw_all = _bytes(events)
    rows = []
    by_id = {row["candidate_cluster_id"]: row for row in found["candidate_clusters"]}
    for compact_row in compact_rows[:clusters]:
        cluster = by_id[compact_row["candidate_cluster_id"]]
        selected = list(cluster["execution_ids"])[:BUNDLE_RUNS]
        bundle = build_workflow_evidence(execution_ids=selected, _raw_events=events, max_runs=BUNDLE_RUNS)
        request = prepare(bundle)
        slim = build_workflow_evidence(execution_ids=selected, _raw_events=events, max_runs=BUNDLE_RUNS,
                                       omit_derived_indexes=True)
        sessions = {s for e in selected for s in executions[e].get("_session_ids") or []}
        raw_selected = [ev for ev in events if ev.get("session_id") in sessions]
        # A run's own events: raw events of its session inside its time window.
        own = {ev["event_id"] for e in selected for ev in raw_selected
               if ev.get("session_id") in (executions[e].get("_session_ids") or [])
               and executions[e]["started_at"] <= ev["observed_at"] <= executions[e]["ended_at"]}
        sent = {row.get("event_id") for item in bundle.get("canonical_evidence") or [] for row in item.get("events") or []}
        listed = {row["execution_id"]: row.get("steps") for row in bundle["executions"]}
        # Exceptions: selected runs whose step sequence differs from the most common one in the
        # bundle, against the compact row's own count of runs off the most common variant.
        paths = [json.dumps(listed.get(e), sort_keys=True, default=str) for e in selected]
        common = max(set(paths), key=paths.count) if paths else None
        off_in_bundle = sum(1 for p in paths if p != common)
        rows.append({
            "runs_selected": len(selected),
            "bytes": {"compact": _bytes(compact_row), "proposal_bundle": _bytes(bundle) + _bytes(request),
                      "proposal_bundle_slim": _bytes(slim) + _bytes(prepare(slim)),
                      "raw_selected": _bytes(raw_selected), "raw_all": raw_all},
            "own_event_coverage": round(len(own & sent) / len(own), 3) if own else None,
            "runs_with_steps_listed": sum(1 for e in selected if listed.get(e)),
            "off_variant_runs": {"compact_row": compact_row.get("runs_off_most_common_variant"),
                                 "proposal_bundle": off_in_bundle},
            "truncated_runs": sum(1 for item in bundle.get("canonical_evidence") or [] if item.get("events_truncated")),
            "source_limit_reached": bundle["provenance"]["source_limit_reached"],
        })
    return {"clusters": rows}


def family_selection(events: list[dict[str, Any]], bound: int = 4) -> dict[str, Any]:
    """Bounded family retrieval: OWG's selection against taking the first runs.

    For every family larger than ``bound``, counts the step variants and whether the
    longest-running run survive each way of choosing ``bound`` runs.
    """
    families: dict[str, list[dict[str, Any]]] = {}
    for execution in derive_executions(events):
        families.setdefault(str(execution.get("family_key") or ""), []).append(execution)
    rows = []
    for key, runs in sorted(families.items()):
        if not key or len(runs) <= bound:
            continue
        longest = max(map(_run_seconds, runs))
        def score(chosen: list[dict[str, Any]]) -> dict[str, Any]:
            return {"step_variants": len({_step_variant(r) for r in chosen}),
                    "longest_run_kept": max(map(_run_seconds, chosen)) >= longest}
        rows.append({"family_runs": len(runs), "step_variants": len({_step_variant(r) for r in runs}),
                     "owg_selection": score(_variant_covering(runs, bound)), "first_runs": score(runs[:bound])})
    return {"bound": bound, "families": rows}


def run(seed: int = 7) -> dict[str, Any]:
    out: dict[str, Any] = {"format": "openworkgraph.proposal-context-cost-eval.v1", "seed": seed,
                           "token_estimate": "bytes / 4", "synthetic_only": True, "model_called": False,
                           "scenarios": {}}
    for name in ("clean", "noise_and_variants"):
        events, _ = _events(seed, **SCENARIOS[name])
        result = measure(events, clusters=4)
        totals = {kind: sum(r["bytes"][kind] for r in result["clusters"]) for kind in ("compact", "proposal_bundle",
                                                                                         "proposal_bundle_slim",
                                                                                         "raw_selected")}
        result["mean_bundle_to_raw_all_ratio"] = round(
            sum(r["bytes"]["proposal_bundle"] / r["bytes"]["raw_all"] for r in result["clusters"])
            / len(result["clusters"]), 3)
        result["total_bytes"] = totals
        result["events"] = len(events)
        result["family_selection"] = family_selection(events)
        out["scenarios"][name] = result
    return out


if __name__ == "__main__":
    print(json.dumps(run(int(sys.argv[1]) if len(sys.argv) > 1 else 7), indent=2))
