# Coordinator intake of standalone reviewer returns

The [standalone reviewer return builder](MCP_TASK_CONTEXT_PILOT_DELIVERY_FEEDBACK_RETURN.md)
creates a canonical private feedback package and independently retained
return digest. This module reconciles these packages with the original
[delivery action queue](MCP_TASK_CONTEXT_PILOT_DELIVERY_ACTION_QUEUE.md)
without requiring that every reviewer has returned a package.

A missing return is not a reviewer declaration. In particular, do not
construct synthetic pending feedback for an absent reviewer.

## Retain the original basis

Keep the original complete private delivery review arguments, original
action template and its independent digest, assignment declarations and
their independent digest, original submitted evidence directory, queue
as-of date and exact independent queue report digest. These are the same
inputs used by the
[reviewer feedback module](MCP_TASK_CONTEXT_PILOT_DELIVERY_ACTION_FEEDBACK.md).

The intake tool recomputes the original queue, including the underlying
delivery review. Changed assignments or evidence require a new explicit
basis; do not silently reuse feedback from another queue.

## Prepare the expected intake index

```sh
python -m evals.task_context_pilot_delivery_feedback_intake template \
  "${QUEUE_ARGS[@]}" --output private/feedback-intake-index.json
```

QUEUE_ARGS represents the complete original reviewer feedback queue
arguments, including --confirm-local, --queue-as-of and --queue-sha256.
It does not include any reviewer-specific export or review options.

The output includes exactly one row for each original declared reviewer
with submitted actions. The original reviewer packet digest is
recomputed, but no packet custody or return is claimed. The printed
digest binds the initial canonical index.

Create a separate updated private index when actual packets and returns
are retained. Every row must retain the original reviewer ID and
packet digest. Each row has these fields:

| Field | Meaning |
| --- | --- |
| declared_reviewer_id | Exact original declared reviewer |
| packet_dir | Canonical absolute path to the exact retained original packet, or null |
| packet_sha256 | Independent original packet digest |
| return_dir | Canonical absolute path to the exact retained return, or null |
| return_sha256 | Independently retained whole-return digest, or null |

Return path and digest must occur together. A retained return requires
its original packet. All directories must be private and disjoint
from the original evidence, original submissions and one another.

Do not insert an entry for an unassigned reviewer, omit an expected
reviewer or invent a return. A returned package may itself explicitly
declare pending feedback for some or all of its assigned actions.

Retain the updated canonical index digest independently.

## Inspect the original intake

```sh
python -m evals.task_context_pilot_delivery_feedback_intake review \
  "${QUEUE_ARGS[@]}" \
  --intake-index private/feedback-intake-index-reviewed.json \
  --intake-index-sha256 "$INTAKE_INDEX_PIN" \
  --as-of 2026-01-03 --output private/feedback-intake-review.json
```

The date is illustrative. Use the actual declared inspection date,
which cannot predate the original queue or any retained return date.

The module recomputes the original reviewer assignment and verifies
any retained packet against the original submitted bytes. For each
return it verifies the entire independently pinned package, canonical
specification, feedback declaration, receipt, exact note inventory
and note bytes. Notes cannot be reused across reviewer returns.
Combined note bytes are bounded by the original evidence limits.

Every submitted action receives one distinct intake state:

- return_absent: no actual return package retained.
- pending: an actual return explicitly declares pending feedback.
- needs_changes: an actual return declares changes are needed.
- declared_supported: an actual return declares support.
- declared_blocked: an actual return declares a remaining block.

Unsubmitted original actions are counted separately. The report
preserves the original delivery disposition and never resolves an
original action. When every expected return is retained, the tool
also recomputes the existing complete coordinator feedback review
and checks that its exact feedback rows agree.

A complete intake is not proof of reviewer identity, actual
independence, review correctness or successful implementation.
Even an all-supported return population does not authorize deployment.

## Verify or update

Retain the printed intake report digest independently. To reproduce the
saved report, use --verify-report in place of --output. When another
package arrives, retain the earlier index and report; create a new
index with the new independent return digest and repeat the review.

All paths and artifacts remain private. The tool performs no external
distribution, ticket creation, provider call, business action or retry.
Local sequential checks are not a trusted timestamp or atomic snapshot.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_delivery_feedback_intake.py \
  tests/test_task_context_pilot_delivery_feedback_return.py \
  tests/test_task_context_pilot_delivery_action_feedback.py
```

Tests cover absent and partial returns, explicit pending feedback,
independent index/packet/return digests, changed note bytes, future
declared returns, disjoint local custody, cross-reviewer note reuse,
and full original coordinator recomputation.
