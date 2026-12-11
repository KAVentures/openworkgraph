# Matched pilot batch planner (#1663)

This local operator workflow proposes complete matched attempt blocks and
exports an approved original batch. It complements
[unified preparation](MCP_TASK_CONTEXT_PILOT_PREPARATION.md) and the existing
[matched batch exchange](MCP_TASK_CONTEXT_PILOT_SUITE_BATCH.md).

A block is one original case and replicate, across control, observed and
augmented and across every declared provider. A proposed block is never
split to satisfy a budget. A local missing receipt is not evidence that
an AI request was never sent. This tool is not a reservation service, a
provider client, an automatic scheduler or an execution authority.

## Prepare the original suite

Use the original finalized member workspaces and frozen matched suite.
Joint-required suites still need the exact original source registration
and local options checker. Keep all original inputs and independently
retained suite digest.

Create a private scheduling specification with the exact fields below:

```json
{
  "format": "openworkgraph.task-context-batch-planner-spec.v1",
  "suite_sha256": "ACTUAL_ORIGINAL_SUITE_DIGEST",
  "fold": "development",
  "max_blocks": 4,
  "max_provider_slots": 48,
  "max_request_bytes": 4194304,
  "max_member_request_bytes": 2097152
}
```

The digest is a placeholder and all limits are illustrative. Choose an
explicit original development or holdout fold. Use positive integer
limits, not floating-point or boolean values. A maximum of 42 blocks
is permitted (126 matched arm/replicate tuples), subject to the original
128-tuple and 512-provider-slot batch limits, total 128 MiB request
budget and per-member 64 MiB request budget. A provider-slot budget
must fit at least one full block. More restrictive byte budgets may
result in no selected blocks.

A byte budget measures exact retained prepared request bytes including
replicate copies. It is not a token budget, cost estimate, or proof
of actual provider input usage.

## Preview the next batch

```sh
COMMON=(
  --members private-unified-bundle/members
  --suite private-unified-bundle/suite.json
  --suite-sha256 "$SUITE_PIN"
  --confirm-local
)
python -m evals.task_context_pilot_batch_planner preview \
  "${COMMON[@]}" --specification private/scheduling-spec.json \
  --output private/next-batch-preview.json
```

The planner reopens the original suite, every member's exact workspace
request bytes and attempt inventory. It enumerates every case/replicate
block in the order of the earliest original slot in the first member.
This is a deterministic local selection rule, not evidence that this
was or will be the order of actual provider execution.

The preview includes all original blocks, their exact status counts and
request byte accounting. It classifies each block as:

| State | Meaning |
| --- | --- |
| eligible | Every original arm and member slot has a missing local receipt |
| terminal | Every original slot has a terminal receipt, including failures |
| mixed_requires_review | Some slots are missing and others are terminal |
| interrupted_requires_review | At least one original slot is interrupted |

Within the selected fold, a deterministic first-fit scan proposes eligible
complete blocks until the explicit budgets are reached. A larger block
that does not fit is not split. Later smaller blocks may fit. The report
distinguishes a block that cannot fit even alone from a block skipped
because the current batch budget is exhausted. It also retains blocks
in the other fold, without selecting them.

Mixed and interrupted blocks require explicit review using the original
attempt collection procedures. The planner does not automatically retry,
delete, repair or fill missing slots within such blocks. A terminal
receipt is not an independently verified successful task.

If the proposed selection is empty, do not export an empty batch.
Inspect the dispositions and resolve any real blockers. Changing the
declared fold or budget requires a deliberate new preview.

Retain the printed preview digest independently. Inspect the proposal
and reconcile any outstanding exports and external provider attempts
before approving it. Two operators can generate overlapping previews;
the tool does not reserve a slot or coordinate concurrent operators.

## Export the approved original batch

```sh
python -m evals.task_context_pilot_batch_planner export \
  "${COMMON[@]}" --preview private/next-batch-preview.json \
  --preview-sha256 "$PREVIEW_PIN" \
  --exchange private-next-exchange
```

The exact preview is recomputed against the current original inventory.
An inventory change, even outside the selected block, requires a new
preview. The original matched-batch freeze checks each selected slot
and original per-member request bytes. The export is written to a
new exclusive private directory:

```text
private-next-exchange/
  preview.json
  suite-batch.json
  export-receipt.json
  returns-template.json
  planner-export.json
  requests/
    provider_a/
      <original-slot-id>.request
    provider_b/
      <original-slot-id>.request
```

Retain the printed planner export digest and original suite batch digest
independently. The private template is an immutable starting point,
not a completed return declaration. Do not edit the exchange template
in place. Copy it to a new authorized private return declaration file,
complete the exact retained results under the original batch procedure,
and retain each completed member declaration's independent digest.

If an export is interrupted, the exclusive directory may remain
partially populated. Inspect and preserve relevant failure evidence.
Do not silently overwrite an approved artifact. The operation is not
an atomic transaction or a distributed reservation.

## Verify the exchange and collect results

```sh
python -m evals.task_context_pilot_batch_planner verify \
  "${COMMON[@]}" --exchange private-next-exchange \
  --preview-sha256 "$PREVIEW_PIN" \
  --export-sha256 "$PLANNER_EXPORT_PIN"
```

This reopens the exact original frozen batch, independently retained
preview and export digest, request inventory, export receipt and
unmodified return template. It verifies exact prepared request bytes.
It does not prove that the requests were transmitted or executed in
order.

Use the original matched batch preflight and import tools, with
private-next-exchange/suite-batch.json and
private-next-exchange/requests as the original batch and request
directory. Store return artifacts and completed declarations outside
the immutable exchange. The original per-provider declaration pins
and independently retained import preflight digest remain mandatory.

Verification is valid while the original batch baseline and its
selected receipts remain consistent. Once unrelated attempts are
added, the original exchange verifier refuses rather than becoming a
historical proof of arbitrary later state. Retain the original exchange
and review receipts separately for historical custody.

When the batch is closed and outstanding requests are reconciled,
generate a new preview against the current exact suite state. No
automatic provider calls, retries, source reads, quality review,
deployment or business actions occur.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_batch_planner.py \
  tests/test_task_context_pilot_suite_batch.py \
  tests/test_task_context_pilot_batch.py
```

Synthetic tests cover exact complete blocks, fold and byte budgets,
terminal/mixed/interrupted dispositions, stale preview refusal,
private export, original preflight/import interoperability, joint-required
scope, altered artifacts and complete CLI verification.
