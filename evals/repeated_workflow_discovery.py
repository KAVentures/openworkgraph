"""Deterministic precision/recall audit of repeated-workflow discovery on planted synthetic workflows.

Run with: python -m evals.repeated_workflow_discovery [seed]

Each scenario plants several multi-app workflows, each repeated in its own sessions, and optionally adds noise
sessions (random app sequences) and variant runs (one step skipped or an unrelated app inserted). Discovery runs on
the raw events exactly as ``find_repeated_workflows`` would, and each returned candidate cluster is scored against
the planted ground truth through the sessions its executions came from.

- recall: share of planted workflows recovered by at least one cluster that is >= PURITY pure and holds
  >= COVERAGE of that workflow's runs;
- precision: share of returned clusters that are >= PURITY pure for a single planted workflow;
- precision_at_planted_count: precision among the first N returned clusters, N = planted workflows;
- noise_clusters: returned clusters made mostly of noise sessions;
- clusters_per_recovered_workflow: fragmentation (1.0 = one cluster per workflow).

Synthetic data only. It measures structural discoverability, not semantic correctness or real-world precision.
"""
from __future__ import annotations

import json
import random
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any

from server.procedural_memory import derive_executions
from server.workflow_evidence import list_workflow_evidence_candidates

PURITY = 0.8
COVERAGE = 0.5
APPS = ["Outlook", "Excel", "Fortnox", "Zendesk", "Slack", "Jira", "Salesforce", "Teams", "SAP GUI", "Word",
        "Chrome", "HubSpot", "Notion", "Confluence", "ServiceNow"]
WORKFLOWS = {
    "invoice": ["Outlook", "Excel", "Fortnox", "Outlook"],
    "ticket": ["Zendesk", "Slack", "Jira"],
    "renewal": ["Salesforce", "Word", "Outlook", "Salesforce"],
    "purchase": ["ServiceNow", "SAP GUI", "Teams"],
}
SCENARIOS = {
    "clean": {"runs": 8, "noise_sessions": 0, "variant_share": 0.0},
    "noise": {"runs": 8, "noise_sessions": 32, "variant_share": 0.0},
    "variants": {"runs": 8, "noise_sessions": 0, "variant_share": 0.3},
    "noise_and_variants": {"runs": 8, "noise_sessions": 32, "variant_share": 0.3},
    "breaks": {"runs": 8, "noise_sessions": 0, "variant_share": 0.0, "break_share": 0.3},
    # Two different cases worked at once in one session, steps alternating.
    "interleaved": {"runs": 8, "noise_sessions": 0, "variant_share": 0.0, "interleave_share": 0.6},
    # Three cases worked at once, steps rotating between them.
    "interleaved_three": {"runs": 8, "noise_sessions": 0, "variant_share": 0.0, "interleave_share": 0.6,
                          "interleave_cases": 3},
    # The recorder missed some focus changes: each step is lost with this probability.
    "missed_observation": {"runs": 8, "noise_sessions": 0, "variant_share": 0.0, "miss_share": 0.15},
    # Four people each work some of the runs; clusters should count them.
    "several_people": {"runs": 8, "noise_sessions": 0, "variant_share": 0.0, "people": 4},
    # The same work as the desktop recorder writes it: a row at least every two minutes, one per click and scroll.
    "recorder_rows": {"runs": 8, "noise_sessions": 0, "variant_share": 0.0, "recorder_rows": True},
    "recorder_rows_noise_and_variants": {"runs": 8, "noise_sessions": 32, "variant_share": 0.3, "recorder_rows": True},
}


