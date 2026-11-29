# Enterprise pilot delivery handoff (#1663)

This optional local operator workflow combines the original
[evidence-aware handoff](MCP_TASK_CONTEXT_PILOT_EVIDENCE_HANDOFF.md)
and [receipt custody acceptance](MCP_TASK_CONTEXT_PILOT_HISTORY_ACCEPTANCE.md).
It does not replace the original suite, relevance, source or operational
review contracts. A favorable result still requires independent implementation
review. No provider invocation, business execution or deployment is authorized.

## Freeze the delivery policy before collecting attempts

Prepare the original unified matched suite and retain its original context,
request and enrollment plans, specification and independent input-lineage
digests. Freeze the original additional relevance policy, operational handoff
plan, evidence-aware handoff plan and receipt-custody policy.

The receipt-custody policy explicitly declares whether all planned holdout
slots or all planned slots must have covered terminal receipts. Both scopes
require coverage of every existing terminal receipt and review of current
interruptions.

Create a private policies JSON object with exactly these keys:

| Key | Value |
| --- | --- |
| evidence_handoff_plan | Original complete evidence-aware handoff plan |
| evidence_handoff_plan_sha256 | Independent original plan digest |
| evidence_policy | Original complete relevance acceptance policy |
| evidence_policy_sha256 | Independent original policy digest |
| handoff_plan | Original complete operational handoff plan |
| handoff_plan_sha256 | Independent original plan digest |
| history_policy | Original complete receipt-custody acceptance policy |
| history_policy_sha256 | Independent original policy digest |

The object contains complete original JSON values, not path strings.
Use the original relevance criteria and, for adjudicated relevance review,
the original common passage partition and reviewer roster plan.

```sh
COMMON=(
  --members private-members
  --suite private/suite.json
  --enrollment-spec private/enrollment-spec.json
  --evidence-spec private/evidence-spec.json
  --context-plan private/context-plan.json
  --request-plan private/request-plan.json
  --enrollment-plan private/enrollment-plan.json
  --pins private/input-lineage-pins.json
  --artifacts private-artifacts
  --contexts private-contexts
  --instruction private/approved-instruction.txt
  --requests private-requests
  --sources private-sources
  --policies private/delivery-policies.json
  --confirm-local
)
python -m evals.task_context_pilot_delivery_handoff freeze \
  "${COMMON[@]}" --criteria private/relevance-criteria.json \
  --criteria-sha256 "$RELEVANCE_CRITERIA_PIN" \
  --output private/delivery-plan.json
```

For adjudicated relevance include --adjudication-plan and
--adjudication-plan-sha256 with the exact original independent digest.
The delivery freeze refuses any previously retained attempt, including
an interruption. It recomputes both original policies and checks the
same suite, primary arm, evidence scope, output-review mode and member
population. Retain the printed delivery plan digest independently.
This is not a trusted registration timestamp.

## Collect and retain the independent original reviews

Use the original matched batch planner, return preflight, import, closure
and history audit workflow. Preserve all original exchanges and independently
retained closure and declaration digests. Do not retry an interruption or
fabricate a terminal response to complete receipt coverage.

Complete the original suite review, relevance acceptance and operational
handoff. Complete the receipt-custody review using the same original suite
review digest and retained attempt inventory. Preserve all original result
digests independently, including original unfavorable results. All original
source evidence must remain available for joint-required pilots.

Create a separate private review-inputs JSON object with exactly these keys:

| Key | Value |
| --- | --- |
| relevance_inputs | Original complete single or adjudicated relevance inputs |
| result_pins | Original evidence-aware handoff result-pins object |
| handoff_inputs | Original operational declarations, independent digest and as-of date |
| history_specification | Original declared ordered closure history |
| history_specification_sha256 | Independent original history specification digest |
| history_review_sha256 | Independent original history audit result digest |
| original_review_pins | Object described below |

The original result_pins object has combined_acceptance_sha256,
suite_review_sha256 and handoff_review_sha256 as its exact keys.
The original_review_pins object has exactly two keys:

```json
{
  "evidence_handoff_review_sha256": "ACTUAL_EVIDENCE_HANDOFF_REVIEW_DIGEST",
  "history_acceptance_sha256": "ACTUAL_RECEIPT_ACCEPTANCE_REVIEW_DIGEST"
}
```

Replace the placeholders with the independently retained original digests.
Use the original private closure index, whose values are paths to the exact
exchange, returns, declarations, declaration pins and closure report.
Keep exchange/return directories separate from the original preparation
locations, operational evidence and any joint source documents.

## Recompute the delivery worklist

```sh
python -m evals.task_context_pilot_delivery_handoff review \
  "${COMMON[@]}" --delivery-plan private/delivery-plan.json \
  --delivery-plan-sha256 "$DELIVERY_PLAN_PIN" \
  --review-inputs private/delivery-review-inputs.json \
  --closure-index private/closure-index.json \
  --operational-evidence private-operational-evidence \
  --output private/delivery-handoff-review.json
```

The member directories must use the original review-ready layout. The
program recomputes both complete original reviews and verifies the shared
original suite result digest. Current attempt inventory must match the
original receipt acceptance for each member. The original source, relevance,
operational-control and receipt gates remain unchanged.

The report preserves the shared relevance actions and per-member operational
obligation states. It adds these receipt review actions where applicable:

| Action | Meaning |
| --- | --- |
| review_uncovered_terminal_receipt | Existing terminal receipt outside verified closure coverage |
| review_missing_required_attempt | Missing original receipt in the required planned population |
| investigate_interrupted_attempt | Original interrupted attempt retained |
| review_previously_declared_interruption | Later selected receipt was previously declared interrupted |

The actions are review requirements, not instructions to rerun an AI request
or remove evidence. An original known failure remains blocked. Otherwise,
unresolved original evidence or receipt custody prevents a favorable combined
disposition. Only members without unresolved original gates receive the
independent implementation review action. Shared relevance blockers are
counted once and are not multiplied by provider count.

Keep the report private. It contains original case/slot identifiers,
dispositions, obligation states and independent digests, but not raw
prepared requests, provider outputs or private reviewer keys.

To reproduce the exact report use --verify-report in place of --output.
Changed inventories or independently retained digests require a new
deliberate review, not an edited original report. The sequential local
checks are not an atomic snapshot, trusted chronology, independent proof
of control effectiveness, or provider execution attestation.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_delivery_handoff.py \
  tests/test_task_context_pilot_history_acceptance.py \
  tests/test_task_context_pilot_evidence_handoff.py
```

The synthetic regressions exercise complete receipt coverage, missing and
uncovered slots, interrupted attempts, retained quality failures, operational
blocks, expired declarations, unresolved relevance, independent result pins,
private custody isolation and exact CLI report reproduction.
