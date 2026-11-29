# Close and independently verify matched batch exchanges (#1663)

This local tool extends the
[matched batch planner](MCP_TASK_CONTEXT_PILOT_BATCH_PLANNER.md)
and original [matched exchange](MCP_TASK_CONTEXT_PILOT_SUITE_BATCH.md).
It creates a pinned closure record only after every selected slot has
an exact terminal receipt and the original live import contract still
reproduces. A separate read-only historical verification can later
check that same closure after unrelated batches have been collected.

It does not retry, repair, import, invoke providers or change the
original live verifier's receipt-baseline restrictions.

## Close a completely returned exchange

Keep the original immutable planner exchange directory, original
independent preview and export digests, exact return files and
completed per-member declarations. Retain every original independent
declaration digest. Complete the original batch preflight and import.
All selected slots across every declared provider must have a matching
terminal receipt. Pending returns cannot be closed.

A terminal receipt may describe a completed response, failure or
timeout; terminal does not mean business success. Do not fabricate
failures to satisfy the closure gate. Retain actual attempted outcomes.

Use the original frozen suite and member directories:

```sh
COMMON=(
  --members private-unified-bundle/members
  --suite private-unified-bundle/suite.json
  --suite-sha256 "$SUITE_PIN"
  --exchange private-next-exchange
  --preview-sha256 "$PREVIEW_PIN"
  --export-sha256 "$PLANNER_EXPORT_PIN"
  --returns private-batch-returns
  --declarations private/completed-declarations.json
  --declaration-pins private/declaration-pins.json
  --confirm-local
)
python -m evals.task_context_pilot_batch_closure close \
  "${COMMON[@]}" --output private/closed-batch.json
```

The close command verifies the exact original live planner export,
original suite batch, returned artifact population and receipt
inventory. It recomputes the original final import preflight and
requires all selected receipts to match their declared outcomes.
It also verifies that the historical reconstruction reproduces the
same result before writing the new exclusive report.

Retain the printed closure digest independently. Keep the report
and all original artifacts in private custody. The report includes:

- original suite, planner preview, exchange and batch digests;
- original closing suite preflight digest;
- each member's exact baseline and closing inventory digests;
- each selected terminal slot, declared status and receipt digest;
- original baseline interrupted slot IDs, if any;
- total retained response bytes.

The report does not include response contents, review keys, source
text, or declared permissions. Digests and identifiers can still
be sensitive. Its independently retained digest does not establish
a trusted date or authenticate the original operator.

The closing command refuses unrelated later attempts. Close the
batch before collecting a subsequent batch, rather than fabricating
a closure after the original live baseline has changed.

## Verify the original closure after collecting another batch

```sh
python -m evals.task_context_pilot_batch_closure verify \
  "${COMMON[@]}" --closed private/closed-batch.json \
  --closed-sha256 "$CLOSED_BATCH_PIN"
```

The historical verifier independently validates the immutable original
batch against the original workspace plan and exact prepared requests.
It requires every original baseline terminal receipt to remain intact
and every selected receipt to match the exact original returned bytes
and declaration. It projects those receipts, rows and snapshots from
the validated current inventory into the original closing inventory.
Unrelated later receipts are not included in that projection.

The original baseline interrupted slot IDs are retained declarations
from the original frozen batch. A historical check cannot re-observe
their past presence; their current absence or later resolution does
not certify how or when they changed. The closure explicitly does
not attest historical interruptions.

The reconstructed original closing preflight, exact export artifacts
and original closure must match the independently retained closure
digest and exact saved report bytes. If an original baseline or
selected receipt is missing, modified, or inconsistent with retained
returns, historical verification refuses.

For the complete review-ready member layout add --review-ready to
the historical verification command. Joint-required suites still
require exact original joint source registration and local options
validation. Neither closure nor verification independently grades
output quality or checks live business outcomes.

This separate historical path does not relax the original live
batch preflight/import restrictions. Do not use a historical report
to resume importing old attempts. The original live verifier will
still reject unrelated receipts or interruptions introduced after
its baseline. Do not use the report as permission to resend requests.

All checks are local sequential reads, not an atomic filesystem
snapshot. Keep originals immutable and avoid concurrent writes.
No provider transmission, execution order, historical interruption,
business outcome, authorization or deployment readiness is attested.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_batch_closure.py \
  tests/test_task_context_pilot_batch_planner.py \
  tests/test_task_context_pilot_suite_batch.py \
  tests/test_task_context_pilot_batch.py
```

Tests cover two sequential exchanges, terminal timeouts, pending
and unimported return refusal, exact original live import behavior,
changed original bytes, missing selected or baseline receipts,
original interrupted declaration handling, joint scope, and exact
CLI closure reproduction.
