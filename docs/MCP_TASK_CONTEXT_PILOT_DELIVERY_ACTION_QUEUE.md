# Delivery action assignment queue

This private local workflow turns an independently pinned
[delivery handoff](MCP_TASK_CONTEXT_PILOT_DELIVERY_HANDOFF.md) into a
concrete review worklist. It does not change original quality, safety,
relevance, custody or operational gates. Assignments are declarations,
not an authenticated ticketing or approval system.

## Prepare the original worklist

Retain every original artifact and independently retained review digest
needed for the [full delivery brief](MCP_TASK_CONTEXT_PILOT_DELIVERY_BRIEF.md).
Use its complete original review arguments (without the brief's bundle
destination). The queue module recomputes the original delivery review
and verifies the independently retained original delivery digest.

```sh
python -m evals.task_context_pilot_delivery_action_queue template \
  "${ORIGINAL_REVIEW_ARGS[@]}" --confirm-local \
  --output private/action-template.json \
  --declaration-template private/action-declaration-template.json
```

The two exclusive private files must be outside original evidence custody.
The printed digest binds the action template. Retain it independently.
The action template preserves every original action, exact original
member and action references, and the original review disposition.
Each action ID is a digest of its original review, scope and action.
A changed original review requires a new worklist; do not silently
reuse a previous assignment as approval of new evidence.

The template groups actions into known failure review, missing evidence
review and independent implementation review. This ordering is a
review convention, not a severity score or evidence of business impact.
Shared relevance actions are included once, not repeated for each
provider. The member operational owner and designated control reviewer
are retained from the original frozen operational plan where applicable.

## Explicitly assign review work

Copy the declaration template to a separate private declarations file.
Every original action needs exactly one declaration, without additions
or omissions. The declarations object binds the original action
template digest and contains an array of rows:

| Field | Meaning |
| --- | --- |
| action_id | Exact original action reference |
| responsible_owner_id | Declared owner; must preserve the original required member owner |
| reviewer_id | Declared reviewer; must preserve the original required control reviewer |
| due_date | Explicit ISO calendar date, or null when unassigned |
| status | One of the four states below |
| submitted_date | Explicit ISO calendar date for a submitted action, otherwise null |
| submission_sha256 | Digest of exact retained submitted bytes, otherwise null |

The original declared owner or reviewer can already be present in an
unassigned row; the template does not invent a deadline or assign
additional people.

The supported states are:

- unassigned: no due date or submitted evidence.
- queued: explicit owner, distinct reviewer and due date.
- in_progress: the same required assignment fields, with no claimed submission.
- review_submitted: the same fields, plus a declared submission date
  and an independently retained digest of nonempty submission bytes.

There is deliberately no resolved, approved, executed or deployed state.
Different declared owner and reviewer identifiers are required for an
assigned row; the tool does not verify identities or actual independence.

Deadlines cannot precede the original declared handoff review date.
Submission dates must fall between that date and the declared inspection
date. A due date in the past is retained, not automatically rescheduled.
The reported count of passed due dates includes submitted rows; it does
not infer that submitted work missed the deadline or failed review.

## Retain exact submission evidence

Create a separate private submissions directory, disjoint from all
original source, exchange, return and operational evidence. Keep one
nonempty file named by its lowercase SHA-256 digest plus .bin for each
review-submitted action. Each digest must be unique within the
declarations. No extra or unreferenced files are allowed.

These files can contain authorized reviewer-facing documents or evidence
references. Do not copy unnecessary source content or provider responses.
The queue checks bytes and the original assignment declarations, not
content, correctness, control effectiveness or actual independent review.
The existing operational evidence byte limits apply.

Retain the complete declaration JSON digest independently. Use the same
canonical JSON digest convention as the original pilot tools; a raw
pretty-printed file hash is not necessarily the canonical digest.

## Inspect or verify the exact queue

```sh
python -m evals.task_context_pilot_delivery_action_queue review \
  "${ORIGINAL_REVIEW_ARGS[@]}" --confirm-local \
  --action-template private/action-template.json \
  --action-template-sha256 "$ACTION_TEMPLATE_PIN" \
  --declarations private/action-declarations.json \
  --declarations-sha256 "$DECLARATIONS_PIN" \
  --submissions private-submissions \
  --as-of 2026-01-02 --output private/action-queue.json
```

The date is illustrative. Supply the actual declared review date. The
tool recomputes the original delivery review and original action template,
validates every assignment and checks all submitted bytes, then repeats
the original review and inventory checks. The output preserves every
original action and the exact original disposition.

The queue reports declared assignment state, days until the declared
deadline, whether that date has passed, original review priority and
retained submission inventory. Submission never closes an original
action. The resolved-original-action count is always zero in this
projection. Actual resolution requires independently revisiting the
original appropriate evidence and review contracts.

Retain the printed queue digest independently. To reproduce the saved
report, use --verify-report in place of --output. Changed inputs require
a new deliberately retained report, not replacement of old artifacts.

Keep all files private: the worklist contains exact original action and
slot references, declared owners, reviewers and submission digests.
It is not the minimized disclosure report. It performs no automatic
provider retry, request transmission, workflow execution or external
ticket creation. It cannot grant permissions or deployment authority.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_delivery_action_queue.py \
  tests/test_task_context_pilot_delivery_handoff.py
```

Tests cover exact original action population, owner and reviewer
constraints, deadline and submission validation, retention of blocked
decisions, missing or tampered evidence, private custody and CLI
reproduction.
