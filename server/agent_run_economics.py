"""Token economics of observed agent runs, per outcome, with what is unknown kept explicit.

Costs are *estimates* from token counts and per-model prices the caller supplies; nothing here is a bill. Runs
without token usage, or whose model has no supplied price, are counted as unallocated rather than as zero cost.
Cost per successful run divides the estimated cost of *all* runs (failures and retries included) by successes.
Human review time, tool fees and OpenWorkGraph overhead are not observed here and are reported as such.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any

FORMAT = "openworkgraph.agent-run-economics.v1"
_SUCCESS = {"success", "succeeded", "completed", "ok", "passed"}
_PRICE_KEYS = ("input_per_million", "output_per_million", "cached_input_per_million")


def _prices(spec: Any) -> dict[str, dict[str, float]]:
    if spec is None:
        return {}
    if not isinstance(spec, dict) or len(spec) > 50:
        raise ValueError("prices must be an object of at most 50 models")
    out: dict[str, dict[str, float]] = {}
    for model, price in spec.items():
        if not isinstance(model, str) or not 0 < len(model) <= 200 or not isinstance(price, dict):
            raise ValueError("each price is {model: {input_per_million, output_per_million, cached_input_per_million?}}")
        if set(price) - set(_PRICE_KEYS) or not {"input_per_million", "output_per_million"} <= set(price):
            raise ValueError("a price needs input_per_million and output_per_million")
        clean = {}
        for key, value in price.items():
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 100000:
                raise ValueError(f"{key} must be a non-negative number")
            clean[key] = float(value)
        out[model] = clean
    return out


def _int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _run_cost(trace: dict[str, Any], prices: dict[str, dict[str, float]]) -> tuple[str, float | None, dict[str, int]]:
    usage = trace.get("usage_totals") if isinstance(trace.get("usage_totals"), dict) else {}
    tokens = {k: _int(usage.get(k)) for k in ("input_tokens", "output_tokens", "cached_input_tokens")}
    tokens = {k: v for k, v in tokens.items() if v is not None}
    if not tokens.get("input_tokens") and not tokens.get("output_tokens"):
        return "no_usage", None, tokens
    agent = trace.get("agent") if isinstance(trace.get("agent"), dict) else {}
    price = prices.get(str(agent.get("model") or ""))
    if price is None:
        return "unpriced_model", None, tokens
    cached = tokens.get("cached_input_tokens", 0)
    cached_rate = price.get("cached_input_per_million", price["input_per_million"])
    cost = (max(tokens.get("input_tokens", 0) - cached, 0) * price["input_per_million"]
            + cached * cached_rate + tokens.get("output_tokens", 0) * price["output_per_million"]) / 1_000_000
    return "priced", cost, tokens


_ASSUMPTION_KEYS = ("human_review_minutes_per_approval_request", "human_hourly_cost",
                    "tool_and_overhead_cost_per_run", "seat_cost_for_period", "seats")


def _assumptions(spec: Any) -> dict[str, float]:
    if spec is None:
        return {}
    if not isinstance(spec, dict) or set(spec) - set(_ASSUMPTION_KEYS):
        raise ValueError(f"assumptions may only contain {', '.join(_ASSUMPTION_KEYS)}")
    out = {}
    for key, value in spec.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 100000:
            raise ValueError(f"{key} must be a non-negative number")
        out[key] = float(value)
    if ("human_review_minutes_per_approval_request" in out) != ("human_hourly_cost" in out):
        raise ValueError("human review needs both minutes per approval request and hourly cost")
    if ("seat_cost_for_period" in out) != ("seats" in out):
        raise ValueError("seat allocation needs both seat_cost_for_period and seats")
    return out


def _with_assumptions(chosen: dict[str, float], runs: int, successes: int, approvals: int,
                      token_total: float | None) -> dict[str, Any] | None:
    if not chosen:
        return None
    review = (approvals * chosen["human_review_minutes_per_approval_request"] / 60 * chosen["human_hourly_cost"]
              if "human_hourly_cost" in chosen else None)
    overhead = runs * chosen["tool_and_overhead_cost_per_run"] if "tool_and_overhead_cost_per_run" in chosen else None
    seats = chosen["seat_cost_for_period"] * chosen["seats"] if "seats" in chosen else None
    parts = [v for v in (token_total, review, overhead, seats) if v is not None]
    total = sum(parts) if parts else None
    return {
        "assumptions": chosen,
        "assumed_human_review_cost": round(review, 6) if review is not None else None,
        "human_review_basis": "observed approval requests x assumed minutes x assumed hourly cost",
        "assumed_tool_and_overhead_cost": round(overhead, 6) if overhead is not None else None,
        "allocated_seat_cost": round(seats, 6) if seats is not None else None,
        "seat_basis": "seats x your seat cost for the period these runs cover; the whole cost is allocated to these runs",
        "estimated_total_cost": round(total, 6) if total is not None else None,
        "estimated_total_cost_per_successful_run": round(total / successes, 6) if total is not None and successes else None,
        "token_cost_missing": token_total is None,
        "these_are_caller_assumptions_not_measurements": True,
    }


RETRY_WINDOW_SECONDS = 6 * 3600


def _ts(value: Any) -> float | None:
    from datetime import datetime
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def retry_chains(traces: list[dict[str, Any]], prices: dict[str, dict[str, float]]) -> dict[str, Any]:
    """Group runs of one observed family in one workspace into attempt chains.

    A run starts a new chain unless the previous run of the same family and workspace was unsuccessful and
    started at most six hours earlier. This is a heuristic from observed structure, not a user-declared retry.
    """
    keyed: dict[tuple[str, str], list[tuple[float, dict[str, Any]]]] = defaultdict(list)
    unkeyed = 0
    for trace in traces:
        if not isinstance(trace, dict):
            continue
        family, at = trace.get("observed_family_key"), _ts(trace.get("started_at"))
        if not family or at is None:
            unkeyed += 1
            continue
        keyed[(str(family), str(trace.get("workspace_ref") or ""))].append((at, trace))
    chains: list[list[dict[str, Any]]] = []
    for runs in keyed.values():
        runs.sort(key=lambda item: item[0])
        previous_at, previous_ok = None, True
        for at, trace in runs:
            ok = str(trace.get("outcome_status") or "").casefold() in _SUCCESS
            if previous_at is None or previous_ok or at - previous_at > RETRY_WINDOW_SECONDS:
                chains.append([])
            chains[-1].append(trace)
            previous_at, previous_ok = at, ok
    retried = [c for c in chains if len(c) > 1]
    recovered = [c for c in retried if str(c[-1].get("outcome_status") or "").casefold() in _SUCCESS]
    wasted, wasted_complete = 0.0, True
    for chain in recovered:
        for trace in chain[:-1]:
            kind, cost, _ = _run_cost(trace, prices)
            wasted += cost or 0.0
            wasted_complete &= kind == "priced"
    return {
        "chains": len(chains),
        "chains_with_retries": len(retried),
        "retry_runs": sum(len(c) - 1 for c in retried),
        "chains_recovered_after_retry": len(recovered),
        "chains_still_unsuccessful": sum(1 for c in chains
                                         if str(c[-1].get("outcome_status") or "").casefold() not in _SUCCESS),
        "max_attempts_in_a_chain": max((len(c) for c in chains), default=0),
        "estimated_cost_of_failed_attempts_before_recovery": round(wasted, 6) if prices and recovered else None,
        "failed_attempt_cost_is": ("complete" if wasted_complete else "lower_bound") if prices and recovered else "unavailable",
        "runs_without_family_or_start": unkeyed,
        "method": ("same observed family and workspace; a run within 6 h after an unsuccessful run counts as a "
                   "retry. Heuristic: a different intent in the same family may be miscounted."),
    }


MIN_RUNS_TO_COMPARE = 5


def model_comparison_by_family(traces: list[dict[str, Any]], prices: dict[str, dict[str, float]]) -> list[dict[str, Any]]:
    """Within one observed family, compare models that each have enough runs. Observational, not a controlled test."""
    cells: dict[str, dict[str, dict[str, Any]]] = defaultdict(lambda: defaultdict(
        lambda: {"runs": 0, "successful_runs": 0, "priced_runs": 0, "estimated_cost": 0.0}))
    for trace in traces:
        family = trace.get("observed_family_key")
        if not family:
            continue
        model = str((trace.get("agent") or {}).get("model") or "unknown")[:200]
        kind, cost, _ = _run_cost(trace, prices)
        cell = cells[str(family)[:200]][model]
        cell["runs"] += 1
        cell["successful_runs"] += str(trace.get("outcome_status") or "").casefold() in _SUCCESS
        cell["priced_runs"] += kind == "priced"
        cell["estimated_cost"] += cost or 0.0
    out = []
    for family, models in sorted(cells.items()):
        eligible = {m: c for m, c in models.items() if c["runs"] >= MIN_RUNS_TO_COMPARE and m != "unknown"}
        if len(eligible) < 2:
            continue
        rows = []
        for model, c in sorted(eligible.items()):
            rows.append({"model": model, "runs": c["runs"],
                         "observed_success_rate": round(c["successful_runs"] / c["runs"], 4),
                         "estimated_cost_per_successful_run": (round(c["estimated_cost"] / c["successful_runs"], 6)
                                                               if c["successful_runs"] and c["priced_runs"] == c["runs"]
                                                               else None)})
        out.append({"observed_family_key": family, "models": rows,
                    "models_with_too_few_runs": sorted(m for m in models if m not in eligible)[:20]})
    return out[:50]


def economics(traces: list[dict[str, Any]], prices: Any = None, assumptions: Any = None) -> dict[str, Any]:
    chosen = _prices(prices)
    assumed = _assumptions(assumptions)
    groups: dict[str, dict[str, Any]] = defaultdict(lambda: {
        "runs": 0, "priced_runs": 0, "no_usage_runs": 0, "unpriced_model_runs": 0,
        "input_tokens": 0, "output_tokens": 0, "cached_input_tokens": 0, "estimated_cost": 0.0})
    unpriced_models: set[str] = set()
    models: dict[str, dict[str, Any]] = defaultdict(lambda: {"runs": 0, "successful_runs": 0, "priced_runs": 0,
                                                             "estimated_cost": 0.0, "approvals": 0})
    places: dict[str, dict[str, Any]] = defaultdict(lambda: {"runs": 0, "successful_runs": 0, "priced_runs": 0,
                                                             "estimated_cost": 0.0})
    families: dict[str, dict[str, Any]] = defaultdict(lambda: {"runs": 0, "successful_runs": 0, "priced_runs": 0,
                                                               "estimated_cost": 0.0})
    for trace in traces:
        if not isinstance(trace, dict):
            continue
        outcome = str(trace.get("outcome_status") or "unknown").casefold()[:40]
        group = groups["success" if outcome in _SUCCESS else outcome]
        kind, cost, tokens = _run_cost(trace, chosen)
        group["runs"] += 1
        group[{"priced": "priced_runs", "no_usage": "no_usage_runs", "unpriced_model": "unpriced_model_runs"}[kind]] += 1
        for key, value in tokens.items():
            group[key] += value
        if cost is not None:
            group["estimated_cost"] += cost
        model_row = models[str((trace.get("agent") or {}).get("model") or "unknown")[:200]]
        model_row["runs"] += 1
        model_row["successful_runs"] += outcome in _SUCCESS
        model_row["priced_runs"] += kind == "priced"
        model_row["estimated_cost"] += cost or 0.0
        approvals = trace.get("approval_request_count")
        model_row["approvals"] += approvals if isinstance(approvals, int) and approvals > 0 else 0
        fam = families[str(trace.get("observed_family_key") or "unattributed")[:200]]
        fam["runs"] += 1
        fam["successful_runs"] += outcome in _SUCCESS
        fam["priced_runs"] += kind == "priced"
        fam["estimated_cost"] += cost or 0.0
        place = places[str(trace.get("workspace_ref") or "unattributed")[:200]]
        place["runs"] += 1
        place["successful_runs"] += outcome in _SUCCESS
        place["priced_runs"] += kind == "priced"
        place["estimated_cost"] += cost or 0.0
        if kind == "unpriced_model":
            unpriced_models.add(str((trace.get("agent") or {}).get("model") or "unknown")[:200])
    runs = sum(g["runs"] for g in groups.values())
    approvals_total = sum(m["approvals"] for m in models.values())
    priced = sum(g["priced_runs"] for g in groups.values())
    total = sum(g["estimated_cost"] for g in groups.values())
    successes = groups["success"]["runs"] if "success" in groups else 0
    complete = runs > 0 and priced == runs
    for g in groups.values():
        g["estimated_cost"] = round(g["estimated_cost"], 6)
    by_workspace = []
    for ref, place in sorted(places.items(), key=lambda item: -item[1]["estimated_cost"])[:50]:
        by_workspace.append({
            "workspace_ref": None if ref == "unattributed" else ref, "runs": place["runs"],
            "successful_runs": place["successful_runs"], "unallocated_runs": place["runs"] - place["priced_runs"],
            "estimated_cost": round(place["estimated_cost"], 6) if place["priced_runs"] else None,
            "estimated_cost_per_successful_run": (round(place["estimated_cost"] / place["successful_runs"], 6)
                                                  if place["successful_runs"] and place["priced_runs"] else None)})
    by_family = []
    for key, row in sorted(families.items(), key=lambda item: (-item[1]["runs"], item[0]))[:50]:
        by_family.append({
            "observed_family_key": None if key == "unattributed" else key, "runs": row["runs"],
            "successful_runs": row["successful_runs"], "unallocated_runs": row["runs"] - row["priced_runs"],
            "estimated_cost_per_successful_run": (round(row["estimated_cost"] / row["successful_runs"], 6)
                                                  if row["successful_runs"] and row["priced_runs"] == row["runs"]
                                                  else None)})
    by_model = []
    for name, row in sorted(models.items(), key=lambda item: (-item[1]["runs"], item[0]))[:50]:
        by_model.append({
            "model": name, "runs": row["runs"], "successful_runs": row["successful_runs"],
            "observed_success_rate": round(row["successful_runs"] / row["runs"], 4) if row["runs"] else None,
            "unallocated_runs": row["runs"] - row["priced_runs"],
            "unsuccessful_runs_per_success": (round((row["runs"] - row["successful_runs"]) / row["successful_runs"], 4)
                                              if row["successful_runs"] else None),
            "human_approval_requests_per_success": (round(row["approvals"] / row["successful_runs"], 4)
                                                    if row["successful_runs"] else None),
            "estimated_cost_per_successful_run": (round(row["estimated_cost"] / row["successful_runs"], 6)
                                                  if row["successful_runs"] and row["priced_runs"] == row["runs"]
                                                  else None)})
    return {
        "format": FORMAT,
        "by_model": by_model,
        "by_model_means": ("observed runs per model; the models did different tasks, so differences are not a "
                           "controlled substitution test. Cost per success is shown only when every run of that "
                           "model is priced. Approval requests count only where the adapter observes them."),
        "by_workspace": by_workspace,
        "by_family": by_family,
        "by_family_truncated": len(families) > 50,
        "by_family_means": ("observed workflow family of each run; cost per success only when every run in the "
                            "family is priced; null family = not reported"),
        "by_workspace_truncated": len(places) > 50,
        "workspace_ref_means": "opaque hash of the repository or folder the agent worked in; null = not reported",
        "runs": runs,
        "successful_runs": successes,
        "by_outcome": dict(sorted(groups.items())),
        "estimated_token_cost_total": round(total, 6) if priced else None,
        "estimated_cost_per_successful_run": (round(total / successes, 6) if successes and priced else None),
        "cost_per_success_includes": "estimated token cost of every run, failed and retried ones included",
        "allocation": {
            "priced_runs": priced,
            "unallocated_runs": runs - priced,
            "unpriced_models": sorted(unpriced_models)[:50],
            "totals_are": ("complete_for_observed_runs" if complete else "lower_bound" if priced
                           else "unavailable"),
        },
        "model_comparison_by_family": model_comparison_by_family([t for t in traces if isinstance(t, dict)], chosen),
        "model_comparison_means": (f"models compared only within one observed family and only with at least "
                                   f"{MIN_RUNS_TO_COMPARE} runs each; observational, not a controlled substitution "
                                   "test: task difficulty, time and people may differ. Not a recommendation."),
        "retries": retry_chains([t for t in traces if isinstance(t, dict)], chosen),
        "with_assumptions": _with_assumptions(assumed, runs, successes, approvals_total,
                                              round(total, 6) if priced else None),
        "not_observed": ["billed_provider_cost", "seat_or_subscription_cost", "human_review_time", "tool_fees",
                         "openworkgraph_overhead"],
        "prices_supplied_by_caller": bool(chosen),
        "estimate_not_bill": True,
        "time_released_is_not_cash_saved": True,
    }
