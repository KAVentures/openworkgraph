# CI throughput review tools (issue #1712)

These are local review tools, not replacements for the trusted merge
coordinator or closed-PR cleanup. No workflows, checks or trigger policies
are removed. Run from a trusted checkout; no PR code needs to execute for
the tree and queue inventory commands.

## Audit an exact integration tree

Prepare a JSON list of source PR numbers and exact 40-character heads.
Obtain the current main SHA independently, verify the candidate PR is
selected, and ensure the commit objects are available in the local clone.

```sh
python -m scripts.ci_batch_audit --repo . --main MAIN_SHA \
  --candidate CANDIDATE_SHA --sources sources.json --output audit.json
```

The auditor inspects all leaf tree entries, additions, modifications, deletions,
modes, exact source ancestry and the current-main ancestry. A shared regular
UTF-8 text file can be accepted as the exact union of non-overlapping line
edits only when all source baselines equal the current main entry. Overlapping
edits, changed baselines, unsupported blob types and unexpected candidate
changes require review. Extra candidate paths are visible separately. The
audit is reproducible with the original immutable commit objects. Structural
preservation does not establish semantic or functional equivalence.

## Measure the queue and completed job timings

```sh
python -m scripts.ci_queue_inventory --repo KAVentures/openworkgraph \
  --active-pages 20 --completed-pages 3 --job-runs 20 --output inventory.json
```

Use a read-only token in GH_TOKEN if required. The client sends GET only to
api.github.com, does not follow redirects, and has bounded calls and response
sizes. Queue counts, incomplete pages, changes between pages, run attempts,
job labels, reported step duration and current-main movement are visible.
The sample is not atomic; GitHub limits filtered results and runs can move
between states. Queue age is not execution duration. Reported run or job
elapsed time is not billed runner minutes. Compare comparable inventories
before claiming improvement.

Neither tool performs cancellation, closes a source PR, approves work,
starts CI, or grants permission to bypass required checks. Exact-tree
preservation alone is insufficient to supersede a source run. Require
review/author gate inheritance, independent exact-head CI and explicit
approval before acting on a separate cancellation plan.

Validation: 10 local Git-fixture tests and 18 mocked API timing tests passed.
A full checkout and hosted trial remain outstanding. No CI load reduction
has been established by these tools.

## Pilot deterministic file sharding without changing required CI

Run only in trusted isolated clean checkouts of the same exact candidate
commit. Collecting pytest tests executes imports; do not run untrusted PR
code with secrets or on persistent self-hosted runners. Keep artifacts outside
checkouts and use opaque per-run scopes. The existing required complete suite,
Linux same-checkout repeat, native matrix and all other gates stay mandatory.

In a trusted checkout collect the exact test IDs, then record the complete
unsharded execution, preserving the existing test selection and config:

```sh
python -m pytest -q --collect-only -p scripts.ci_test_inventory_plugin \
  --owg-ci-record /tmp/collection.json --owg-ci-commit COMMIT_SHA --owg-ci-scope collect
python -m pytest -q -p scripts.ci_test_inventory_plugin \
  --owg-ci-record /tmp/baseline.json --owg-ci-commit COMMIT_SHA --owg-ci-scope baseline
```

The opt-in recorder captures IDs, setup/call/teardown duration and disposition,
collection errors, duplicate/deselected reports, clean tracked state and the
repository DB absence assertions. It stores no captured stdout. Test IDs can
include parameters; keep reports private. It refuses intra-shard xdist.

```sh
python -m scripts.ci_test_sharding plan --collection /tmp/collection.json \
  --collection-sha256 COLLECTION_PIN --baseline /tmp/baseline.json \
  --baseline-sha256 BASELINE_PIN --shards 4 --output /tmp/shards.json
```

Use a JSON list of disjoint file lists with --co-locate for known shared-state
requirements. Whole-file assignment preserves within-file collection order.
Measured phase time provides deterministic weights; missing durations are
explicit estimates. This is not a prediction of CI queue or setup time.

In each separately isolated trusted checkout, run one shard with distinct
scope and output path; copy the original manifests into accessible paths:

```sh
python -m scripts.ci_test_sharding run-shard --collection /tmp/collection.json \
  --baseline /tmp/baseline.json --plan /tmp/shards.json --plan-sha256 PLAN_PIN \
  --repo . --shard 1 --scope runner-1 --output /tmp/shard-1.json \
  --confirm-trusted-checkout
```

Collect a JSON list of objects with shard, report (original parsed JSON)
and inventory_sha256. Compare the exact planned union and every outcome:

```sh
python -m scripts.ci_test_sharding review --collection /tmp/collection.json \
  --baseline /tmp/baseline.json --plan /tmp/shards.json --plan-sha256 PLAN_PIN \
  --reports /tmp/shard-reports.json --output /tmp/shard-review.json
```

