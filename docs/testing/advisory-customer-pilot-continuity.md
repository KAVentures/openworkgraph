# Private customer pilot review continuity

The retained customer pilot dashboard is a point-in-time view. The continuity
operator compares two to twelve explicitly ordered retained customer packages
without reopening the original customer source declarations. Every package is
independently checked by the existing retained package inspector and dashboard
projector. The new comparison also recomputes each original acceptance gate
from the exact occurrence roster and threshold. The comparison refuses changed
frozen specification, criteria digest, thresholds, currency, arm mode, slot
identity, or repeated package digest.

## Prepare and retain the index

Keep the package receipt digests from the original independent review. Store
each retained package in its own private, nonoverlapping local directory.
Create a canonical compact JSON object with the following fields:

```json
{"format":"openworkgraph.delivery-advisory-customer-pilot-continuity-index.v1","snapshots":[{"package_root":"/private/pilot/review-1","package_sha256":"<original package digest>"},{"package_root":"/private/pilot/review-2","package_sha256":"<original package digest>"}]}
```

This example has placeholder digests and is intentionally not executable.
The index must use the existing canonical JSON convention (sorted keys, compact
separators, ASCII escaped). The Python helper
`customer_pilot_continuity_operator.specification` (in the full
`evals.task_context_pilot_delivery_advisory_investigation_` namespace)
constructs that object from explicit root/digest pairs. Save the canonical
bytes privately and retain their SHA-256 independently.

## Preview, export, verify

Run all commands in the repository root, with the original retained packages
available locally. Replace paths and digest variables with actual local values.

```sh
python -m evals.advisory_investigation customer-pilot-continuity preview \
  --index "$INDEX" --index-sha256 "$INDEX_PIN" --confirm-local
python -m evals.advisory_investigation customer-pilot-continuity export \
  --index "$INDEX" --index-sha256 "$INDEX_PIN" --output "$REPORT" \
  --expected-sha256 "$REPORT_PIN" --confirm-local
python -m evals.advisory_investigation customer-pilot-continuity verify \
  --index "$INDEX" --index-sha256 "$INDEX_PIN" --output "$REPORT" \
  --expected-sha256 "$REPORT_PIN" --confirm-local
```

Preview prints a logical report digest. Retain it independently before export.
Export requires a new exclusive artifact outside all original package roots.
Verify reproduces the full report and compares exact bytes; it does not
rewrite the original. Use the optional private JSON flag only in a local
environment where terminal history is appropriate.

## Interpret the results

- Every checkpoint counts the entire frozen criterion-observation population.
- Adjacent transitions show exact previous/current declared observations,
  including unknowns and unchanged aggregate counts with changed slots.
- Gate transitions preserve original threshold, numerator, denominator and
  missingness arithmetic rather than treating a state change as proof.
- Historical adverse declarations remain visible with their snapshot ordinals;
  removal from the current declaration is a review requirement, not clearance.
- Declared allocation differences are withheld when either required total is
  missing. They are not verified invoices or actual provider cost savings.
- Strict evidence gate presence remains separate from declared economics.

The index order is a human declaration, not trusted chronology. The package
inspector checks retained bytes and identity links; the continuity operator
recomputes gate arithmetic but does not independently authenticate original
source evidence, business outcomes, assessor independence or provider bills.
There is no causal inference, provider ranking, ROI, deployment approval,
external sharing authorization, automatic retry or execution authority.

Run the dedicated regression suite with:

```sh
python -m pytest -q tests/test_task_context_pilot_delivery_advisory_investigation_customer_pilot_continuity_operator.py
```

The test fixtures are synthetic and use local retained packages only.
