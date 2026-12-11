# Combined retained-evidence and enterprise pilot acceptance (#1663)

This optional additional review connects the exact
[input lineage audit](MCP_TASK_CONTEXT_PILOT_INPUT_LINEAGE.md),
[passage relevance review](MCP_TASK_CONTEXT_PILOT_RELEVANCE.md) or
[adjudicated relevance review](MCP_TASK_CONTEXT_PILOT_RELEVANCE_ADJUDICATION.md),
and the original [matched provider suite](MCP_TASK_CONTEXT_PILOT_PROVIDER_SUITE.md).

It never replaces original output-quality, safety, strata, effort,
economics or joint source-evidence gates. It does not execute a task,
transmit a request, verify live sources, or grant deployment permission.

## Freeze the additional policy before attempts

Prepare the original retained evidence, context exports, request
exports, common source corpus, original workspaces and frozen matched
suite as described in the input lineage guide. Retain all original
independent digests. The additional policy requires the same original
suite primary arm and exact holdout case population.

The original relevance criteria must be approved independently.
Choose single or adjudicated relevance review before collecting
attempts. In adjudicated mode also freeze the exact common passage
partition and declared reviewer roster using the original adjudication
workflow. The original suite's output review mode is unchanged:
single relevance review does not change a dual output-review
requirement, or vice versa.

Use the common exact input-lineage arguments:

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
  --confirm-local
)
python -m evals.task_context_pilot_evidence_acceptance freeze \
  "${COMMON[@]}" --mode single \
  --criteria private/relevance-criteria.json \
  --criteria-sha256 "$RELEVANCE_CRITERIA_PIN" \
  --output private/acceptance-policy.json
```

For adjudicated relevance use --mode adjudicated and include
--adjudication-plan private/adjudication-plan.json and
--adjudication-plan-sha256 with the independently retained plan digest.

Freeze refuses any existing terminal or interrupted attempt in any
original member workspace. The original input lineage and joint-required
source registration are recomputed. The policy records the exact
lineage digest, context/request/enrollment/suite digests, original
primary arm, original holdout case IDs, relevance criteria digest,
review modes and optional adjudication plan digest.

This is a local pre-attempt check, not authenticated prospective
registration or a trusted timestamp. Retain the printed policy digest
independently. Do not silently replace it after examining results.

## Collect the original complete review inputs

Continue the original matched batch and independent output-review
workflow. Assemble every member's original complete review input in
the original review-ready member layout. For a joint-required suite
retain every required member's original source plan, joint criteria,
assignments, independent assignment digest and source documents.

For relevance review, complete the original independent reviewer
declaration. In adjudicated mode retain both complete original
submissions, exact dispute packet and every explicit adjudicator
decision. Retain their canonical digests independently. No output
result or favorable suite decision can substitute for relevance review.

Prepare a separate private relevance-inputs.json object. In single
mode its exact keys are:

- labels: the full original completed relevance specification;
- labels_sha256: its independently retained canonical digest;
- criteria: the original exact relevance criteria;
- criteria_sha256: the independently retained criteria digest.

In adjudicated mode its exact keys are:

- adjudication_plan and adjudication_plan_sha256;
- first and first_sha256;
- second and second_sha256;
- packet and packet_sha256;
- decisions and decisions_sha256;
- criteria and criteria_sha256.

Each artifact value is the full original JSON object, not a file
path or an edited summary. Each digest is the original independently
retained canonical fingerprint. The file is private and may include
reviewer IDs and adjudication reasons. Do not distribute it to
external stakeholders.

## Recompute both original reviews

```sh
python -m evals.task_context_pilot_evidence_acceptance review \
  "${COMMON[@]}" --policy private/acceptance-policy.json \
  --policy-sha256 "$ACCEPTANCE_POLICY_PIN" \
  --relevance-inputs private/relevance-inputs.json \
  --output private/combined-acceptance.json
```

The program recomputes the original retained input lineage,
independently pinned additional policy, exact original single or
adjudicated relevance review, and full original provider suite.
It requires the same primary arm and exact original holdout cases.
The original suite still evaluates all declared members independently,
and joint-required source checks cannot be bypassed.

The report retains the original full-suite digest and decision,
each original member decision, original relevance digest and
decision, adjudicated relevance decision where applicable, the
original relevance holdout gate states and cleared required-passage
allegation count. The combined decision is conservative:

| Original suite | Additional relevance review | Combined |
| --- | --- | --- |
| criteria_not_met | any decision | criteria_not_met |
| any decision | criteria_not_met | criteria_not_met |
| additional_evidence_required | no known failure | additional_evidence_required |
| no known failure | additional_evidence_required | additional_evidence_required |
| declared_criteria_met_review_required | declared_criteria_met_review_required | declared_criteria_met_review_required |

A favorable result still requires independent operational review.
Missing or invalid inputs are refused; they are not silently omitted
or counted as successes. Cleared required-passage allegations are
handled by the original adjudication gate. The original suite's
decision is always separately visible and unchanged.

This is a local read-only review of a finite retained artifact
population and declared evaluation outcomes. It does not establish
semantic retrieval quality, actual provider identity, reviewer
independence, live source state, causal ROI, business outcomes,
deployment readiness or execution authority.

## Reproduce the exact report

```sh
python -m evals.task_context_pilot_evidence_acceptance review \
  "${COMMON[@]}" --policy private/acceptance-policy.json \
  --policy-sha256 "$ACCEPTANCE_POLICY_PIN" \
  --relevance-inputs private/relevance-inputs.json \
  --verify-report private/combined-acceptance.json
```

The tool checks the original attempt inventory and recomputes
the retained input and relevance chain again before emitting a
result. It cannot provide an atomic transaction across stores.
Avoid concurrent edits. Retain the exact original independent pins
and evidence in authorized custody.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_evidence_acceptance.py \
  tests/test_task_context_pilot_relevance_adjudication.py \
  tests/test_task_context_pilot_relevance.py \
  tests/test_task_context_pilot_provider_suite.py
```

Synthetic tests cover exact complete original suite reproduction,
failed and unresolved relevance gates, original negative output
decisions, cleared required-passage allegations, joint-required
scope, pre-attempt policy freeze, altered pins, and exact CLI
report reproduction.
