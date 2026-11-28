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