Missing/duplicate/unexpected IDs, changed baseline outcomes, reused declared
scopes, failed execution or DB writes prevent a comparable pilot. The longest
shard versus baseline duration is only a potential execution improvement;
compare actual queue, setup and runner timing separately. Clock sync and
isolation are not established by this recorder. Do not replace required checks
based on this report alone.

Validation: 20 focused tests, including actual isolated pytest subprocess
collection/execution on a temporary Git repository, passed. Full repository
sharding and hosted timing trial have not run.

## Selected integration batch: bounded supersession dry-run

This companion has **no cancellation implementation or write API**. It is
intentionally more conservative than the separate closed-PR cleanup candidate.
A draft candidate, stale main, uncertain review or incomplete workflow
inventory yields no manual-review candidates. Do not select active worker
sources without the owners' explicit exact-head release declarations.

Create a private spec with the following fields:

```json
{
  "repository": "KAVentures/openworkgraph",
  "lane": "analytics",
  "main_sha": "EXACT_MAIN_SHA",
  "candidate_pr": 1711,
  "candidate_head": "EXACT_CANDIDATE_SHA",
  "audit_sha256": "RETAINED_TREE_AUDIT_SHA256",
  "candidate_review_ref": "RETAINED_REVIEW_CLEAR_RECORD_SHA256",
  "candidate_acceptance_ref": "RETAINED_FULL_ACCEPTANCE_RECORD_SHA256",
  "sources": [
    {"pr": 1456, "head": "EXACT_SOURCE_SHA",
     "owner_release_ref": "RETAINED_OWNER_RELEASE_SHA256",
     "review_clear_ref": "RETAINED_SOURCE_REVIEW_CLEAR_SHA256"}
  ],
  "specialized_workflows": [],
  "max_runs": 20
}
```

The example is illustrative, not a selection or approval of #1711 or #1456.
Include every source and applicable specialized workflow, derived from the
actual candidate and source deltas. The declaration digests do not verify
owner identity, review-thread resolution or functional acceptance. Review
original records independently and keep the selection digest separately.

```sh
python -m scripts.ci_batch_supersession freeze --spec selected-spec.json --output selection.json
python -m scripts.ci_batch_supersession scan --selection selection.json \
  --selection-sha256 SELECTION_PIN --output snapshot.json
python -m scripts.ci_batch_supersession plan --selection selection.json \
  --selection-sha256 SELECTION_PIN --audit audit.json --snapshot snapshot.json \
  --snapshot-sha256 SNAPSHOT_PIN --output dry-run.json
```

The diagnostic rechecks exact same-repository PR associations, current main,
source release/review declarations, actual requested reviews and changes
requested, author blockers, independently opted-in source branches, branch
reuse, full source ancestry and exact source tree preservation. Extra
candidate changes are conservatively blocked. The candidate must be ready,
cleanly mergeable, opted in at its exact head, and have successful current
mandatory workflows, declared specialized workflows and seven native jobs.
The existing merge coordinator remains authoritative; this script never
changes its policy. Every potential source run must have an unambiguous exact
PR/head association and a successful same-ID workflow on the candidate. Main,
selected candidate, foreign, ambiguous, unrelated and protected workflow runs
are not candidates. Every source blocker prevents the entire plan. Limit the
oldest manual-review candidates; list deferred IDs separately.

To re-evaluate a previous plan with fresh API reads:

```sh
python -m scripts.ci_batch_supersession recheck --old-plan dry-run.json \
  --old-plan-sha256 DRY_RUN_PIN --selection selection.json \
  --selection-sha256 SELECTION_PIN --audit audit.json --output recheck.json
```

This obtains a fresh snapshot, recomputes the plan, re-reads each selected run
and then checks PR/review, branch and main state again. Changed attempts,
associations, heads or coverage require new review; newly discovered runs are
not included in the old selection. No API read sequence is atomic. Even an
unchanged report does not authorize or perform cancellation. A future trusted
maintenance integration must independently verify original approval records,
GraphQL review threads and latest acceptance before any approved write.

Validation: 22 focused tests passed for gate inheritance, exact workflow and
run identity, bounded candidates and immediate stale-state refusal. Hosted
candidate acceptance and actual supersession are not established.

## Local integration reservation registry

Use one private registry from a trusted operator environment (not from PR
code). The SQLite transaction and expected revision protect against competing
local writers using the same database. This is not a distributed lock across
GitHub, multiple machines or independent registries. It never marks a PR ready,
dispatches CI, cancels workflows, edits branch rules, or merges code.

```sh
python -m scripts.ci_integration_queue --db /private/queue.db init \
  --repo KAVentures/openworkgraph --slots 2 --output /private/init.json
python -m scripts.ci_integration_queue --db /private/queue.db register \
  --selection selection.json --selection-sha256 SELECTION_PIN --audit audit.json \
  --expected-revision 0 --output /private/registered.json
python -m scripts.ci_integration_queue --db /private/queue.db reserve \
  --selection-sha256 SELECTION_PIN --expected-revision 1 --output /private/reserved.json
```

