# Managed pilot operator progress board

The progress board is a private read-only operator view of the existing
managed pilot. It combines the original matched planning inventory with
the [managed exchange store](MCP_TASK_CONTEXT_PILOT_EXCHANGE_STORE.md)
and exact declared closed-exchange custody.

The board is not another agent runtime. It does not collect source
evidence, send AI requests, grade model outputs, import returns or
authorize implementation. The original independent reviews remain required.

## Export the current private board

Use the original immutable suite, private member workspaces and exact
independently retained current managed head digest. Joint-required
suites still need the original joint source registration and local
options checker.

```sh
COMMON=(
  --members private-members
  --suite private/suite.json
  --suite-sha256 "$SUITE_PIN"
  --store private-managed-exchanges
  --head-sha256 "$HEAD_PIN"
  --bundle private-progress-board
  --confirm-local
)
python -m evals.task_context_pilot_operator_board export "${COMMON[@]}"
```

The output is a new exclusive private directory, disjoint from the
original store, member workspaces, retained exports, returns, closures
and any pending export destination.

The bundle contains exactly three files:

| File | Purpose |
| --- | --- |
| board.html | Offline static human-readable progress and review worklist |
| board.json | Exact private original member, block and unresolved slot references |
| board-receipt.json | Independent digest binding the canonical JSON and exact HTML bytes |

Open board.html in a local browser. It contains no scripts, external
resources, remote URLs, raw model-facing requests, provider outputs,
source material, actual member/case/slot identifiers or local paths.
Providers and blocks use ordinal labels. Even these minimized operational
counts may be sensitive, so keep the entire bundle private.

Retain the printed bundle digest independently. This is a snapshot of
the current retained local inventory, not a live dashboard or a trusted
timestamp. Generate a new bundle when the original inventory changes.

## Read the receipt custody table

Every original planned provider slot is classified exactly once:

| Custody | Meaning |
| --- | --- |
| closed_terminal | Exact terminal receipt covered by an independently reverified closure |
| open_terminal | Terminal receipt in the current open exchange |
| untracked_terminal | Terminal receipt outside declared exchange custody |
| open_missing | Original selected open slot without a terminal receipt or interruption |
| open_interrupted | Original selected open slot with a retained interruption |
| untracked_interrupted | Interrupted slot outside the current open exchange |
| unexported_missing | Other missing planned slot |

A missing local receipt does not prove a request was never sent. A
terminal failure or timeout does not become a successful business task
merely because custody is complete.

The JSON also retains counts by original provider, fold and arm,
all original matched blocks with their exact states, and actionable
unresolved slot references. The original planned slot population and
the matched block population are reconciled exactly. The managed store
and original matched planner must use the same receipt inventory.

A block can be eligible, terminal, mixed or interrupted. During
an open exchange, a partially returned block may be mixed without
being a new scheduling candidate. The board distinguishes selected
open blocks from unexported blocks.

## Interpret the worklist

The worklist gives review actions rather than authorization.

- A retained pending intent requires investigation before another export.
- An open baseline conflict requires manual review; never automatically
  retry or clear interruptions.
- An outstanding or partially returned exchange requires reconciliation
  of actual returns using the original managed return workflow.
- A terminal open exchange requires independent closure preparation
  and approval before any subsequent export.
- Untracked terminal receipts, untracked interruptions, and previously
  declared interruptions selected later remain explicit review items.
- With no open exchange or pending intent, eligible complete matched
  blocks may be previewed under the original explicit fold and budgets.
  Mixed or interrupted blocks require separate review and are not
  automatically filled.
- If there are no eligible or unresolved matched blocks, the original
  independent suite review remains necessary.

The board distinguishes local scheduling eligibility from task success.
It does not claim that every external request was declared or that
the original required quality, safety, cost, relevance, joint-source
or operational-control gates have passed.

For the next actual operator step, use the original tools:

1. [Matched planner](MCP_TASK_CONTEXT_PILOT_BATCH_PLANNER.md)
2. [Managed exchange store](MCP_TASK_CONTEXT_PILOT_EXCHANGE_STORE.md)
3. [Managed return preflight and import](MCP_TASK_CONTEXT_PILOT_EXCHANGE_RETURN.md)
4. [Managed closure package](MCP_TASK_CONTEXT_PILOT_EXCHANGE_CLOSURE_PACKAGE.md)
5. [Managed history bundle](MCP_TASK_CONTEXT_PILOT_EXCHANGE_HISTORY_BUNDLE.md)
6. [Receipt acceptance](MCP_TASK_CONTEXT_PILOT_HISTORY_ACCEPTANCE.md)
7. [Delivery handoff](MCP_TASK_CONTEXT_PILOT_DELIVERY_HANDOFF.md)

## Reproduce the exact board

```sh
python -m evals.task_context_pilot_operator_board verify \
  "${COMMON[@]}" --bundle-sha256 "$BOARD_BUNDLE_PIN"
```

Verification independently reopens the current managed revision, original
closures, exact original receipt inventory and matched planner status.
It recomputes both the private JSON and the static HTML bytes. A stale
head, changed inventory, altered artifact or extra file causes refusal.

For the original complete review-ready member layout add --review-ready.
The sequential local reads do not constitute an atomic filesystem snapshot.
Do not run concurrent direct workspace writers. Keep earlier bundles as
private historical records, rather than overwriting them.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_operator_board.py \
  tests/test_task_context_pilot_exchange_closure_package.py \
  tests/test_task_context_pilot_exchange_return.py
```

Synthetic tests cover exact progress from genesis to terminal closure,
partial returns, untracked receipts, interruptions, pending intent,
original baseline conflict, minimized static HTML, changed artifacts,
joint-required scope and CLI reproduction.
