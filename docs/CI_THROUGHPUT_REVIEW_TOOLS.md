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
