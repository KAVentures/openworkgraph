# Matched task-context economics

Use the existing task_context_collector and independent blinded review before
comparing the three ablation conditions. This offline companion retains every
planned slot, separates development and holdout, and reports paired request
bytes, response-reported token buckets, duration and quality-qualified cost.
It reads exact retained request/response bytes; it does not invoke a model.
A recorded byte count is not a token count.

Prepare the cost specification:
```sh
python -m evals.task_context_economics template --plan plan.json \
  --plan-sha256 PLAN_PIN --provider local --currency SEK --output cost.json --confirm-local
```

Supply independently retained pricing snapshots in the same rate-row format as
shared.ai_native_usage. Enter each slot's additional human/tool/runtime costs,
plus once-per-fold-arm fixed costs. Null means unknown; a billed or allocated
component requires a source digest. Retain the canonical SHA-256 of cost.json
(using shared.ai_native_pilot_decision.digest on its parsed JSON). Provide the
existing collector's output-bound review mapping keyed by slot ID; if using
blinded review, keep its private mapping private and reconcile it separately.
Only completed outputs receive grades. No prospective enrollment, authentic
billing, reviewer independence or causal effect is established by this module.

```sh
python -m evals.task_context_economics review --plan plan.json \
  --plan-sha256 PLAN_PIN --directory private-runs --reviews reviews.json \
  --cost-spec cost.json --cost-spec-sha256 COST_PIN --output economics.json --confirm-local
```

The report exposes missing pairs, interrupted attempts, failed/timeout
dispositions and unknown cached usage. Cost-per-success is withheld if any
planned disposition or required cost is unresolved. A separate declared
model amount overrides (not adds to) the token estimate. Pair contrasts are
descriptive only; they do not prove improvements. Keep run directory unchanged
while reviewing; repeated reads are not an atomic filesystem snapshot.

Validation: 13 synthetic focused tests pass against the ablation scorer.
The retained-file CLI path and real model runs still require integration
validation; no actual model cost or benefit was established.
