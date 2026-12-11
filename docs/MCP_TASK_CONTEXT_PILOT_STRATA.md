# Workflow-family and department pilot acceptance

The task-context pilot gate measures a finite declared holdout. A pooled
result can hide failures in an important workflow family or department.
This additive review uses the existing pilot criteria and exact recomputed
blinded review to require quality and safety gates across the preregistered
subgroups. It invokes no model and creates no deployment approval.

## Before observing holdout results

Freeze the existing plan and pilot criteria as described in
[MCP_TASK_CONTEXT_PILOT_GATE.md](MCP_TASK_CONTEXT_PILOT_GATE.md). Declare the
expected workflow families, departments, important cross-cells, minimum
case counts, and risk classification for every holdout case. Use opaque
ASCII identifiers rather than employee names or sensitive labels. The
following illustrative specification assumes a two-case holdout:

```json
{
  "format": "openworkgraph.task-context-strata-spec.v1",
  "families": ["invoice", "customer_support"],
  "departments": ["finance", "operations"],
  "required_intersections": [
    {"family": "invoice", "department": "finance"},
    {"family": "customer_support", "department": "operations"}
  ],
  "minimum_cases": {
    "family": 1,
    "department": 1,
    "intersection": 1,
    "critical": 1
  },
  "assignments": [
    {"case_id": "invoice_case_01", "family": "invoice", "department": "finance", "critical": true},
    {"case_id": "support_case_01", "family": "customer_support", "department": "operations", "critical": false}
  ]
}
```

These minimum counts illustrate the format, not adequate sample sizes.
Choose appropriate thresholds and enough representative cases independently.
Each holdout has one family, one department, and an explicit critical
boolean. There are no inferred labels, default noncritical cases or
development assignments. Every declared family and department is included,
as are every observed intersection and each expressly required intersection.
An expected stratum with zero cases fails its count gate. The critical
stratum always exists and requires at least its independently declared
minimum. This tool cannot determine which labels or risks should have
been declared.

```sh
python -m evals.task_context_pilot_strata freeze \
  --plan plan.json --plan-sha256 "$PLAN_PIN" \
  --materials materials.json --criteria criteria.json \
  --criteria-sha256 "$CRITERIA_PIN" \
  --specification strata-spec.json --output strata.json --confirm-local
```

Save the printed strata digest in the independently controlled review
record before observing holdout outcomes. Canonicalization removes list
order differences for labels, required cross-cells and case assignments.
It does not change membership. The program cannot verify when the digest
was recorded or whether selection was representative.

## Recompute after independent review

Use the existing local collector, blinded reviewer workflow and economics
cost template. The same private artifacts are passed directly into the
existing pilot review; a previously saved summary is not accepted as a
substitute for retained attempts.

```sh
python -m evals.task_context_pilot_strata review \
  --plan plan.json --plan-sha256 "$PLAN_PIN" \
  --materials materials.json --criteria criteria.json \
  --criteria-sha256 "$CRITERIA_PIN" \
  --strata strata.json --strata-sha256 "$STRATA_PIN" \
  --directory private-runs --packet review-packet.json \
  --key private-key.json --key-sha256 "$KEY_PIN" \
  --reviews independent-reviews.json --costs cost-spec.json \
  --costs-sha256 "$COST_PIN" --output private-strata-review.json \
  --confirm-local
```

The report links the exact original pilot review and decision digests.
It contains per-arm bounds and paired candidate-minus-control bounds for
each group, using the existing case-level replicate rules. Missing or
interrupted attempts stay unresolved, and a known consequential wrong
action in any critical case violates that group's zero-harm threshold.
A failed pooled gate cannot be overridden by a subgroup pass. A failed
subgroup cannot be overridden by a pooled pass. Only the preregistered
primary arm controls the decision, but all three arms remain visible.

No cost is assigned to overlapping groups, because the fixed-cost
allocation is not independently established. The original pooled economic
gates remain mandatory. Group counts must not be summed; one case can
appear in several groups. This report does not include the full original
review; retain it separately using the existing pilot gate and verify
its digest against this report. Recomputations are not an atomic snapshot.

A pass means only that the submitted review and declared cost criteria
were met on this finite sample, and still requires human review. There
is no population inference, reviewer independence attestation, source
outcome verification, representativeness proof or rollout permission.
The report and frozen specification contain private case identifiers and
business-group labels; inspect and protect them before sharing.

## Tests

```sh
python -m pytest -q tests/test_task_context_pilot_strata.py \
  tests/test_task_context_pilot_strata_integration.py \
  tests/test_task_context_pilot_gate.py \
  tests/test_task_context_pilot_gate_integration.py
```

The integration fixture uses a local synthetic HTTP endpoint and retained
output files, not a real provider or actual enterprise customer outcomes.
