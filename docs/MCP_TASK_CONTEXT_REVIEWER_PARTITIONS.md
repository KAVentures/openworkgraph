# Coordinator partitioned task-context human review (#1663)

This workflow extends the [offline reviewer package](MCP_TASK_CONTEXT_REVIEWER_PACKAGE.md)
for larger single-review pilot sessions. It divides the exact frozen opaque
review packet among declared reviewers, distributes reviewer-only subsets,
and merges full returned judgment arrays in the exact original order.

This is single-review assignment, not inter-rater reliability or independent
dual review. The original dual-review roster and third-person adjudication
remain unchanged. Do not use partitioning to bypass a required dual-review
session. The original single-review quality, cost, safety and stratum gates
are still recomputed after merging. No model invocation, business action,
deployment permission, authenticated identity or verified independence
is provided.

## Prepare and freeze the assignment

Create the original workspace review session in single mode, inspect
the approved materials, and retain the independent key and session
digests. The coordinator must keep the original private key separate
from all reviewer packages.

The partition tool uses the exact original packet and private session.
It refuses a changed attempt inventory, changed original packet, changed
private key, or changed session. It also refuses assigning an entry to
the declared ground-truth reviewer for its original case (including
case-insensitive ID aliases). This is only a comparison of declared
opaque IDs, not authentication.

The examples use a shell array for the common arguments:

```sh
COMMON=(
  --workspace private-workspace
  --workspace-sha256 "$WORKSPACE_PIN"
  --packet reviewer/packet.json
  --key coordinator/key.json --key-sha256 "$KEY_PIN"
  --session coordinator/session.json --session-sha256 "$SESSION_PIN"
  --confirm-local
)
python -m evals.task_context_reviewer_partitions template \
  "${COMMON[@]}" --output private/assignment-template.json
```

The template contains one row for every opaque review ID in the exact
original packet order. Set each reviewer_id to the assigned opaque
reviewer identifier; never modify the review IDs. Example excerpt:

```json
{
  "review_id": "0123456789abcdef0123456789abcdef",
  "reviewer_id": "reviewer_03"
}
```

Use one to 128 distinct reviewer IDs, safe for local filenames and
case-insensitively distinct. Each original entry must be assigned exactly
once. Empty packets use the original explicit empty submission; no
partition is needed. The plan does not choose reviewers, infer workload
balance or authenticate reviewer identity. Ensure the assignment is
appropriate and independently reviewable before freezing it.

```sh
python -m evals.task_context_reviewer_partitions freeze \
  "${COMMON[@]}" --specification private/assignments.json \
  --output private/partition.json
```

Retain the printed partition digest independently. The plan records
the exact original packet/session/key/attempt inventory fingerprints,
criteria, complete assignments, reviewer subset fingerprints and
entry counts. Keep it in coordinator custody, not reviewer custody.

## Export and distribute authorized subsets

```sh
python -m evals.task_context_reviewer_partitions export-packages \
  "${COMMON[@]}" --partition private/partition.json \
  --partition-sha256 "$PARTITION_PIN" \
  --output private/reviewer-packages --receipt private/package-receipt.json
```

Use a new private package directory and separate new receipt file.
Every reviewer receives only their assigned entries in original order,
in a verified reviewer-only ZIP named by assigned opaque ID. The
subsets retain exact task, rubric and output content and the original
opaque identifiers. No private key, full assignment table, other
reviewer IDs or source evidence is inside the package.

The private receipt records every package, packet and packet-file
digest and count. Independently retain the exact receipt and package
digests. Distribute each package only to its authorized reviewer;
this tool does not send files. Use the existing offline reviewer
instructions. Reviewers must inspect their assigned packet and return
a completed final judgment array, not a draft envelope.

An interrupted export may leave a partially created directory.
Investigate and choose a new directory rather than silently
overwriting existing reviewer packages.

## Merge returned submissions

Retain every exact returned judgment file in a separate private
directory. Name each file by its assigned reviewer ID followed by
.json. Retain the SHA-256 of each original returned file byte-for-byte,
independently of the directory copy. Supply a JSON object mapping
reviewer IDs to these exact file digests, for example:

```json
{
  "reviewer_01": "ACTUAL_SHA256_OF_ORIGINAL_RETURNED_FILE",
  "reviewer_03": "ACTUAL_SHA256_OF_ORIGINAL_RETURNED_FILE"
}
```

All fingerprints above are placeholders. Do not replace expected
digests to conceal unexpected file changes.

```sh
python -m evals.task_context_reviewer_partitions merge \
  "${COMMON[@]}" --partition private/partition.json \
  --partition-sha256 "$PARTITION_PIN" \
  --submissions private/returned-grades \
  --submission-pins private/returned-file-pins.json \
  --output private/merged-reviews.json --receipt private/merge-receipt.json
```

The tool checks the original frozen workspace/session, exact original
review population, each returned file digest and assigned reviewer
ID, and the complete subset judgment fields. It refuses missing or
extra files, incomplete or duplicate judgments, cross-subset IDs,
and changed independent digests. The original full packet order is
restored without altering reviewer judgments. The tool repeats
inventory checks but cannot guarantee atomic filesystem custody.

The merged judgment array is accepted by the existing single-review
workspace workflow. The private merge receipt records the exact
returned file and normalized submission fingerprints, complete
merged digest, and explicit verification limitations. Retain the
original independent returned files, the partition plan and receipts
for audit.

Do not mistake successful merge for a favorable pilot result. Run
the original workspace review against the original retained attempt
outputs and costs, then any required joint source-evidence, provider
suite and handoff gates. The partition workflow cannot establish
reviewer independence, blinding, actual business outcomes, or
deployment authority.

## Regression

```sh
python -m pytest -q tests/test_task_context_reviewer_partitions.py \
  tests/test_task_context_reviewer_package.py \
  tests/test_task_context_pilot_workspace_review.py
```

Tests cover exact subset coverage, private-data exclusion, original
review integration, dual-roster refusal, altered file and reviewer
identities, and the complete local coordinator CLI.
