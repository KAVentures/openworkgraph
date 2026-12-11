# Standalone reviewer-local feedback return

The [reviewer feedback workflow](MCP_TASK_CONTEXT_PILOT_DELIVERY_ACTION_FEEDBACK.md)
exports assigned submissions in an exact private reviewer packet. This
tool lets a reviewer prepare a canonical return without access to the
coordinator's full workspace or original suite evidence. It does not
authenticate the reviewer or resolve any original gate.

## Inspect the original assigned packet

Obtain the explicitly authorized assigned packet and independently
retained packet digest through the organization's separate approved
process. Do not rely on a digest supplied only inside the same packet.

```sh
COMMON=(
  --packet private-assigned-packet
  --packet-sha256 "$PACKET_PIN"
  --confirm-local
)
python -m evals.task_context_pilot_delivery_feedback_return template \
  "${COMMON[@]}" --output private/review-specification.json
```

The local verifier checks the exact private packet JSON, original
feedback template, exact assigned action population and every original
assigned submission's bytes. It does not inspect any other reviewer's
files. The original delivery queue cannot be recomputed by this
standalone tool; that remains mandatory at the coordinator.

The generated specification contains only explicit pending rows.
Retain the original packet unmodified.

## Declare review states and retain local notes

For each assigned action, keep its exact action ID and declare one
state: pending, needs_changes, declared_supported, or declared_blocked.
For pending rows keep review_date null. For other rows supply the
explicit ISO calendar review date. The date must not precede the
original declared submission date or exceed the declared inspection date.

Create a new private action-notes directory outside the original
packet. For each nonpending action, add a nonempty note file named
by its exact action ID plus .bin. Do not add a note for pending
actions. Do not duplicate notes across actions. Per-note and
aggregate original feedback evidence limits apply.

Review the original submission content in an appropriately authorized
local environment. Do not include unnecessary sensitive source data
in the note. This tool does not verify its meaning or correctness.

## Preview and explicitly approve the return

```sh
ARGS=(
  "${COMMON[@]}"
  --specification private/review-specification.json
  --action-notes private-action-notes
  --as-of 2026-01-03
)
python -m evals.task_context_pilot_delivery_feedback_return preview \
  "${ARGS[@]}" --output private/return-preview.json
```

The declared date is illustrative. The preview checks the original
packet and exact action notes, derives their SHA-256 digests, and
constructs the exact canonical feedback declaration and proposed
receipt. It does not create a return package. Review the preview
and retain its printed digest independently.

```sh
python -m evals.task_context_pilot_delivery_feedback_return build \
  "${ARGS[@]}" --preview-sha256 "$APPROVED_PREVIEW_PIN" \
  --return-dir private-reviewer-return
```

Build recomputes the original preview. A changed note, action state,
date, packet or independently retained preview digest causes refusal.
The exclusive output directory is disjoint from the original packet
and local note inputs. It contains exactly:

| Path | Purpose |
| --- | --- |
| review-specification.json | Canonical explicit local review declarations |
| feedback.json | Canonical original coordinator-compatible feedback |
| return-receipt.json | Exact review basis, feedback digest and note inventory |
| notes/ | Exact retained note bytes named by SHA-256 plus .bin |

The original submission files are not recopied into the return.
The module performs no transmission or external sharing.

## Reproduce the exact return

```sh
python -m evals.task_context_pilot_delivery_feedback_return verify \
  "${COMMON[@]}" --return-dir private-reviewer-return \
  --return-sha256 "$APPROVED_PREVIEW_PIN"
```

Verification needs the original assigned packet, not the original
action-named notes directory. It independently recomputes the
canonical review specification, feedback and receipt from the
exact retained note bytes. Changed or additional files are refused.

File operations are sequential local checks, not an atomic filesystem
transaction. Preserve incomplete output if interrupted; do not
overwrite original records.

## Coordinator reconciliation

The original coordinator feedback index accepts the generated
feedback.json and notes directory. Retain the independently
approved return receipt and feedback digest. The coordinator must
still run the original complete feedback reconciliation with the
original exact queue, independent packet pins, original reviewer
assignments and all reviewer feedback entries. A successful local
return verification does not authenticate identity, establish
independent review, or prove that the original evidence is complete.

No supported feedback resolves an original delivery action or grants
permission to execute, retry or deploy anything. Pending and blocked
feedback remain explicit. All return files and note contents remain
private and can contain sensitive information.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_delivery_feedback_return.py \
  tests/test_task_context_pilot_delivery_action_feedback.py
```

Tests cover standalone packet verification, exact assigned populations,
note conversion, explicit preview approval, tampered notes and
declarations, pending-only returns, protected custody, coordinator
declaration compatibility and the complete reviewer-local CLI.
