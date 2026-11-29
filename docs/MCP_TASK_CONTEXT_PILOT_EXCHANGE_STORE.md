# Managed local matched-exchange custody

The [exchange ledger](MCP_TASK_CONTEXT_PILOT_EXCHANGE_LEDGER.md) requires an
operator to retain the latest independently pinned declaration. The managed
store adds a local revision chain, exclusive cooperative mutation lock, and
an export intent written before the original planner writes request artifacts.

This is an optional local operator tool. It does not replace the original
matched suite, planner, return preflight/import, closure, history acceptance,
or operational delivery handoff. It does not call an AI provider.

## Initialize

Use the original immutable suite and private member workspaces. Joint-required
suites still need the exact original joint source registration and local
options checker.

```sh
COMMON=(
  --members private-members
  --suite private/suite.json
  --suite-sha256 "$SUITE_PIN"
  --store private-managed-exchanges
  --confirm-local
)
python -m evals.task_context_pilot_exchange_store initialize "${COMMON[@]}"
```

The destination must be a new private directory, disjoint from workspaces
and other protected custody. The tool writes genesis revision 000000.json
and prints its digest. Retain the current head digest independently.
An empty ledger does not prove that there are no external requests or
exports. Reconcile all outstanding activity before initializing.

The store contains:

```text
private-managed-exchanges/
  revisions/
    000000.json
    000001.json
    ...
  intents/
    000001.json
    ...
```

A revision contains the full original ledger and private path index,
sequence, parent revision digest, transition, and associated intent digest
where applicable. Every revision and intent uses canonical private JSON
with an exact digest. The chain must remain contiguous. Existing records
are never rewritten or removed. The store is bounded to 512 revisions and
64 MiB total retained revision and intent records; the original ledger
also limits the number of exchanges. The export path checks record capacity
before writing an intent.

The store uses a cooperative exclusive local directory lock during mutation.
All participating operators must use the same local store. It is not a
distributed lock, does not cover external provider activity or other
workspace tools, and does not prevent deliberate rollback or external
filesystem tampering. Retaining the head digest independently is essential.

## Inspect and approve a current export

```sh
python -m evals.task_context_pilot_exchange_store inspect \
  "${COMMON[@]}" --head-sha256 "$HEAD_PIN" --output private/store-status.json
```

Inspect validates the complete revision chain and original ledger against
the current exact exchange and receipt artifacts. It distinguishes an
outstanding exchange, pending export intent, and closed exchange history.
It will not claim that a missing receipt means a request was never sent.

The report contains the original ledger audit and its digest, an exact
pending intent when applicable, and whether a further export is permitted
under the managed store. Preserve the audit digest independently before
approving the original planner preview.

```sh
python -m evals.task_context_pilot_exchange_store export-next \
  "${COMMON[@]}" --head-sha256 "$HEAD_PIN" \
  --audit-sha256 "$LEDGER_AUDIT_PIN" --exchange-id development-1 \
  --preview private/next-batch-preview.json --preview-sha256 "$PREVIEW_PIN" \
  --exchange private-exchange-development-1
```

The command acquires the exclusive local lock, verifies the independently
retained current head, checks the ledger audit and original approved
preview, and refuses an outstanding exchange or unfinished intent.
It records the new intent before the original planner creates request
artifacts. Once the original export is verified, it appends the next
revision and prints the new head digest. Retain it independently and use
it for subsequent operations.

Only one exchange may remain open. No automatic provider execution,
retry, cleanup or selection change occurs.

## Return and close

Use the original batch preflight/import and independent closure tools.
Prepare the original closure entry with canonical absolute local paths
to the exchange, returns, completed declarations, declaration pins,
and closed report. The format is the same as the original ledger's
closure entry.

```sh
python -m evals.task_context_pilot_exchange_store record-closure \
  "${COMMON[@]}" --head-sha256 "$HEAD_PIN" \
  --closure-entry private/closure-entry.json --closed-sha256 "$CLOSURE_PIN"
```

The command verifies the exact original closure and appends a revision
that closes only the original final open exchange. It does not create
the closure or modify any prior revision, request or receipt.

## Interruption and recovery

The intent and revision writes are exclusive and individually durable
file writes, not an atomic transaction across the workspace, request
directory and store. A process or machine failure may leave partial
files. The store fails closed on an invalid revision or intent, a missing
record, or an unfinished intent.

If the process was killed while holding the lock, stop all participating
processes and independently establish that no writer remains before an
operator manually resolves the stale lock. No tool automatically breaks
the lock, uses a timeout to assume ownership, or deletes incomplete files.
Do not start a new store to bypass the pending operation.

When an original export finished but the next revision did not, inspect
the exact pending intent, independently retain its digest and the original
completed planner export digest, and ensure the original approved audit
and request inventory are unchanged. Then explicitly adopt the exact
completed export:

```sh
python -m evals.task_context_pilot_exchange_store recover-export \
  "${COMMON[@]}" --head-sha256 "$HEAD_PIN" \
  --intent-sha256 "$INTENT_PIN" --export-sha256 "$EXPORT_PIN"
```

Recovery verifies the original approved preview, complete immutable export
and original audit before appending the missing revision. It never writes
new request files or calls a provider. It refuses altered or partial
exports and changed receipt inventories.

If no destination exists and the original audit is unchanged, an operator
may explicitly record abandonment:

```sh
python -m evals.task_context_pilot_exchange_store abandon-unwritten \
  "${COMMON[@]}" --head-sha256 "$HEAD_PIN" --intent-sha256 "$INTENT_PIN"
```

This does not prove that an external request was never sent or an artifact
never existed. It requires the operator to review the circumstances; the
original intent remains retained. If the destination exists, even partially,
the command refuses. Preserve partial artifacts and obtain independent
review instead of deleting them to obtain a favorable state.

If the latest revision was fully written but its digest was not returned,
inspect the exact private revision and verify the original chain and
associated artifacts before independently accepting the new head. The
tool will not silently accept the previous stale digest.

## Historical and final review

Use inspect with --review-ready for the original complete review-ready
member layout. Use --verify-report in place of --output to verify an exact
current saved report. Reports from an earlier receipt population are not
current; preserve them rather than overwrite them.

The managed store provides the latest original ledger and path index in
its final revision. Once all exchanges have been independently closed,
the original history acceptance and delivery handoff still apply. No
receipt coverage, revision chain, or local lock establishes independent
business outcomes, provider transmission, reviewer identity, permission
or deployment readiness.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_exchange_store.py \
  tests/test_task_context_pilot_exchange_ledger.py \
  tests/test_task_context_pilot_batch_closure.py
```

Tests cover stale head rejection, sequential revisions, lock conflicts,
interruption before export, completed-export adoption, partial artifact
preservation, unchanged-inventory abandonment, record capacity, joint
scope and CLI report reproduction.
