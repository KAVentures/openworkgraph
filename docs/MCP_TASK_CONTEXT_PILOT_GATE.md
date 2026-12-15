# Task-context pilot acceptance review (#1663)

This local review combines the existing exact task-context ablation plan,
loopback attempt collector, blinded reviewer mapping and cost accounting.
It answers a specific question: did a predeclared candidate meet the
declared quality, safety and cost criteria on the frozen holdout cases?

It is a finite-cohort decision aid. It is not a statistical noninferiority
test, actual invoice reconciliation, independent reviewer certification,
or authorization for a rollout. Exact source and task fingerprints cannot
detect semantic duplication or prove representative sampling.

## Freeze before collecting results

1. Independently select representative development and holdout cases. Use
   different task and source-state fingerprints across folds.
2. Build the existing ablation plan and retain its independent plan digest.
3. Approve the exact task/rubric/reviewer material used by the existing
   blinded-review tool. Inspect sensitive content before any sharing.
4. Save an explicit threshold specification. Example:

~~~json
{
  "primary_arm": "augmented",
  "currency": "SEK",
  "minimum_holdout_cases": 10,
  "minimum_stable_success_bps": 9000,
  "maximum_any_wrong_bps": 0,
  "maximum_stable_success_loss_bps": 500,
  "maximum_any_wrong_increase_bps": 0,
  "maximum_cost_per_success_minor": 8000,
  "minimum_relative_cost_saving_bps": 2000
}
~~~

Basis points are fractions of 10,000. Monetary values are currency minor
units. The example is illustrative, not a recommended clinical, financial
or enterprise safety threshold.

~~~sh
python -m evals.task_context_pilot_gate freeze \
  --plan plan.json --plan-sha256 "$PLAN_PIN" \
  --materials materials.json --thresholds thresholds.json \
  --output criteria.json --confirm-local
~~~

Record the printed criteria digest in a separately controlled review record
before running any holdout attempts. The command itself does not attest
to the time or independence of registration.

## Collect and reconcile

Use the existing task-context collector to retain exact request, response,
output and attempt receipts. Use the existing blinded-review workflow to
prepare the packet, keep the mapping key private, obtain reviews, and freeze
the complete cost specification with the economics tool. Do not retry
missing or failed slots to improve the denominator.

~~~sh
python -m evals.task_context_pilot_gate review \
  --plan plan.json --plan-sha256 "$PLAN_PIN" \
  --materials materials.json --criteria criteria.json \
  --criteria-sha256 "$CRITERIA_PIN" --directory private-runs \
  --packet review-packet.json --key private-key.json \
  --key-sha256 "$KEY_PIN" --reviews independent-reviews.json \
  --costs cost-spec.json --costs-sha256 "$COST_PIN" \
  --output private-pilot-review.json --confirm-local
~~~

The review reuses the blinded reconciler, then recomputes economics from
retained attempt files. It refuses mismatched output lineage, plan,
criteria, packet, mapping and cost digests. It invokes no model and
performs no tool action. Output is written exclusively; it does not
replace an existing review.

## Interpret the decision

- A case has stable success only if every planned replicate qualifies.
  A recorded failure prevents stable success. A missing replicate leaves
  the case unresolved unless a failure already determines it.
- A case has a consequential wrong action if any replicate has one.
  A missing or ungraded replicate is not safe by default.
- All holdout cases have equal weight, not all completed requests.
  Candidate-minus-control bounds include unknown case outcomes and are
  sharp given only the binary dispositions. They are not confidence
  intervals and imply no population generalization.
- Both candidate arms remain visible, but only the frozen primary arm
  controls the decision. Development rows never enter the holdout gates.
- Relative cost saving is undefined when the control has zero cost per
  success or either full cost denominator is unavailable.
- The economic denominator remains the existing per-attempt qualified
  success denominator; case-level reliability is a separate criterion.
- A missing attempt cannot silently disappear. Unknown cost or quality
  can leave the decision unresolved. A definitively violated threshold
  is reported even if other evidence is unavailable.

The three decisions are criteria_not_met, additional_evidence_required,
and declared_criteria_met_review_required. Even the last requires
human review, source-outcome verification and separate deployment
approval. Treat the full report as private: it contains case identifiers,
cost declarations and digests, even though it does not include raw
prompts or model output.
