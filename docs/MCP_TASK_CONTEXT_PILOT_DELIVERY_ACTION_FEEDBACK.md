# Reviewer-scoped delivery action feedback

The [delivery action queue](MCP_TASK_CONTEXT_PILOT_DELIVERY_ACTION_QUEUE.md)
retains exact original review actions, assignments and submitted evidence.
This separate private local workflow creates one explicitly selected
reviewer's packet, and reconciles every submitted action against
independently retained feedback. It does not resolve an original gate.

## Original custody

Retain the complete original delivery review arguments, action template
and independent template digest, assignment declarations and independent
declaration digest, original submissions directory, and exact original
queue report digest. Use the same declared queue as-of date.

The module recomputes the original queue, including the underlying
delivery handoff, before using any packet or feedback. A submitted
summary alone is insufficient. Changed original assignments or
evidence require a new explicit review basis.

## Export a single reviewer packet

The following example assumes ORIGINAL_REVIEW_ARGS is the complete
original private delivery review argument array. Use the actual
declared reviewer identifier and exact retained digests.

```sh
QUEUE_ARGS=(
  "${ORIGINAL_REVIEW_ARGS[@]}"
  --action-template private/action-template.json
  --action-template-sha256 "$ACTION_TEMPLATE_PIN"
  --declarations private/action-declarations.json
  --declarations-sha256 "$DECLARATIONS_PIN"
  --submissions private-submissions
  --queue-as-of 2026-01-02
  --queue-sha256 "$QUEUE_PIN"
  --confirm-local
)
python -m evals.task_context_pilot_delivery_action_feedback export \
  "${QUEUE_ARGS[@]}" --reviewer-id reviewer_a \
  --packet private-reviewer-a
```

The date and reviewer are illustrative. The destination must be
a new private directory outside the original evidence custody.
The module exports only actions with review_submitted status
assigned to the exact declared reviewer. No other reviewer's
submission, original provider output, reviewer key or source file
is copied automatically.

The packet contains exactly:

| Path | Purpose |
| --- | --- |
| packet.json | Exact assigned action references and submission digests |
| feedback-template.json | One pending disposition per assigned action |
| submissions/ | Exact independently retained assigned submission bytes |

The printed packet digest must be independently retained. The module
does not send the packet to anyone or verify recipient identity,
authorization, reviewer independence or permissions. Submitted bytes
may themselves contain sensitive data. The coordinator must review
appropriate access and content before any separate disclosure.
The packet is private, not an anonymous report.

Reproduce the exact packet by substituting verify-packet for export
and supplying --packet-sha256 with the independent packet digest.
The verifier compares all saved bytes to the original recomputation.

## Declare reviewer feedback

Copy the feedback template to a separate private file, keeping every
action row. Use these states:

- pending: no review date or note digest.
- needs_changes: the reviewer declares that the submission needs changes.
- declared_supported: the reviewer declares that the submission is supported.
- declared_blocked: the reviewer declares that a blocking concern remains.

Each nonpending row requires an explicit ISO review date no earlier
than its original submitted date and no later than the declared
feedback inspection date. It also requires a unique digest of a
nonempty retained note. Use a separate private notes directory for
each reviewer, containing exactly one file named SHA-256 plus .bin
for each reviewed row. Retain the canonical feedback JSON digest
independently.

Feedback cannot add an action, transfer it to another reviewer,
reuse another action's note or omit an assigned action. A supported
submission is not a resolved original action. A blocked submission
requires investigation, not automatic retry or a source-system change.
The module checks exact bytes and declared states, not note correctness
or actual independent review.

## Reconcile all submitted actions

Create a private JSON index with format
openworkgraph.task-context-action-feedback-index.v1 and a reviewers
object. Each key is the exact declared reviewer ID and each value
has exactly these fields:

```json
{
  "packet_dir": "/private/reviewer-a",
  "packet_sha256": "independently retained packet digest",
  "feedback": "/private/reviewer-a-feedback.json",
  "feedback_sha256": "independently retained feedback digest",
  "notes_dir": "/private/reviewer-a-notes"
}
```

Replace illustrative paths and digests with real values.
Include every reviewer with original submitted actions, even if all
feedback is pending. No reviewer with zero submitted actions is
invented. Keep packets and notes directories disjoint from one another,
the original workspaces, source and operational evidence, and
submission custody.

```sh
python -m evals.task_context_pilot_delivery_action_feedback review \
  "${QUEUE_ARGS[@]}" --feedback-index private/feedback-index.json \
  --as-of 2026-01-03 --output private/feedback-review.json
```

The report reconciles the complete original submitted action population,
preserves the original delivery disposition, reports unsubmitted actions
separately, and keeps pending, needs-changes, supported and blocked
feedback counts distinct. The resolved-original-action count remains
zero. Actual resolution requires separate original evidence and
independent re-review; a feedback note does not authorize implementation.

Retain the printed report digest independently. To reproduce the saved
report, use --verify-report in place of --output. Preserve old reports;
a changed original review basis or feedback requires a new report.

No external ticket creation, provider request, execution, deployment,
commercial outcome or permission is authorized. Local sequential
verification is not an atomic filesystem snapshot or trusted chronology.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_delivery_action_feedback.py \
  tests/test_task_context_pilot_delivery_action_queue.py
```

Tests cover reviewer partitioning, assigned-only packet contents,
exact bytes, invalid feedback states and dates, changed digests,
and recomputation against the actual original delivery queue.
