# Enterprise pilot decision brief

The decision brief is a private, read-only presentation of the original
matched evaluation and delivery handoff. It is intended for a human
implementation reviewer who needs to understand outcome quality, safety,
declared cost, implementation effort, receipt custody and remaining
review requirements together.

It does not replace the original suite or handoff. It does not choose
an AI provider, approve deployment, or assert a business outcome.

## Prerequisites

Complete the original evaluation review and retain its independent
suite digest. Complete the original
[delivery handoff](MCP_TASK_CONTEXT_PILOT_DELIVERY_HANDOFF.md) with its
original independent digest. Keep all original preparation, evaluation,
relevance, custody, source and operational-control evidence accessible
in the original private locations.

The brief independently recomputes both original reviews. It refuses
an altered original digest, changed inventory, missing mandatory
source registration, or mismatched member population. A self-hashed
summary is not sufficient.

## Export and verify

Use the original delivery-handoff review arguments, replacing the
review command with this module's export command. Supply the original
delivery-plan digest, independently retained delivery-review digest,
and an exclusive new private bundle directory:

```sh
python -m evals.task_context_pilot_delivery_brief export \
  --members private-members \
  --suite private/suite.json \
  --enrollment-spec private/enrollment-spec.json \
  --evidence-spec private/evidence-spec.json \
  --context-plan private/context-plan.json \
  --request-plan private/request-plan.json \
  --enrollment-plan private/enrollment-plan.json \
  --pins private/input-lineage-pins.json \
  --artifacts private-artifacts \
  --contexts private-contexts \
  --instruction private/approved-instruction.txt \
  --requests private-requests \
  --sources private-sources \
  --policies private/delivery-policies.json \
  --delivery-plan private/delivery-plan.json \
  --delivery-plan-sha256 "$DELIVERY_PLAN_PIN" \
  --review-inputs private/delivery-review-inputs.json \
  --closure-index private/closure-index.json \
  --operational-evidence private-operational-evidence \
  --delivery-review-sha256 "$DELIVERY_REVIEW_PIN" \
  --bundle private-decision-brief \
  --confirm-local
```

All paths are illustrative. Use the actual original review-ready layout.
For joint-required evaluations the original local source checkers are
mandatory. The output must be disjoint from all original protected
artifacts and directories.

The bundle contains exactly three files:

| File | Purpose |
| --- | --- |
| decision-brief.json | Canonical aggregate evidence and review disposition |
| decision-brief.html | Static offline human-readable report |
| brief-receipt.json | Exact original JSON and HTML byte digests |

Retain the printed brief bundle digest independently. Open the HTML
locally; it contains no scripts or remote resources. To verify the
exact current bundle repeat the original command with verify instead
of export and add --bundle-sha256 with the independent bundle digest.
The verifier recomputes both original reviews and both exact saved
report files. A later changed original inventory requires a separately
retained new review.

## Interpretation

The report preserves the original aggregate and per-member decisions.
A known failed gate remains failed. Unresolved evidence remains unresolved.
A favorable result still requires independent implementation review.

Provider ordinals follow the frozen suite order; they are not rankings.
Neither report discloses actual provider/model names, case/slot IDs,
raw requests, provider outputs, reviewer keys, source text or local paths.
Original digests and aggregate operational evidence remain sensitive.
Do not treat this minimized brief as an anonymous public disclosure.

For each original member and arm:

- Stable success requires every holdout replicate to be a qualified
  success. A known failure settles the case.
- Consequential wrong action is true if any replicate has a known
  consequential wrong action. Unknown evidence is not safety evidence.
- True, false and unknown counts remain separate.
- Finite-cohort bounds quantify the consequences of unknown binary
  dispositions, not a population confidence interval.
- The paired candidate-minus-control contrasts retain original within-
  member matched case counts and bounds. Cases are not pooled across
  providers as independent samples.
- Cost per qualified success is the original declared cost in minor
  currency units, or unknown. A known zero differs from unknown.
  Exact fractions are preserved.
- Implementation effort retains known declared person-minute subtotal,
  complete total only when all components are known, missing component
  count and declared basis counts. Development and holdout are both
  included; task runtime is excluded. No cash saving is inferred.
- Original joint source and document coverage gate dispositions remain
  separate from output quality.
- Receipt coverage and operational review action counts retain their
  original meaning. Shared relevance actions are counted once.

## Workflow-family and critical-case review

Where the original workspace declared strata, the brief reuses the exact
frozen original group inventory and original output-only subgroup evaluator.
Families and departments are identified by ordinals in frozen sorted label
order. Required but unsampled intersections, observed intersections, and
the critical group remain visible. Empty groups fail the original minimum
case gate; missing outcomes are not imputed. Critical cases preserve the
original zero consequential-wrong-action threshold.

The JSON retains every original group gate, all-arm finite-cohort bounds,
paired contrasts and unrecorded attempt counts. The HTML summarizes the
primary arm and lists failed or unresolved gates. Groups can overlap;
do not sum them as independent cases. No subgroup cost or labor allocation
is inferred. Joint-source results remain separately labeled: output-only
strata are not a substitute for joint source evidence. If the original
workspace has no declared strata, the brief explicitly reports that fact.

The report's declared review date is the original handoff as-of date,
not a trusted current timestamp or proof of continued control validity.
The original review must be renewed when applicable evidence expires.

This is local sequential recomputation, not an atomic filesystem
snapshot. Keep original artifacts immutable during review. It does
not verify actual provider transmission, source-system outcomes,
reviewer identity, permissions, causal return on investment or
deployment readiness.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_delivery_brief.py \
  tests/test_task_context_pilot_delivery_handoff.py
```

Tests cover exact missing-evidence bounds, distinct unknown versus zero
cost and effort, original negative disposition, mandatory joint gates,
no raw identities in presentation, invalid original metrics, original
review recomputation, changed saved bytes and protected output paths.
