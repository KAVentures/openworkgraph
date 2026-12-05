# Managed return preflight and receipt import

This wrapper connects the [managed exchange store](MCP_TASK_CONTEXT_PILOT_EXCHANGE_STORE.md)
to the original [matched batch return import](MCP_TASK_CONTEXT_PILOT_SUITE_BATCH.md).
It does not replace the original importer. It adds current-head and
open-exchange custody checks and holds the same cooperative local mutation
lock while importing exact original returned receipts.

It sends no AI requests, does not retry failed attempts, and does not
perform an independent closure or business action.

## Preconditions

Retain the original immutable suite, independently retained current
managed head digest, original immutable open exchange, actual returned
response files, completed or partially completed original per-member
return declarations, and independent declaration digests.

The original managed store must contain an open exchange and no unfinished
export intent. The original live exchange baseline must remain valid.
A current interruption or unrelated new attempt requires investigation
under the original importer, not a bypass through this wrapper.

For partial returns, copy the original immutable return template into
a separate private declaration file. Declare only actual returned
responses or actual terminal failures/timeouts. Leave missing returns
pending. The original template stays unchanged. Keep exact response
files and all independently retained declaration digests.

## Inspect the original live returns

```sh
COMMON=(
  --members private-members
  --suite private/suite.json
  --suite-sha256 "$SUITE_PIN"
  --store private-managed-exchanges
  --head-sha256 "$HEAD_PIN"
  --returns private-batch-returns
  --declarations private/returns-declarations.json
  --declaration-pins private/declaration-pins.json
  --confirm-local
)
python -m evals.task_context_pilot_exchange_return preflight \
  "${COMMON[@]}" --output private/managed-return-preflight.json
```

The program independently validates the exact current managed revision,
all earlier closures, original open exchange, request files, live
baseline and original returned declarations. Joint-required suites still
need their exact original source registration and local options checker.

The report includes the original complete suite preflight, current
inventory digests and exact selected provider slot counts:

| Count | Meaning |
| --- | --- |
| already_imported_exactly | Original receipt matches the retained declaration and returned artifacts |
| ready_for_import | Original terminal return is present but not yet imported |
| pending | No terminal return declared for that slot |

A missing local receipt does not prove a request was not transmitted.
A declared terminal failure is not a successful business task. Retain the
printed managed preflight digest independently and approve the exact
original receipt import after reviewing its contents.

To reproduce the exact current preflight, use --verify-report in place
of --output. Once receipts change, preserve the old report and create a
new current preflight instead.

## Import the exact approved returns

```sh
python -m evals.task_context_pilot_exchange_return import-approved \
  "${COMMON[@]}" --preflight-sha256 "$MANAGED_PREFLIGHT_PIN" \
  --output private/managed-return-import.json
```

The wrapper obtains the same exclusive cooperative local store lock,
rechecks the original current head and original preflight, and refuses a
changed independently retained digest. It invokes only the original
matched suite receipt importer, then recomputes the original final
preflight and managed inventory to reconcile all original selected
slots and their exact retained receipt state.

The import report binds the approved and final managed preflight digests
and complete original suite import receipt. It states the exact number
of new provider receipts and remaining pending slots. If all declared
returns were already imported exactly, an explicitly approved fresh
preflight may result in a no-op import.

The managed head does not advance merely because receipts were imported:
the original exchange remains open until an independently verified
closure is recorded. Do not start another batch on the assumption
that terminal receipt coverage is independent implementation approval.

## Partial return collection and interruption

If additional actual returns arrive, retain them in a new private return
directory and create a complete updated original declaration including
all earlier imported slots with their exact matching return artifacts.
Retain the new declaration digests. Run a fresh managed preflight and
explicitly approve its digest.

A filesystem failure may leave a partially imported batch. No atomic
import is claimed. Preserve all original receipts and returned files.
Reinspect the original managed current head and run a fresh preflight.
The original importer refuses changed terminal receipts or interrupted
directories. Only independently verified exact remaining returned
attempts can be imported under a new approval. No provider retry or
automatic interruption cleanup is performed.

The lock protects cooperating local managed operations only. It does
not control the provider, external operators, arbitrary direct workspace
writers, or deliberate filesystem changes. The original live baseline
checks remain mandatory.

When every original selected slot has a matching terminal receipt,
create the original independent [closure](MCP_TASK_CONTEXT_PILOT_BATCH_CLOSURE.md)
and use managed record-closure to advance the current head. Only then
can another managed exchange be exported.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_exchange_return.py \
  tests/test_task_context_pilot_exchange_store.py \
  tests/test_task_context_pilot_suite_batch.py
```

Synthetic tests cover partial and complete returns, fresh preflight
after partial import, stale approvals and head digests, changed requests
or returned bytes, original live baseline conflicts, cooperative lock
refusal, joint scope and exact CLI report verification.