def _events(seed: int, runs: int, noise_sessions: int, variant_share: float,
            break_share: float = 0.0, interleave_share: float = 0.0,
            miss_share: float = 0.0, interleave_cases: int = 2,
            people: int = 1, recorder_rows: bool = False) -> tuple[list[dict[str, Any]], dict[str, str]]:
    rnd = random.Random(seed)
    plan: list[tuple[str, list[str]]] = []
    for name, steps in WORKFLOWS.items():
        for _ in range(runs):
            path = list(steps)
            if rnd.random() < variant_share:
                if rnd.random() < 0.5 and len(path) > 3:
                    path.pop(rnd.randrange(1, len(path) - 1))
                else:
                    path.insert(rnd.randrange(1, len(path)), rnd.choice([a for a in APPS if a not in steps]))
            plan.append((name, path))
    for _ in range(noise_sessions):
        plan.append(("noise", rnd.sample(APPS, rnd.randint(2, 5))))
    rnd.shuffle(plan)
    if interleave_share:
        # Group runs of `interleave_cases` different workflows and alternate their
        # steps in one session; the session's truth label is "mixed".
        merged, pending = [], []
        for name, path in plan:
            if name != "noise" and rnd.random() < interleave_share and name not in {n for n, _ in pending}:
                pending.append((name, path))
                if len(pending) == interleave_cases:
                    paths = [p for _, p in pending]
                    steps = [p[i] for i in range(max(map(len, paths))) for p in paths if i < len(p)]
                    merged.append(("mixed", steps)); pending = []
                continue
            merged.append((name, path))
        merged.extend(pending)
        plan = merged
    events, truth, at, n = [], {}, datetime(2026, 11, 2, 8, tzinfo=timezone.utc), 0
    for index, (name, path) in enumerate(plan):
        session = f"session-{index}"
        truth[session] = name
        pause_after = rnd.randrange(1, len(path)) if name != "noise" and rnd.random() < break_share else None
        for position, app in enumerate(path):
            if miss_share and rnd.random() < miss_share:
                at += timedelta(seconds=rnd.randint(20, 240))  # time passed; nothing was recorded
                continue
            if position == pause_after:
                at += timedelta(minutes=10)   # a break inside the run, same session
            # Focus spans are contiguous: the next app gains focus when this one loses it.
            seconds = rnd.randint(20, 240)
            events.append({"event_id": f"e{n}", "observed_at": at.isoformat(), "session_id": session, "app": app,
                           "window_title": f"{app} window", "event_type": "focus_span", "source": "desktop",
                           "device_id": "device", "duration_seconds": seconds, "metadata": {},
                           # Sessions rotate between people; no randomness, so seeds stay comparable.
                           **({"actor_id": f"person-{index % people}"} if people > 1 else {})})
            n += 1
            at += timedelta(seconds=seconds)
        at += timedelta(minutes=rnd.randint(30, 90))
    return (_as_recorded(events, seed) if recorder_rows else events), truth


def _as_recorded(events: list[dict[str, Any]], seed: int) -> list[dict[str, Any]]:
    """Each stay in an app, five times longer, as rows of at most 120 s plus content-free clicks and scrolls."""
    rnd, rows, shift = random.Random(seed), [], timedelta(0)
    for event in events:
        at = datetime.fromisoformat(event["observed_at"]) + shift
        left = event["duration_seconds"] * 5
        shift += timedelta(seconds=left - event["duration_seconds"])
        while left > 0:
            part = min(120, left)
            rows.append({**event, "observed_at": at.isoformat(), "duration_seconds": part})
            for kind in ["click"] * rnd.randint(0, 3) + ["scroll"] * rnd.randint(0, 2):
                rows.append({**event, "event_type": f"screen_{kind}", "duration_seconds": 0,
                             "observed_at": (at + timedelta(seconds=rnd.uniform(0, part))).isoformat(),
                             "metadata": {"source": "desktop", "action": kind}})
            at, left = at + timedelta(seconds=part), left - part
    rows.sort(key=lambda row: row["observed_at"])
    return [{**row, "event_id": f"r{number}"} for number, row in enumerate(rows)]


