# Agent run economics

`get_agent_runs` (local MCP and the hosted plugin) accepts an optional `token_prices` object:

```json
{"claude-sonnet-5": {"input_per_million": 3, "output_per_million": 15, "cached_input_per_million": 0.3}}
```

Prices are always supplied by the caller; OpenWorkGraph ships no price list. With prices, the result gains
`economics` for the runs on the returned page.

## What it reports

| Field | Meaning |
|---|---|
| `by_outcome` | runs, token totals and estimated cost per outcome (success, error, unknown, ...) |
| `estimated_cost_per_successful_run` | estimated cost of **every** run, failed and retried ones included, divided by successful runs |
| `allocation` | priced runs, `unallocated_runs`, `unpriced_models`, and `totals_are`: `complete_for_observed_runs`, `lower_bound` or `unavailable` |
| `by_model` | per model: runs, observed success rate, unsuccessful runs per success, human approval requests per success (where observed), cost per success (only when every run of that model is priced) |
| `by_workspace` | per opaque `workspace_ref` (repository or folder hash; `null` = not reported): runs, successes, unallocated runs, cost |

With #1754, each run also carries `usage_coverage`: how many observed model calls carried token usage, and whether its
`usage_totals` are complete, a lower bound or unavailable.

## How to read it

- It is an **estimate from token counts**, not a bill (`estimate_not_bill`). Billed provider cost, seats or
  subscriptions, human review time, tool fees and OpenWorkGraph overhead are listed in `not_observed`.
- A run without token usage, or whose model has no price, is **unallocated**, never zero cost.
- `by_model` compares runs as they happened. The models did different work, so a difference is not a controlled
  model-substitution result.
- Time an agent saves is not cash saved (`time_released_is_not_cash_saved`).
- Only the runs on the returned page are included (`runs_limited_to_this_page`); raise `limit` or page for more.

## Caller assumptions

`cost_assumptions` (`human_review_minutes_per_approval_request` with `human_hourly_cost`, `tool_and_overhead_cost_per_run`, and `seat_cost_for_period` with `seats`) adds `with_assumptions`: assumed review cost = observed approval requests × minutes × hourly cost, assumed overhead = runs × per-run cost, and a total cost per successful run. It is labelled `these_are_caller_assumptions_not_measurements` and never replaces the token estimate.

## Retries

`retries` groups runs of the same observed family in the same workspace into attempt chains: a run that starts within 6 h of an unsuccessful run is counted as a retry. It reports chains, retry runs, chains recovered after a retry, chains still unsuccessful, and the estimated token cost of failed attempts before a recovery (`complete`, `lower_bound` or `unavailable`). This is a heuristic from observed structure; two different intents in one family can be miscounted.

## Model comparison by family

`model_comparison_by_family` compares models only inside one observed workflow family and only when each has at least 5 runs: observed success rate and estimated cost per success. It is observational, not a controlled substitution test, and is not a recommendation.