Register only independently approved immutable selections with exact source
preservation. One active batch per lane; the same source/candidate PR or head
cannot be active in another lane. At most two validation slots may be held.
Reservation obtains fresh read-only GitHub evidence and requires the candidate
to remain draft, current main and every selected head to match, no inherited
review blockers, no source opt-in, and complete stable open branch inventory.
Only after reservation may a separate human review consider marking the draft
ready. The registry does not enforce that every GitHub actor uses it.

After the existing CI matrix completes, use the validation or failure command
with the selection pin, current expected registry revision and a new output
path. Validation recomputes the supersession diagnostic and remains in
validated_review_required, retaining the slot until a human releases it.
Failure requires an exact-head completed failure/timeout and releases capacity;
no retry or partial merge is automatic. Use stale when selected heads or PR
state moved; refresh-main re-reads main and invalidates every active selection
based on the previous tree. Retire requires an independently retained operator
record SHA-256 and releases only the local reservation. All changes are recorded
in a digest-linked local event journal. The journal detects accidental drift,
not a malicious owner able to rewrite the whole database.

Use status to inspect the latest revision, slot availability, source pins and
history. All state changes use the expected revision; conflicts refuse rather
than overwriting. Output paths must be fresh. If writing an output receipt
fails after a transaction, inspect status before retrying. Keep the registry
and evidence files private and outside the product checkout. There is no
remote authorization or proof of reviewer identity in this tool.

Validation: nine focused SQLite tests passed, including a concurrent CAS
reservation test, source/lane conflict detection, stale-main invalidation,
validation/failure transitions and journal drift refusal. Hosted operation
and cross-operator coordination have not been validated.

## Failed-batch isolation

Use the same trusted clone and frozen selection/audit/snapshot to create a diagnostic partition:

```sh
python -m scripts.ci_failure_isolation plan --repo . --selection selection.json --selection-sha256 SELECTION_SHA --audit audit.json --snapshot snapshot.json --snapshot-sha256 SNAPSHOT_SHA --dependencies dependencies.json --groups 2 --output failure-plan.json
```

Dependencies is an array of records with before, after and evidence_sha256, or an empty array when none have been declared. Shared paths, source ancestry and declared dependencies remain together; the planner cannot guarantee all dependencies are known. It will refuse to split a single indivisible component. The original source-tree audit is recomputed from the local Git objects.

A maintainer may separately prepare diagnostic subset candidates under the existing reservation policy. No branch, PR or CI run is created by this command. Submit the exact subset selection, audit and hosted snapshot as records with group_id, selection, audit and snapshot in subset-results.json, then review:

```sh
python -m scripts.ci_failure_isolation review --selection selection.json --audit audit.json --snapshot snapshot.json --plan failure-plan.json --plan-sha256 PLAN_SHA --results subset-results.json --output isolation-review.json
```

Each subset must preserve the corresponding source delta and source pins, use the same main, and match the original failed workflow identity and failed native job names. Failed workflow reproduction is diagnostic evidence, not proof of a culpable source. No merges, cancellations or authorization are issued.

## Comparable before/after timing cohorts

Freeze two independently chosen cohorts of exact merged PR heads. Each spec declares repository, label, work_unit, coverage_review_sha256 and members; each member has pr, head, units and expected_workflows (id and name). Do not choose cohorts retrospectively just because they performed well. Record coverage-review evidence separately; a digest alone is not proof of equivalent tests. All selected PRs must use the same declared unit and comparable successful job signatures for comparison.

```sh
python -m scripts.ci_throughput_comparison freeze --spec baseline-spec.json --output baseline.json
python -m scripts.ci_throughput_comparison scan --cohort baseline.json --cohort-sha256 BASELINE_SHA --output baseline-observed.json
python -m scripts.ci_throughput_comparison freeze --spec pilot-spec.json --output pilot.json
python -m scripts.ci_throughput_comparison scan --cohort pilot.json --cohort-sha256 PILOT_SHA --output pilot-observed.json
python -m scripts.ci_throughput_comparison compare --before-cohort baseline.json --before-cohort-sha256 BASELINE_SHA --before-observation baseline-observed.json --before-observation-sha256 BASELINE_OBS_SHA --after-cohort pilot.json --after-cohort-sha256 PILOT_SHA --after-observation pilot-observed.json --after-observation-sha256 PILOT_OBS_SHA --output comparison.json
```

