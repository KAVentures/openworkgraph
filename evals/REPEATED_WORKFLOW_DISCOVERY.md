# Repeated-workflow discovery: planted precision and recall

`python -m evals.repeated_workflow_discovery [seed]` plants four multi-app workflows (8 runs each, each run in its
own session, contiguous focus spans) and scores what `find_repeated_workflows` returns against that ground truth.
Scenarios add 32 noise sessions of random apps, 30% variant runs (one step skipped or an unrelated app inserted),
or both. Both the default ranking and the navigation ranking used by compact MCP are scored.

Results for seeds 7, 11 and 23 (default ranking; navigation ranking matched except where noted):

| Scenario | Recall | Precision in top 4 | Precision, all returned | Noise clusters | Clusters per workflow |
|---|---|---|---|---|---|
| clean | 1.0 | 1.0 | 1.0 | 0 | 1.0 |
| noise | 1.0 | 1.0 | 0.57–0.80 | 1–3 | 1.0 |
| variants | 1.0 | 1.0 | 1.0 | 0 | 1.0 |
| noise + variants | 1.0 | 1.0 (navigation 0.75 for seed 23) | 0.44–0.83 | 1–5 | 1.0–1.25 |
| breaks (10-min pause inside 30% of runs) | 1.0 | 1.0 | 1.0 | 0 | 2.0–2.75 |

Reading: every planted workflow was found and ranked above noise. Random sessions that happen to share apps also
form small clusters (two matching sessions are enough at `min_runs=2`), so a client should read clusters in rank
order and confirm with the trace rather than treat every returned cluster as a workflow.

An earlier draft of the generator left idle gaps between non-contiguous focus spans; task inference then split
sessions and each workflow appeared as about two clusters. Real focus spans are contiguous, so the generator now
models them that way.

**Breaks fragment workflows.** Task inference ends a task after any gap over 120 seconds
(`gap_seconds=120` in `server/context_layers.candidate_tasks`). A single 10-minute pause inside 30% of runs splits
each workflow into 2–2.75 clusters: the paused runs appear as two partial clusters next to the complete one. Nothing
is lost (recall stays 1.0) but a client sees fragments of one workflow as separate candidates. Joining same-session
fragments whose concatenation matches a complete cluster, or a longer gap for runs that resume in the same apps,
would address it; that changes task inference and is left to its owners.

Synthetic data only: this measures structural discoverability, not whether a cluster is a business process.
`tests/test_repeated_workflow_discovery_eval.py` keeps recall at 1.0 and top-4 precision at or above 0.75.
