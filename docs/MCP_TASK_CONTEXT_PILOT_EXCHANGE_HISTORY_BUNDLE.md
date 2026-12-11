# Managed closed-exchange history bundle

The [managed exchange store](MCP_TASK_CONTEXT_PILOT_EXCHANGE_STORE.md)
keeps the original approved matched exports and independently verified
closures. This tool projects its exact current closed head into the
existing [history audit](MCP_TASK_CONTEXT_PILOT_BATCH_HISTORY.md) and
[receipt acceptance](MCP_TASK_CONTEXT_PILOT_HISTORY_ACCEPTANCE.md) input
formats. No additional closure, result, or authorization is created.

## Preconditions

Retain the original immutable suite and independently retained current
managed revision digest. The store must contain at least one independently
closed exchange, no open exchange, and no unfinished export intent.
Every original exchange and closure must reproduce from its original
private artifacts. A joint-required suite still requires its original
joint source registration and local options checker.

Close an outstanding exchange through the original importer, independent
closure and managed record-closure workflow. If an export is interrupted,
use the original managed recovery path. Do not remove pending evidence
or manufacture terminal receipts to satisfy this precondition.

## Export the exact original history inputs

```sh
COMMON=(
  --members private-members
  --suite private/suite.json
  --suite-sha256 "$SUITE_PIN"
  --store private-managed-exchanges
  --head-sha256 "$HEAD_PIN"
  --bundle private-managed-history
  --confirm-local
)
python -m evals.task_context_pilot_exchange_history_bundle export "${COMMON[@]}"
```

The destination must be a new exclusive private directory, disjoint
from the managed store, original workspaces, exports, returns and
retained closure inputs.

The program validates the exact managed revision chain, independently
reverifies every declared closure, and runs the original history
audit with exactly the original ledger order and closure index. Its
member inventory digests must match those of the managed inspection.
It repeats the original inspection to detect ordinary changes during
the sequential reads.

The bundle contains exactly:

| File | Purpose |
| --- | --- |
| history-specification.json | Original ordered closed-exchange history specification |
| closure-index.json | Original exact private closure index |
| history-review.json | Complete recomputed original history audit |
| history-bundle.json | Projection receipt binding the managed head, original spec, index and audit digests |

The closure index retains absolute local paths to original evidence.
It is not a self-contained archive or a transfer package. Preserve the
original evidence and its independent digests. The report includes
original untracked receipt and interruption counts even when unfavorable.

Retain the printed managed history bundle digest independently. The
receipt also provides the original history specification digest and
history-review digest required by the original acceptance tool.

## Continue the original receipt acceptance

Use the generated history-specification.json and closure-index.json
with the original receipt-acceptance CLI. Pass the original history
specification and original history-review digests from the bundle receipt.
The independently retained pre-attempt history policy and full original
suite review digest are still required. For joint-required evaluation,
retain every original source document and assignment digest.

The same files can be used as inputs to the
[delivery handoff](MCP_TASK_CONTEXT_PILOT_DELIVERY_HANDOFF.md).
No original output, relevance, safety, source or operational-control
gate has been replaced.

Closed managed exchanges do not prove that all planned slots were
collected. Other attempts may be missing, interrupted, or outside the
declared history. Those deficiencies remain visible in the original
history and acceptance results. Even a favorable history audit is
not proof of model invocation, chronology, business outcomes or
deployment readiness.

## Verify the exact bundle

```sh
python -m evals.task_context_pilot_exchange_history_bundle verify \
  "${COMMON[@]}" --bundle-sha256 "$MANAGED_HISTORY_BUNDLE_PIN"
```

Verification reopens the current exact managed head, original closures
and attempt inventory. Every saved file must equal the exact
recomputed canonical bytes. The independent bundle digest must match.

For the complete review-ready member layout add --review-ready.
Changed receipt inventory or a later managed revision requires a new
deliberate export, not modification of the original bundle. Preserve
earlier bundles. These sequential local checks are not an atomic
filesystem snapshot, trusted timestamp or external activity ledger.

Keep the bundle private: its paths, slot IDs and digests can be
sensitive. The tool performs no provider invocation, source write,
receipt import, retry, cleanup or deployment.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_exchange_history_bundle.py \
  tests/test_task_context_pilot_exchange_store.py \
  tests/test_task_context_pilot_history_acceptance.py
```

Tests include original receipt acceptance interoperability, incomplete
and untracked receipt coverage, current interruptions, pending or open
exchange refusal, altered original files, changed inventory, stale
managed head, joint scope and exact CLI report verification.
