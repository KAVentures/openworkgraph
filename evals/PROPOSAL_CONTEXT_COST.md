# Proposal context cost vs raw retrieval

`python -m evals.proposal_context_cost [seed]` measures, on the synthetic workflows of the
repeated-workflow discovery eval, what an external AI receives for each of the top four
discovered workflows (up to 12 runs each):

| Retrieval | What is sent |
|---|---|
| `compact` | the local `find_repeated_workflows` row (the real MCP tool, data stubbed to the same events) |
| `proposal_bundle` | the evidence export for the runs plus the proposal request |
| `raw_selected` | every raw event of the sessions those runs came from |
| `raw_all` | every raw event in the window (unrestricted retrieval) |

Results across seeds 1, 2, 3, 7 and 11 (UTF-8 JSON bytes):

- Coverage is complete: every event of every selected run appears in the bundle, every
  run lists its steps, and no run was truncated.
- The compact row is 17–30% of the raw events of its runs.
- **The proposal bundle is 6.0–6.6 times the size of the raw events it covers**, and on
  the clean scenario 1.5 times the size of the whole raw window. Each event carries an
  `event_ref`, data layer and untrusted-data marking, and each bundle adds per-run timing,
  structural alignment and the observed sequence map with supporting run IDs.

The bundle trades size for citeable, structured context; whether that is the right
trade needs a model-in-the-loop comparison of proposal quality, which this eval does not
run (no model is called). A size reduction (for example dropping repeated supporting run
IDs from the sequence map, or per-event fields the proposal contract does not cite)
changes a shared export format and is left as a follow-up. Synthetic data only.