def score(clusters: list[dict[str, Any]], session_of: dict[str, list[str]], truth: dict[str, str],
          runs: int, person_of: dict[str, str] | None = None) -> dict[str, Any]:
    pure, noise, mixed, recovered = 0, 0, 0, set()
    per_workflow: Counter[str] = Counter()
    top_pure = 0
    for rank, cluster in enumerate(clusters):
        labels = Counter(truth.get(s, "unknown") for e in cluster.get("execution_ids") or [] for s in session_of.get(e, []))
        total = sum(labels.values())
        if not total:
            continue
        top, count = labels.most_common(1)[0]
        if top == "noise" and count / total >= 0.5:
            noise += 1
        mixed += labels.get("mixed", 0) / total >= 0.5
        if top not in ("noise", "unknown", "mixed") and count / total >= PURITY:
            pure += 1
            per_workflow[top] += 1
            top_pure += rank < len(WORKFLOWS)
            if count >= COVERAGE * runs:
                recovered.add(top)
    returned = len(clusters)
    label = {}
    for cluster in clusters:
        counts = Counter(truth.get(s, "unknown") for e in cluster.get("execution_ids") or [] for s in session_of.get(e, []))
        label[cluster.get("candidate_cluster_id")] = counts.most_common(1)[0][0] if counts else "unknown"
    largest: dict[str, dict[str, Any]] = {}
    for cluster in clusters:
        name = label[cluster.get("candidate_cluster_id")]
        if name not in largest or len(cluster.get("core_structural_steps") or []) > len(largest[name].get("core_structural_steps") or []):
            largest[name] = cluster
    fragments = [c for c in clusters if c is not largest[label[c.get("candidate_cluster_id")]]
                 and label[c.get("candidate_cluster_id")] not in ("noise", "unknown", "mixed")]
    return {
            "fragment_clusters": len(fragments),
            "fragments_flagged_with_correct_parent": sum(
                largest[label[c.get("candidate_cluster_id")]].get("candidate_cluster_id") in (c.get("possible_fragment_of") or [])
                for c in fragments),
            "fragments_flagged_with_correct_complement": sum(
                largest[label[c.get("candidate_cluster_id")]].get("candidate_cluster_id") in (c.get("possible_complement_of") or [])
                for c in fragments),
            "complement_flags_naming_another_workflow": sum(
                any(label.get(p) != label[c.get("candidate_cluster_id")] for p in c.get("possible_complement_of") or [])
                for c in clusters),
            "fragment_flags_naming_another_workflow": sum(
                any(label.get(p) != label[c.get("candidate_cluster_id")] for p in c.get("possible_fragment_of") or [])
                for c in clusters),"returned_clusters": returned, "pure_clusters": pure, "noise_clusters": noise,
            "interleaved_clusters": mixed,
            # Interleaved two-case runs placed inside a cluster: discovery treated
            # a mixed session as one example of a single workflow.
            "interleaved_executions_absorbed": sum(
                1 for c in clusters for e in c.get("execution_ids") or []
                if any(truth.get(s) == "mixed" for s in session_of.get(e, []))),
            "interleaved_absorbed_and_flagged": sum(
                1 for c in clusters for e in c.get("possibly_interleaved_execution_ids") or []
                if any(truth.get(s) == "mixed" for s in session_of.get(e, []))),
            "clean_executions_flagged": sum(
                1 for c in clusters for e in c.get("possibly_interleaved_execution_ids") or []
                if not any(truth.get(s) == "mixed" for s in session_of.get(e, []))),
            "precision": round(pure / returned, 3) if returned else None,
            "precision_at_planted_count": round(top_pure / min(returned, len(WORKFLOWS)), 3) if returned else None,
            "recall": round(len(recovered) / len(WORKFLOWS), 3), "recovered": sorted(recovered),
            # With several people: clusters whose distinct_contributors equals the true number of people.
            **({"contributor_count_exact": sum(
                c.get("distinct_contributors") == len({person_of[s] for e in c.get("execution_ids") or []
                                                        for s in session_of.get(e, []) if s in person_of})
                for c in clusters), "clusters_scored_for_contributors": len(clusters)} if person_of else {}),
            "clusters_per_recovered_workflow": (round(sum(per_workflow[w] for w in recovered) / len(recovered), 2)
                                                if recovered else None)}


def run(seed: int = 7) -> dict[str, Any]:
    out: dict[str, Any] = {"format": "openworkgraph.repeated-workflow-discovery-eval.v1", "seed": seed,
                           "planted_workflows": len(WORKFLOWS), "purity_threshold": PURITY,
                           "coverage_threshold": COVERAGE, "scenarios": {}}
    for name, spec in SCENARIOS.items():
        events, truth = _events(seed, **spec)
        session_of = {e["execution_id"]: list(e.get("_session_ids") or []) for e in derive_executions(events)}
        person_of = {e["session_id"]: e["actor_id"] for e in events if e.get("actor_id")} or None
        result = {}
        for mode, kwargs in (("default", {}), ("navigation_ranked", {"rank_by_navigation": True})):
            found = list_workflow_evidence_candidates(_raw_events=events, min_runs=2, limit=20, **kwargs)
            result[mode] = score(found["candidate_clusters"], session_of, truth, spec["runs"], person_of)
        out["scenarios"][name] = {**spec, "events": len(events),
                                  "interleaved_sessions": sum(1 for v in truth.values() if v == "mixed"), **result}
    out["synthetic_only"] = True
    return out


if __name__ == "__main__":
    print(json.dumps(run(int(sys.argv[1]) if len(sys.argv) > 1 else 7), indent=2))
