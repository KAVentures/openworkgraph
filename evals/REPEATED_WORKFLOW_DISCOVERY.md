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

**Mitigation: fragments are pointed at, not joined.** Each candidate cluster lists `possible_fragment_of`: a larger
cluster whose core strictly contains its own and is fully covered, for most of its members, by the member together with
the other executions in the same session. Across seeds 1, 2, 3, 7, 11 and 23 it pointed 19 of 31 break fragments at
their correct complete cluster, never named a different workflow, and flagged nothing in any other scenario. An
earlier core-subset-only rule reached 9 of 31; requiring same-session evidence is both more precise and wider, since
it also handles one-step fragments.

When a pause splits every run of a workflow, no complete cluster exists and the halves cluster separately with
non-overlapping cores. `possible_complement_of` then names a cluster with no shared core steps that holds a
same-session sibling of most members. Across seeds 1, 2, 3, 4, 5, 7, 11, 13 and 21, 22 of 40 break fragments pointed
at their workflow's largest cluster as a parent and 13 more as a complement (35 of 40), with no parent or complement
pointer naming a different workflow in any scenario.

**Interleaved cases are absorbed, not separated.** The `interleaved` scenario pairs runs of two different
workflows and alternates their steps in one session (6–9 such sessions per seed at `interleave_share=0.6`).
Discovery does not split them back into two cases: across seeds 1, 2, 3 and 7, 2–6 interleaved executions were
placed inside single-workflow clusters (`interleaved_executions_absorbed`), and seed 7 also produced one cluster that
was mostly interleaved sessions. Recall fell to 0.25–0.75 and all-returned precision to 0.4–0.75. Part of the recall
drop is not a discovery failure: pairing consumes runs, so some workflows keep fewer than the 4 clean runs needed to
count as recovered. The absorption is the real gap (#264: do not merge cases merely by temporal proximity); this
scenario is measured, not a regression floor.

**Mitigation: interleaving is flagged, not regrouped.** Each candidate cluster now lists
`possibly_interleaved_execution_ids`: members whose steps also cover at least 60% of another returned cluster's core,
including at least two steps outside their own cluster's core. A cluster whose own core is the merge of two
or more cores (each at least 60% contained; kept greedily by coverage so that variants of one workflow, differing by
fewer than two steps, count once) also gets `possibly_interleaved_of` naming those clusters, and all its members are
flagged: such a cluster is made of interleaved sessions, so no member shows steps beyond its core. The
`interleaved_three` scenario rotates steps between three simultaneous cases. Across seeds 1, 2, 3, 4, 5, 7, 11, 13 and
21 every absorbed interleaved execution in both scenarios (54) was flagged and no clean execution was flagged in any
scenario. The flag is a hint for choosing examples, not
proof of two cases; nothing is regrouped or dropped.

**Contributor counts match the people.** The `several_people` scenario rotates sessions between four
people (`actor_id`). For seeds 7, 11 and 23, every returned cluster's `distinct_contributors` equals the
number of people whose sessions it holds (`contributor_count_exact` = `clusters_scored_for_contributors`
= 4), in both ranking modes, with recall 1.0.

**Missed observations degrade recall gradually.** The `missed_observation` scenario drops each recorded step with
probability 0.15 (time still passes). Across seeds 1, 2, 3, 4, 5, 7, 11, 13 and 21 every planted workflow was
recovered with precision 1.0 and nothing was mis-flagged. Outside the regression floor, recall falls to a mean of 0.69
(minimum 0.25) at a 0.30 miss rate and 0.39 (minimum 0.0) at 0.45, while top-4 precision stays at or above 0.75: heavy
recorder gaps hide workflows rather than inventing wrong ones.

Synthetic data only: this measures structural discoverability, not whether a cluster is a business process.
`tests/test_repeated_workflow_discovery_eval.py` keeps recall at 1.0 and top-4 precision at or above 0.75 for every scenario except `interleaved`, whose
absorption metrics must be reported.

## Data shaped like the recorder's (2026-12-22)

The scenarios above have one row per app and no clicks. The desktop recorder writes a row at least every two minutes
and one per click and scroll. The same planted workflows in that shape (`recorder_rows*`), seeds 7 and 11, default ranking:

| Scenario | Recall before | after | Clusters for 4 workflows before | after |
|---|---|---|---|---|
| recorder rows | 1.0, 1.0 | 1.0, 1.0 | 14, 14 | 11, 10 |
| recorder rows, noise and variants | 0.25, 0.5 | 1.0, 1.0 | 20, 20 (limit) | 20, 20 (limit) |

In the noisy scenario the side hints are not perfect: across seeds 1, 2, 3, 7, 11 and 23, up to two clean runs per
history were flagged as interleaved and up to one fragment pointed at another workflow, and top-4 precision fell to
0.5 at worst. In all earlier scenarios both stay at zero.

Runs are now compared without counting a click that says nothing about its target as a step. Stored family keys and
run IDs are unchanged. The remaining extra clusters come from the 30-minute limit on one run, which cuts longer jobs.

### Jobs inside a busy day

Comparing whole runs cannot find a job with no pause around it: on ten synthetic busy days it found 1 of 12.
`server/repeated_passages.py` looks inside the days for app sequences seen at least three times and at least three
times as often as chance, and too often for luck: at most about one sequence of each length is expected to pass by
luck in a whole history. Apps the person excluded are never a step. `python -m evals.repeated_passages`, 20 seeds:

| Ten busy days | Jobs found exactly | Other sequences reported per history |
|---|---|---|
| same every time | 80 of 80 | 0.0 |
| 3 in 10 done differently | 80 of 80 | 0.0 |
| done on half the days | 59 of 80 | 0.1 |
| only six apps in use | 28 of 40 | 0.35 |
| no job at all | none planted | 0.05 |
| no job at all, eight times as much work | none planted | 0.45 |
| no job at all, six apps | none planted | 0.0 |

Without the luck test the long random history gave eight false finds, not 0.45. Its price is that a job seen only a few
times is missed more often: on half the days, 59 of 80 instead of 71. False finds usually have the fewest sightings.
Apps here are picked evenly; real habits that are not jobs will still show up. The rule that a short detour back to the same app is an interruption was added after ten false finds on the
two histories in `evals/local_value`; those now give none, but they are not unseen data. Jobs done within one app, or
between two, are not found: there the apps alone say too little. The local and the
hosted `find_repeated_workflows` both return these sequences; the hosted one redacts names in them as in its trace.
