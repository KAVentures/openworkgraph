# Single-operator matched exchange ledger (#1663)

This local tool coordinates the original [matched batch planner](MCP_TASK_CONTEXT_PILOT_BATCH_PLANNER.md)
and [closed exchange verification](MCP_TASK_CONTEXT_PILOT_BATCH_CLOSURE.md).
It keeps an explicitly declared sequence of original exports and their
independent closures. It never invokes an AI provider, changes a receipt,
retries an interrupted operation, or grants execution permission.

The original live importer requires its baseline to remain intact:
unrelated attempts and changes in interruptions can invalidate a pending
exchange. For that reason this ledger permits only one open exchange at
a time, even if a proposed subsequent batch has disjoint selected slots.

## Initialize an explicitly declared ledger

Use the original immutable suite and private member workspaces. Joint
source registration remains mandatory for joint-required suites. Retain
the independent original suite digest.

```sh
COMMON=(
  --members private-members
  --suite private/suite.json
  --suite-sha256 "$SUITE_PIN"
  --confirm-local
)
python -m evals.task_context_pilot_exchange_ledger initialize \
  "${COMMON[@]}" --next-ledger private/ledger-0.json \
  --next-index private/index-0.json
```

This writes an empty declared ledger and index, each to an exclusive
new private file. The printed digest binds the declared ledger. It does
not prove that no external provider request or other export exists.
Before starting, reconcile any existing outstanding requests and exports
with the actual operator. Do not initialize a new empty ledger to bypass
a previous outstanding export.

Retain the latest approved ledger digest independently. Keep every
original revision and index. These are explicit local declarations:
there is no automatic discovery of all external exports, trusted
chronology, distributed lock, or prevention of another operator using
an older ledger. Coordinate a single operator and always use the latest
retained revision. Do not run these commands concurrently.

## Inspect current exchange custody

```sh
STATE=(
  --ledger private/ledger-0.json
  --ledger-sha256 "$LEDGER_PIN"
  --index private/index-0.json
)
python -m evals.task_context_pilot_exchange_ledger audit \
  "${COMMON[@]}" "${STATE[@]}" --output private/ledger-audit-0.json
```

The audit independently verifies every declared export and closure.
All earlier closed receipt digests must survive in later baselines,
and selected slots cannot appear in multiple declared exchanges.
The current attempt inventory is independently checked. The report
provides exact status counts and slot references for the open exchange,
if any.

| State | Meaning |
| --- | --- |
| outstanding_no_local_receipts | Export retained; none of its selected slots has a terminal receipt |
| partially_returned | At least one selected terminal receipt and at least one missing |
| terminal_awaiting_independent_closure | Every selected slot is terminal, but no original closure has been recorded |
| live_baseline_conflict_requires_review | Unrelated terminal receipt or changed interruption population conflicts with the original live baseline |
| independently_closed | Original closure and exact retained returns independently reverified |

An interrupted selected attempt conflicts with the original live
baseline and is explicitly listed in the disposition counts and
new-interruption IDs. The audit never treats a missing local receipt
as evidence that the external request was not transmitted.

Retain the printed audit digest independently before approving a
subsequent export. An audit is valid for the exact current inventory,
not for a future state.

## Export the next matched batch

Prepare an original planner preview for the desired fold and resource
budgets. The ledger export uses that exact independently approved
preview; it does not select new slots on its own.

```sh
python -m evals.task_context_pilot_exchange_ledger export-next \
  "${COMMON[@]}" "${STATE[@]}" \
  --audit-sha256 "$AUDIT_PIN" --exchange-id development-1 \
  --preview private/next-batch-preview.json --preview-sha256 "$PREVIEW_PIN" \
  --exchange private-exchange-development-1 \
  --next-ledger private/ledger-1.json --next-index private/index-1.json
```

The command refuses an open declared exchange, changed approved
audit, invalid preview, changed inventory, duplicate exchange
identifier, or overlapping protected custody. It exports the original
matched request files and immutable original return template.
It then creates the next explicit ledger/index revision, retaining
all original earlier references and the new exchange as open.
Retain the printed new ledger digest and use the new revision
in future commands.

An export and its new ledger/index are not an atomic filesystem
transaction. If interrupted after creating any output, preserve
the partial artifacts. Do not resend requests or create a fresh
empty ledger; inspect the original artifacts, establish exact custody
and coordinate a deliberate recovery before continuing.

## Return, independently close, and record

Use the original matched batch return preflight and import. Retain
every exact returned artifact and completed declaration with its
independent digest. Use the original closure tool to create an
independent closing report. A terminal receipt is not a successful
task. Do not fabricate responses or failures to obtain closure.

Create a private closure-entry JSON object with exactly these path keys:

```json
{
  "exchange": "/private/exchange-development-1",
  "returns": "/private/development-1-returns",
  "declarations": "/private/development-1-declarations.json",
  "declaration_pins": "/private/development-1-declaration-pins.json",
  "closed": "/private/development-1-closure.json"
}
```

These paths are illustrative. The exchange must be the same original
directory as in the open ledger revision. All original closure inputs
must independently reverify. An index entry for an open exchange instead
has null for each of the four closure-related fields.

```sh
STATE=(
  --ledger private/ledger-1.json
  --ledger-sha256 "$LEDGER_1_PIN"
  --index private/index-1.json
)
python -m evals.task_context_pilot_exchange_ledger record-closure \
  "${COMMON[@]}" "${STATE[@]}" \
  --closure-entry private/development-1-closure-entry.json \
  --closed-sha256 "$INDEPENDENT_CLOSURE_PIN" \
  --next-ledger private/ledger-2.json --next-index private/index-2.json
```

This verifies the exact original closure and creates a new revision
of the ledger with the final exchange closed. It does not create
the closure, rewrite the prior ledger or mutate the workspace.
Only now may the next exchange be exported under the declared
ledger. If baseline conflict or missing evidence makes the original
closure impossible, stop and investigate rather than bypassing it.

## Audit after evaluation

For the complete original review-ready member layout add --review-ready
to the audit command. To reproduce an audit use --verify-report in
place of --output, with its exact original ledger, index and current
inventory. A changed inventory produces a different report.
Retain prior audits rather than editing them.

Closed entries use the same path layout as the original history
audit. Once all declared exchanges are closed, use the original
history audit and receipt-custody acceptance to reconcile complete
planned populations and independently reviewed original decisions.
The ledger itself does not attest that every export was declared,
that a provider received an actual request, that a business outcome
occurred, or that deployment is ready.

All ledger, index, request, return and audit artifacts remain private.
Slot identifiers and digests can be sensitive even without content.
Use sequential local reads with no concurrent writer.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_exchange_ledger.py \
  tests/test_task_context_pilot_batch_planner.py \
  tests/test_task_context_pilot_batch_closure.py
```

Synthetic tests cover sequential approved exports and independently
verified closures, partial receipts, unrelated receipt and interruption
conflicts, exact original digests, changed exports, mandatory joint
scope and CLI reproduction.
