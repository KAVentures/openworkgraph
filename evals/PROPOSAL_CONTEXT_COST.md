# Proposal context cost vs raw retrieval

`python -m evals.proposal_context_cost [seed]` measures, on the synthetic workflows of the
repeated-workflow discovery eval, what an external AI receives for each of the top four
discovered workflows (up to 12 runs each):

| Retrieval | What is sent |
|---|---|
| `compact` | the local `find_repeated_workflows` row (the real MCP tool, data stubbed to the same events) |
| `proposal_bundle` | the evidence export for the runs plus the proposal request |
| `proposal_bundle_slim` | the same with `omit_derived_indexes=true` |
| `raw_selected` | every raw event of the sessions those runs came from |
| `raw_all` | every raw event in the window (unrestricted retrieval) |

Results across seeds 1, 2, 3, 7 and 11 (UTF-8 JSON bytes):

- Coverage is complete: every event of every selected run appears in the bundle, every
  run lists its steps, and no run was truncated.
- Exceptions are kept: in every cluster, the runs off the most common step variant counted
  by the compact row (`runs_off_most_common_variant`) all reach the bundle (`off_variant_runs`).
- The compact row is 17–30% of the raw events of its runs.
- **The proposal bundle is 6.0–6.6 times the size of the raw events it covers**, and on
  the clean scenario 1.5 times the size of the whole raw window. Each event carries an
  `event_ref`, data layer and untrusted-data marking, and each bundle adds per-run timing,
  structural alignment and the observed sequence map with supporting run IDs.

The bundle trades size for citeable, structured context. `omit_derived_indexes=true`
(on `GET /v1/workflow-evidence` and the local `get_workflow_evidence` MCP tool) drops the
derived `structural_alignment`, `timing` and `agent_workflow_map` sections while keeping the
canonical evidence, executions with their steps, provenance and interpretation contract
byte-identical. The bundle lists what it left out in `omitted_derived_indexes`. The
proposal contract accepts it unchanged. `proposal_bundle_slim` measures it:

- **3.6–3.9 times the raw events** it covers, against 6.0–6.6 for the full bundle (about
  40% smaller), with the same coverage.

Which representation yields better proposals needs a model-in-the-loop comparison, which
this eval does not run (no model is called). The default bundle is unchanged. Synthetic data only.

When a family holds more runs than `max_runs`, `get_workflow_evidence` with a `family_key` no
longer takes just the first runs, which could drop every exception: it keeps one run of each
distinct step variant first (most common first, then rarer ones), then the longest-running run (same steps, much slower is the other common
shape of an exception), fills the rest in observed order, and reports `family_run_count`, `family_step_variant_count`, `step_variants_included`,
`longest_family_run_included` and `selection_strategy` in the selector.

The eval's `family_selection` section measures this on the synthetic data with a bound of 4:
OWG's selection keeps every family's longest run and never fewer step variants than taking
the first runs; taking the first 4 runs missed the longest run in 5 of 6 families (seed 7).

Retrieval can also be incremental: with a `family_key`, passing the execution IDs already
received as `exclude_execution_ids` returns the next runs (still keeping each remaining step
variant first), and `selector.family_runs_not_yet_returned` says how many remain. Available on
`GET /v1/workflow-evidence`, the local `get_workflow_evidence` MCP tool and the hosted tool.
