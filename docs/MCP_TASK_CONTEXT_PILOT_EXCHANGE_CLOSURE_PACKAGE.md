# Managed exchange closure package

The [managed return workflow](MCP_TASK_CONTEXT_PILOT_EXCHANGE_RETURN.md)
imports exact original returned receipts without automatically closing
the exchange. This tool prepares the original independent
[closure](MCP_TASK_CONTEXT_PILOT_BATCH_CLOSURE.md) in a private package
and separately records it in the managed store after explicit approval.

It never invokes a provider, retries an attempt, grades task quality,
changes a source system or grants execution permission.

## Prepare the original terminal exchange

The current managed head must contain an open exchange and no
unfinished export intent. Every selected slot must have a matching
terminal receipt. Pending returns, unimported returns, changed
original response bytes, interrupted slots or unrelated receipt
changes prevent live closure.

Retain the original return directory, complete original per-provider
return declarations and independently retained declaration digests.
The original suite and exact current managed revision digest are
required. Joint-required suites still need the original joint source
registration and local options checker.

```sh
COMMON=(
  --members private-members
  --suite private/suite.json
  --suite-sha256 "$SUITE_PIN"
  --store private-managed-exchanges
  --bundle private-closure-package
  --confirm-local
)
python -m evals.task_context_pilot_exchange_closure_package prepare \
  "${COMMON[@]}" --head-sha256 "$OPEN_HEAD_PIN" \
  --returns private-batch-returns \
  --declarations private/final-declarations.json \
  --declaration-pins private/declaration-pins.json
```

Preparation independently recomputes the original live managed return
preflight and original closure. The closing preflight digests must
match, and every original selected slot must be imported exactly.
It writes a new exclusive private directory, disjoint from the store,
original workspaces, all retained exchange custody and return files.

The package contains exactly:

| File | Purpose |
| --- | --- |
| declarations.json | Canonical complete original return declarations |
| declaration-pins.json | Exact independently retained declaration digests |
| closed.json | Complete original independently recomputed closure |
| closure-entry.json | Original managed closure index entry with absolute local paths |
| closure-package.json | Receipt binding the original managed parent, closure, declaration pins and path custody |

The original returned response files stay at their retained location.
The package is not a self-contained export archive. Do not move its
directory or the original response files after preparing the package:
its path custody is part of the approval.

Preparation does not modify the managed revision chain or import
anything. The original exchange remains open. Retain the printed
package digest independently and inspect the actual retained report
before approving closure. Terminal receipts include actual terminal
failures and timeouts, not only completed responses.

## Verify and approve recording

```sh
python -m evals.task_context_pilot_exchange_closure_package verify-open \
  "${COMMON[@]}" --head-sha256 "$OPEN_HEAD_PIN" \
  --package-sha256 "$PACKAGE_PIN"
```

The verifier reopens the original current head, checks all original
exchange and return artifacts, and recomputes every saved package
file. Any changed original receipt, file, path, digest or live
baseline prevents approval.

```sh
python -m evals.task_context_pilot_exchange_closure_package record-approved \
  "${COMMON[@]}" --head-sha256 "$OPEN_HEAD_PIN" \
  --package-sha256 "$PACKAGE_PIN"
```

The command acquires the original cooperative local store mutation
lock. It independently recomputes the approved original package
and records the original exact closure using the existing managed
revision contract. Only the original final open exchange is closed.
It prints the new managed head digest. Retain that digest
independently and use it for subsequent operations.

No approval is inferred from preparation or a terminal return
receipt. The same package cannot close another exchange or be
recorded against a stale head. No provider request is sent.

The package writes and managed revision write are separate
filesystem operations, not a distributed or atomic transaction.
If interrupted, preserve every retained artifact. An incomplete
package cannot be approved. If the managed revision was written,
verify it before accepting a new independently retained head.
A stale lock requires separate operator investigation, not
automatic removal.

## Historical verification

After recording, the original live closure baseline may legitimately
change as other managed exchanges are collected. Do not reuse the
open verification or import path to inspect an earlier closure.

```sh
python -m evals.task_context_pilot_exchange_closure_package verify-recorded \
  "${COMMON[@]}" --head-sha256 "$CURRENT_HEAD_PIN" \
  --package-sha256 "$PACKAGE_PIN"
```

This checks the exact current managed revision chain, original
parent revision and immediate recorded closure revision. The exact
original custody entry must survive in the current head. It
independently reverifies the original closed exchange using the
historical verifier, checks every package artifact, and rechecks
the current managed ledger and inventory.

For the original complete review-ready member layout add
--review-ready. This historical verification does not reopen the
exchange, permit another import, or establish a trusted timestamp.
The original historical interruption declarations remain declarations.

Once the managed exchanges are closed, the
[history bundle](MCP_TASK_CONTEXT_PILOT_EXCHANGE_HISTORY_BUNDLE.md)
can project their exact original custody into the original receipt
acceptance and delivery handoff. No original quality, safety,
relevance, source or operational-control gate is replaced.

All original packages, declarations, paths, digests and response
files remain private. A favorable closure is evidence of exact
local receipt custody, not provider transmission, reviewer identity,
permission, actual business success or deployment readiness.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_exchange_closure_package.py \
  tests/test_task_context_pilot_exchange_return.py \
  tests/test_task_context_pilot_exchange_store.py
```

Tests cover explicit separate approval, terminal-only closure,
changed artifacts and stale heads, mandatory joint registration,
historical verification after another exchange, original history
bundle interoperability and the complete CLI.
