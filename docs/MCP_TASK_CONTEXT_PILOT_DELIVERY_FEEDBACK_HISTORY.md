# Chronological intake history for an immutable delivery action queue

The [feedback intake](MCP_TASK_CONTEXT_PILOT_DELIVERY_FEEDBACK_INTAKE.md)
checks the exact original queue, assigned packets and independently retained
reviewer returns at a declared inspection date. This history tool compares
multiple independently pinned intake reviews of the **same immutable queue**.

The history is useful when packages arrive at different times, are replaced
by later reviewer declarations, or are no longer retained at a subsequent
inspection. It does not interpret such changes as independent resolution of
an underlying operational or safety gate.

## Preserve every intake snapshot

Keep all original queue inputs, intake indexes, package directories, notes,
and independently retained digests. The original complete coordinator
recomputation remains mandatory.

For each historical snapshot, retain:

| Field | Meaning |
| --- | --- |
| snapshot_id | Unique local identifier |
| as_of | Original declared intake inspection date |
| intake_index_sha256 | Independent canonical intake index digest |
| feedback_intake_sha256 | Independent original intake report digest |
| specification | Absolute path to the original retained intake index JSON |

Create a private history index with format
`openworkgraph.task-context-feedback-intake-history-local-index.v1`
and a `snapshots` array containing two to twelve such rows.

The dates must increase strictly. They are declarations, not trusted
timestamps. Every historical index must bind the same immutable queue digest.
A queue change, assignment change or new original delivery review requires
a separate history. Retain the old history rather than silently combining
incompatible review populations.

## Freeze the exact historical basis

Use the original queue arguments documented in the intake guide, including
the original queue digest and declared queue as-of date.

```sh
python -m evals.task_context_pilot_delivery_feedback_history specification \
  "${QUEUE_ARGS[@]}" --history-index private/history-index.json \
  --output private/history-specification.json
```

Retain the printed canonical specification digest independently. This
specification fixes the original snapshot order, dates, index digests and
intake report digests. It is not a trusted external chronology.

## Recompute the complete history

```sh
python -m evals.task_context_pilot_delivery_feedback_history review \
  "${QUEUE_ARGS[@]}" --history-index private/history-index.json \
  --history-spec private/history-specification.json \
  --history-spec-sha256 "$HISTORY_SPEC_PIN" \
  --output private/history-review.json
```

Each original intake is recomputed from its retained original index,
packets, return packages and notes. The original queue and every independently
retained intake report digest must reproduce. Historical rows must retain
exactly the same original submitted action population, reviewer assignment,
submission bytes and original delivery disposition.

For each submitted action, the report preserves all original observations,
including the exact declared feedback state, note digest, review date and
packet or return presence. It distinguishes:

- Initial observation.
- Unchanged declaration and custody.
- Previously absent return now retained.
- Previously retained return now absent.
- Changed declared feedback.
- Changed retained custody or note without a changed state.

A prior needs-changes or blocked declaration remains visible even if a
later declaration is pending, absent or supported. The worklist retains
independent review of earlier adverse feedback, investigation of withdrawn
or missing returns, investigation of declared date reversals, collection of
actual missing returns and retention for original independent review.

A date reversal is an investigation item, not proof of misconduct or
invalid feedback. It may arise when an older retained return is restored.

## Interpret the result conservatively

The current feedback counts reconcile with the last historical intake,
while separate counts identify actions with prior adverse feedback,
prior blocks, withdrawals or date reversals.

The history never resolves an original action. It cannot authorize
implementation, retries, deployment or business outcomes. A later
supported declaration does not itself close an earlier concern.
Original unsubmitted actions remain counted separately.

No packet or evidence is distributed. All retained paths, identities,
action references and note digests remain private. Local verification is
sequential, not an atomic filesystem snapshot or independent timestamp.

Use `--verify-report` instead of `--output` to reproduce an earlier
report byte-for-byte. Preserve old reports and create a new history
specification for additional observations.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_delivery_feedback_history.py \
  tests/test_task_context_pilot_delivery_feedback_intake.py \
  tests/test_task_context_pilot_delivery_feedback_return.py \
  tests/test_task_context_pilot_delivery_action_feedback.py
```

Tests cover absent and withdrawn returns, unchanged custody, later favorable
feedback without resolution of earlier adverse declarations, immutable
queue and action populations, independently pinned snapshots, and original
end-to-end intake recomputation.
