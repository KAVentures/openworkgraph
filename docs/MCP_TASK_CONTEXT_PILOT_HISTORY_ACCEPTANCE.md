# Planned receipt custody acceptance (#1663)

This optional policy extends the [closed exchange history audit](MCP_TASK_CONTEXT_PILOT_BATCH_HISTORY.md).
The original provider suite remains responsible for task quality, safety,
cost, effort and required source evidence. This additional gate asks
whether the planned receipt population is covered by independently
retained closed exchanges.

## Freeze the policy before collecting attempts

Prepare the original matched suite, including any required joint source
registration. Choose explicitly whether all planned holdout slots or all
planned slots must have covered terminal receipts.

Create a private specification:

```json
{
  "format": "openworkgraph.task-context-history-acceptance-spec.v1",
  "suite_sha256": "ACTUAL_SUITE_DIGEST",
  "required_scope": "holdout"
}
```

The digest is a placeholder. The two supported scopes are:

- `holdout`: every original planned holdout slot, across every member,
  arm and replicate, must have a covered terminal receipt.
- `all_planned`: every original planned slot, including development,
  must have a covered terminal receipt.

In both scopes, every existing terminal receipt must be covered by the
declared closed exchanges. Current interrupted slots and a later
selected receipt that was previously declared interrupted remain
unresolved. Choosing holdout-only completeness does not allow existing
uncovered development receipts to be ignored.

Use the original immutable suite and independently retained specification
digest:

```sh
COMMON=(
  --members private-members
  --suite private/suite.json
  --suite-sha256 "$SUITE_PIN"
  --confirm-local
)
python -m evals.task_context_pilot_history_acceptance freeze \
  "${COMMON[@]}" --specification private/history-acceptance-spec.json \
  --specification-sha256 "$HISTORY_POLICY_SPEC_PIN" \
  --output private/history-acceptance-policy.json
```

Freeze refuses any retained terminal or interrupted attempt. It binds
the exact original required slot population and its count for every
member, the original suite scope and review mode, and the declared
completeness requirement. Retain the printed policy digest independently.
This check is not a trusted timestamp or prospective registration
attestation.

## Collect and close the original exchanges

Use the original [matched batch planner](MCP_TASK_CONTEXT_PILOT_BATCH_PLANNER.md),
[matched exchange](MCP_TASK_CONTEXT_PILOT_SUITE_BATCH.md) and
[closure](MCP_TASK_CONTEXT_PILOT_BATCH_CLOSURE.md) tools. Preserve the
original prepared requests, actual returned bytes, per-member return
declarations, their independent digests, closure reports and independent
closure digests.

Do not fabricate terminal failures to increase coverage. A timeout or
failed response may satisfy receipt custody while still failing the
original quality or safety gate. If no exchange has been closed, the
original history audit cannot yet produce the required review.

Complete the original suite review with every original member and
mandatory review mode. If joint source verification was required,
retain all original source registrations, assignment declarations and
documents. Complete the original closed exchange history audit against
the same current attempt population. Independently retain the exact
original suite-review digest and original history-review digest.

Neither review substitutes for the other. The history audit can cover
all existing terminal receipts while many original planned slots are
still missing.

## Recompute the combined review

```sh
python -m evals.task_context_pilot_history_acceptance review \
  "${COMMON[@]}" \
  --policy private/history-acceptance-policy.json \
  --policy-sha256 "$HISTORY_POLICY_PIN" \
  --history-specification private/history-spec.json \
  --history-specification-sha256 "$HISTORY_SPEC_PIN" \
  --index private/closure-index.json \
  --history-review-sha256 "$HISTORY_REVIEW_PIN" \
  --suite-review-sha256 "$SUITE_REVIEW_PIN" \
  --output private/history-acceptance-review.json
```

The member directory must use the original review-ready layout. The
history specification and closure index are the original history
audit objects. Every declared closure is reverified from retained
artifacts, and the full original suite is recomputed from its original
review inputs. The program refuses changed original result digests.

Each original member's retained inventory digest must match both
the history audit and a fresh original workspace status. Every original
planned slot is classified exactly once as:

| Custody state | Meaning |
| --- | --- |
| covered_terminal | Terminal receipt included in an independently reverified closure |
| uncovered_terminal | Existing terminal receipt outside the declared closure population |
| missing | No terminal receipt or interruption retained |
| interrupted | Original interrupted attempt directory retained |

The report includes counts by original member, fold and arm; required
and all-planned totals; and unresolved slots with their original
disposition and uncovered category. It reconciles the exact planned
populations and original review digests before returning a result.
The report contains no raw response text or reviewer keys. Keep
identifiers and digests in authorized private custody.

## Interpretation

An original known quality, safety, cost or source gate failure
remains criteria_not_met. Otherwise an original unresolved decision,
missing required coverage, any uncovered terminal receipt, any
current interruption or previously declared interruption later
selected remains additional_evidence_required. A complete custody
result with favorable original gates remains
declared_criteria_met_review_required.

The original suite decision is always retained separately. The
additional policy cannot override any original gate. This is a
finite retained artifact review, not a proof of provider execution,
chronological order, independent business outcomes or deployment
readiness.

To reproduce the exact report, repeat the review command with
--verify-report in place of --output, and the exact independently
retained original artifacts. The verifier checks the current
inventory and report bytes. If collection changes, preserve the
previous report and create a separately retained new audit.

No provider call, source write, retry, cleanup, permission change
or deployment occurs. Avoid concurrent edits; these sequential local
checks are not an atomic transaction.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_history_acceptance.py \
  tests/test_task_context_pilot_batch_history.py \
  tests/test_task_context_pilot_provider_suite.py
```

Synthetic tests cover complete planned custody, holdout-only versus
all-planned requirements, uncovered and interrupted slots, retained
negative original outcomes, independent digests, mandatory joint
scope and exact CLI report reproduction.
