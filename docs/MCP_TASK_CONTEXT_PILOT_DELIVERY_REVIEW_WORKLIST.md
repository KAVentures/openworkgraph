# Unified implementation review worklist

The [delivery action queue](MCP_TASK_CONTEXT_PILOT_DELIVERY_ACTION_QUEUE.md)
contains every original review action, its declared assignment, and any
retained submission. The [feedback intake](MCP_TASK_CONTEXT_PILOT_DELIVERY_FEEDBACK_INTAKE.md)
and [feedback history](MCP_TASK_CONTEXT_PILOT_DELIVERY_FEEDBACK_HISTORY.md)
retain actual reviewer returns and their declared dispositions.

The unified worklist joins these original independently pinned review
populations. It includes actions not yet submitted, missing returns,
actual pending feedback, adverse declarations, and supported submissions.
It does not replace the original delivery review or close any gate.

## Choose the original feedback basis

Keep the complete original delivery review arguments, original action
template and independent digest, declaration digest, private submissions,
original queue as-of date and exact queue digest. In the examples below,
QUEUE_ARGS is the original common argument array documented in the feedback
intake guide, including explicit local confirmation.

Choose either a single independently retained current intake or a complete
independently retained chronological history of the same immutable queue.
If prior returns or adverse feedback exist, prefer the retained history.
Current-intake-only inspection does not establish historical completeness.

### Current intake

```sh
python -m evals.task_context_pilot_delivery_review_worklist export \
  "${QUEUE_ARGS[@]}" \
  --intake-index private/intake-index.json \
  --intake-index-sha256 "$INTAKE_INDEX_PIN" \
  --as-of 2026-01-03 \
  --feedback-basis-sha256 "$INTAKE_REPORT_PIN" \
  --bundle private-review-worklist
```

The example date is illustrative. Use the actual original declared
inspection date.

### Retained history

```sh
python -m evals.task_context_pilot_delivery_review_worklist export \
  "${QUEUE_ARGS[@]}" \
  --history-index private/history-index.json \
  --history-spec private/history-specification.json \
  --history-spec-sha256 "$HISTORY_SPEC_PIN" \
  --feedback-basis-sha256 "$HISTORY_REPORT_PIN" \
  --bundle private-review-worklist
```

The history mode uses the last original declared inspection date,
preserving earlier blocking feedback and investigations. Both modes
recompute the original queue and the full selected original feedback basis
rather than trusting a supplied summary.

## Read the worklist

The destination must be a new exclusive private directory, disjoint
from the original evidence, submissions, packets, and return packages.

| File | Purpose |
| --- | --- |
| worklist.json | Exact private original action references, owners, reviewers, feedback and next review steps |
| worklist.html | Offline static human-readable progress and ordinal worklist |
| worklist-receipt.json | Exact canonical JSON and HTML byte digests |

Open the HTML locally. It contains no scripts or remote resources.
It omits raw action IDs, member and reviewer identities, notes, original
submission bytes and source evidence. Its counts and ordinal rows can
still reveal sensitive operational details. It is not anonymous or
approved for external distribution.

The JSON retains every original shared relevance, member operational
and member receipt custody action. The assignment state remains distinct
from feedback state. Unassigned, queued and in-progress actions have
no submitted feedback. Submitted actions may have absent returns,
pending feedback, needs-changes, blocked or supported declarations.

Deadlines are recalculated against the selected declared inspection
date. Passed means only that the declared due date is earlier than
the inspection date; it is not proof of late submission or failure.

Ordering places retained blocked and other adverse feedback first,
then original review priority and passed deadlines. This is a declared
review convention, not a severity, business impact or ROI estimate.
Next review steps may overlap and their counts must not be summed
as independent actions.

A supported submission still requires the original independent review.
Earlier adverse feedback remains a review item when using history,
even if the current return is absent, pending or supported.
No action is marked resolved, approved or ready for deployment.

## Verify the exact bundle

Retain the printed worklist bundle digest independently. Repeat the
same command with verify instead of export, and add
`--bundle-sha256 "$WORKLIST_BUNDLE_PIN"`.

The original queue, selected feedback basis and exact saved JSON and
HTML bytes must reproduce. Changed input or a later inspection requires
a separately retained new bundle. Preserve earlier artifacts.
Local sequential checks are not an atomic filesystem snapshot.

This workflow does not contact reviewers, create external tickets,
execute provider requests, retry actions or deploy software.
It does not verify identities, independent review, chronology, actual
business outcomes or implementation readiness.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_delivery_review_worklist.py \
  tests/test_task_context_pilot_delivery_feedback_history.py \
  tests/test_task_context_pilot_delivery_feedback_intake.py
```

Tests cover complete original assignment coverage, retained previous
blocks, distinct absent and pending feedback, declared deadline states,
original population and digest consistency, minimized static output,
and recomputation of the real original queue and intake.
