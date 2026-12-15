# Evidence-aware operational handoff for matched enterprise pilots

This additional local workflow connects the exact
[retained-evidence acceptance policy](MCP_TASK_CONTEXT_PILOT_EVIDENCE_ACCEPTANCE.md)
to the original [operational handoff](MCP_TASK_CONTEXT_PILOT_HANDOFF.md).
It does not replace either original review. Completing operational
obligations cannot override failed or uncertain evidence quality.

The workflow is read-only except for explicitly selected new local
reports. It never grants permissions, deploys skills, invokes an AI
provider, changes source state or confirms the effectiveness of an
operational control.

## Before collecting any attempts

Prepare the original retained evidence, context and request exports,
common source corpus, matched enrollment and frozen suite. Freeze the
original additional evidence acceptance policy and original operational
handoff plan. Both policies must refer to the same exact suite,
primary arm and evidence scope.

The evidence policy must retain its originally selected single or
adjudicated relevance mode, criteria, and the original adjudication
partition if applicable. The operational plan must retain the original
complete member and obligation population. The original source
registration remains mandatory for joint-required pilots.

Use the same preparation arguments as the input lineage and acceptance
tools:

```sh
COMMON=(
  --members private-members
  --suite private/suite.json
  --enrollment-spec private/enrollment-spec.json
  --evidence-spec private/evidence-spec.json
  --context-plan private/context-plan.json
  --request-plan private/request-plan.json
  --enrollment-plan private/enrollment.json
  --pins private/input-lineage-pins.json
  --artifacts private-artifacts
  --contexts private-contexts
  --instruction private/approved-instruction.txt
  --requests private-requests
  --sources private-sources
  --evidence-policy private/acceptance-policy.json
  --evidence-policy-sha256 "$ACCEPTANCE_POLICY_PIN"
  --handoff-plan private/handoff-plan.json
  --handoff-plan-sha256 "$HANDOFF_PIN"
  --confirm-local
)
python -m evals.task_context_pilot_evidence_handoff freeze \
  "${COMMON[@]}" --criteria private/relevance-criteria.json \
  --criteria-sha256 "$RELEVANCE_CRITERIA_PIN" \
  --output private/evidence-handoff-plan.json
```

For adjudicated relevance review, include the original
--adjudication-plan and --adjudication-plan-sha256 arguments.

The tool recomputes the original input lineage and both policies.
Every original attempt must still be missing. A terminal attempt
or interrupted attempt directory prevents freezing. This check is
not an authenticated timestamp or proof of prospective registration.

Retain the printed combined handoff plan digest independently.

## Complete the original reviews

Use the original matched-suite review-ready member layout. Retain the
full original output-review inputs, original relevance inputs and,
for joint-required pilots, the original source assignments and
source documents.

Recompute the original combined evidence acceptance review using
the original additional evidence policy. Independently retain the
combined acceptance result digest and the original suite result
digest. Complete the original operational handoff declarations and
retain the exact original evidence files and declaration digest.

Run the original operational handoff review with the declared
as-of date. Retain its exact result digest independently. Do not
substitute a later favorable operational report or a different
relevance review for the originally approved evidence.

Prepare a private result-pins.json object:

```json
{
  "combined_acceptance_sha256": "ACTUAL_COMBINED_ACCEPTANCE_RESULT_DIGEST",
  "suite_review_sha256": "ACTUAL_ORIGINAL_SUITE_RESULT_DIGEST",
  "handoff_review_sha256": "ACTUAL_ORIGINAL_OPERATIONAL_HANDOFF_RESULT_DIGEST"
}
```

Each value must be the exact original independently retained digest,
not a hash of an edited report.

Prepare a private handoff-inputs.json object with exactly three keys:

- declarations: full original operational declaration JSON object;
- declarations_sha256: original independently retained declaration digest;
- as_of: the original declared review date in ISO YYYY-MM-DD format.

The operational evidence directory is the original exact private
directory of digest-named .bin files. It must remain separate from
the source corpus, retained evidence, request/context exports,
workspace and joint-source document directories.

The relevance-inputs.json object follows the original evidence
acceptance contract. It includes the complete private reviewed
labels and criteria or the complete adjudicated review artifacts.

## Recompute the combined operational handoff

```sh
python -m evals.task_context_pilot_evidence_handoff review \
  "${COMMON[@]}" --combined-plan private/evidence-handoff-plan.json \
  --combined-plan-sha256 "$COMBINED_PLAN_PIN" \
  --relevance-inputs private/relevance-inputs.json \
  --result-pins private/result-pins.json \
  --handoff-inputs private/handoff-inputs.json \
  --operational-evidence private-operational-evidence \
  --output private/evidence-handoff-review.json
```

The program independently recomputes the original combined evidence
acceptance and operational handoff reviews. It verifies all three
original result digests and the exact original per-member decisions.
The additional relevance gate is common to the same holdout cases
across providers, not multiple independent case populations.

A failed relevance review or blocked operational handoff produces
a blocked combined handoff. Unresolved relevance or operational
review produces additional_evidence_required unless an original
failure already blocks the result. A favorable combined result
remains independent_implementation_review_required.

The minimized review worklist records:

- shared failed and unresolved relevance gates, once per gate;
- any cleared required-passage allegations needing separate review;
- original member quality/evidence decisions;
- blocked, pending and expired operational obligations;
- independent implementation review where neither original layer
  has a known blocker.

Original decisions are never overwritten. Shared evidence blockers
apply to every member, but are not duplicated in the action counts.
The output contains no operational evidence contents, reviewer IDs
or private source text. It still contains member IDs, decisions,
counts and exact digests; keep it in authorized private custody.

## Verify the exact saved report

Repeat the review command with --verify-report in place of
--output and the same exact original artifacts. The original reviews
are recomputed and the saved report bytes are compared.

A changed declared date or operational declaration may require a new
original operational review digest. Retain previous review snapshots
rather than overwriting them. This is not a trusted clock,
transaction across stores, or proof of semantic relevance, effective
permissions, rollback, actual business outcomes or deployment readiness.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_evidence_handoff.py \
  tests/test_task_context_pilot_evidence_acceptance.py \
  tests/test_task_context_pilot_handoff.py
```

Synthetic tests cover positive and negative original decisions,
missing and expired operational reviews, shared relevance blockers,
cleared required allegations, changed pins, joint scope and exact
CLI report reproduction.