This GET-only measurement retains observed historical attempts and failed jobs; it rejects changed PR/run identities and withholds comparative deltas for incomplete, moving or dissimilar cohorts. Elapsed job seconds are not billed runner minutes; summed job queue seconds are not wall-clock wait. The time-to-merge is from PR creation, including non-CI delays. Protected administrative workflows are excluded. It measures only the selected final heads, not discarded heads, and therefore does not measure total repository CI consumption. Keep separate queue-inventory snapshots and review changes in job labels, commands, conditions and test inventory. Hosted runner pricing and causal improvement are not established by this report.

## Workflow contract and coverage-sensitive changes

Audit exact Git trees in a trusted clone with PyYAML available (included by the project's uvicorn standard dependency). No checkout, workflow execution or YAML object construction beyond the restricted safe scalar/list/mapping subset occurs.

```sh
python -m scripts.ci_workflow_contract --repo . --before BASE_SHA --after CANDIDATE_SHA --output workflow-contract.json
```

The report compares full workflow configuration, including ordered steps, conditions, job matrices, permissions and event filters; lists explicit local script/action dependencies and changed Git configuration; checks the native three-OS full suite, Linux repeat and subsequent database absence assertions; and identifies missing/duplicate required workflow names. Only narrow ready-for-review/merge-group trigger extensions, explicit draft gates, pip setup caching and concurrency changes are categorized separately for review. These changes still require independent review of event/permission/scheduling behavior. Dynamic paths, imports, remote action internals, GitHub expression evaluation and branch protection are not proved by this static audit. A merge_group event is not evidence that merge-queue migration is safe or ready.

Run the full required checks and compare test-ID inventories independently. No coverage reduction is authorized. Do not copy or modify another worker's scheduling optimization branch solely to use this tool.

## Matched queue-pressure windows

Freeze a sampling protocol before collecting baseline and pilot observations. The spec contains repository, repository_id, before_start, after_start, interval_seconds, sample_count, tolerance_seconds and protocol_sha256. Retain the protocol independently, including identical inventory page budgets and collection method. Times are offset-aware; windows must not overlap and are matched by UTC weekday and time of day.

```sh
python -m scripts.ci_queue_pressure freeze --spec sampling-spec.json --output sampling-plan.json
python -m scripts.ci_queue_inventory --repo KAVentures/openworkgraph --active-pages 5 --completed-pages 1 --job-runs 0 --output queue-sample.json
python -m scripts.ci_queue_pressure compare --plan sampling-plan.json --plan-sha256 PLAN_SHA --samples samples.json --output queue-comparison.json
```

Run the inventory command at each declared sampling time, using distinct output names. Each sample record contains side (before or after), slot (one-based), inventory (the original report), and inventory_sha256. Missing, stale, unstable or reused samples cannot silently shrink the comparison denominator. Reported queue totals can remain usable when the individual run enumeration is capped, but only under the explicit stability checks. No atomic cross-state total, queue causation, or runner bill is inferred.

### Operating sequence and capacity decision

1. Keep the existing worker PRs intact; the selected integration candidate and its source-head manifest are separate from routine worker commits.
2. Recompute the exact Git tree audit, check inherited review blockers and inspect any workflow-contract changes. Preserve all acceptance steps and specialized workflows.
3. Use a single private local registry to reserve at most two validation slots. An independent operator decides whether to move a candidate to ready; the registry itself never dispatches CI.
4. Review the exact successful hosted check evidence before any proposed supersession. The dry-run and immediate recheck never cancel anything. Do not treat them as authority to close or merge source PRs.
5. If validation fails, use dependency-preserving failure partitioning; a subset is diagnostic, not permission to launch another wave of PRs.
6. Run the file-sharding pilot only in trusted isolated checkouts. The exact ID union, outcome comparison and database checks supplement rather than replace the required unsharded runs.
7. Collect comparable PR timing cohorts and matched queue-pressure windows. Track all final-head retries, queue wait, observed runner-job duration and merge lead time. Report discarded-head spend separately if needed; the cohort tool does not capture it.
8. Review actual account concurrency limits, runner availability, operating cost, security isolation and billing independently before paying for more capacity. A long queue with high job wait and short execution may suggest capacity constraints, but API snapshots alone cannot establish that diagnosis. Larger runners do not inherently increase the account's concurrency allowance.
9. Keep full-suite acceptance mandatory even if an isolated pilot demonstrates a faster makespan. Do not migrate required checks or use untrusted PR code on privileged persistent runners.

### Local regression scope

The new review tools have focused tests using synthetic API responses, SQLite transactions, real temporary Git repositories and subprocess pytest. The end-to-end CLI regression runs a complete fixture suite twice in one checkout, then executes two shards in separate clones and checks the exact test-ID/outcome union; it also exercises missing shard evidence, append-only report output, dirty checkout refusal and actual synthetic repository database writes. These fixtures do not establish that the full OWG suite is safely shardable or that hosted CI throughput has improved. Full exact-head hosted validation and independent acceptance are still required.
