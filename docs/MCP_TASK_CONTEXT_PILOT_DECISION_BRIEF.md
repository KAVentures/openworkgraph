# Minimized enterprise pilot decision brief (#1663)

This tool produces a read-only aggregate projection of the original
complete [matched provider suite](MCP_TASK_CONTEXT_PILOT_PROVIDER_SUITE.md)
for authorized enterprise decision reviewers. It is not a public report,
provider ranking, ROI calculation, commercial claim or deployment approval.

The original complete suite is independently recomputed from all original
private inputs. The brief refuses to use a stale or altered result.
Raw cases, prompts, model output, grades, reviewer IDs, source records,
local file paths and slot IDs are not exported. Provider and model names
are replaced by ordinal member labels in the original suite order.

The original suite and review fingerprints, exact aggregate counts,
decisions, and ordinal member order may still be sensitive or linkable.
The tool does not verify anonymization or suitability for external
distribution. Review the report and use your organization's approved
retention, confidentiality and disclosure policies.

## Freeze the release policy

Complete the original evaluation first, including its independent
reviewer sessions, costs, effort, source evidence where required, and
all original quality, safety and strata gates. Retain the original
suite and suite-review digests independently.

Choose an explicit minimum case count for numerical disclosure.
For instance, a value of 5 suppresses per-member numeric outcome, cost
and effort detail when the common holdout has fewer than five cases.
Joint-source numeric detail has its own applicable-case count.
Cross-provider numeric consistency likewise uses the unique case count.

Small-case decisions, gate states and case counts remain visible.
Suppression is not differential privacy, anonymization or protection
against inference from other reports. It does not change any original
acceptance threshold or hide negative decisions.

```sh
COMMON=(
  --suite-sha256 "$SUITE_PIN"
  --suite-review-sha256 "$ORIGINAL_REVIEW_PIN"
  --confirm-local
)
python -m evals.task_context_pilot_decision_brief specification \
  "${COMMON[@]}" --minimum-cases 5 --output private/brief-policy.json
```

The example chooses five as a disclosure convention, not a statistically
or legally sufficient threshold. Choose an appropriate policy with the
authorized company review team. The printed canonical digest binds the
original suite, original review and threshold. Retain it independently.

## Build the complete minimized brief

```sh
python -m evals.task_context_pilot_decision_brief build \
  "${COMMON[@]}" --members private-members \
  --suite private/suite.json --specification private/brief-policy.json \
  --specification-sha256 "$POLICY_PIN" \
  --output private/decision-brief.json --markdown private/decision-brief.md
```

Use the original complete review-ready member layout. The tool calls
the original full suite reviewer and checks the independently retained
suite-review digest. It does not accept a standalone edited summary as
evidence. Joint-required suites still require all original source
inputs and local reconciliation; an output-only substitute is refused.

The canonical JSON report includes:

- Original complete suite disposition and every original member decision.
- Distinct ordinal member labels and explicit review mode/evidence scope.
- Common unique holdout case count, provider count and planned slots;
  repeated provider cases are not pooled into independent samples.
- When disclosed, exact finite-panel known-true/known-false/unknown
  counts and rational bounds for stable success and consequential wrong
  action per arm; primary-minus-control paired differences and counts.
- Declared cost per quality-qualified successful attempt, using the
  original denominator and currency, without verified billing claims.
- Full declared implementation effort across both folds, including
  known and unknown components, measured/estimated/allocated/declared-zero
  basis counts and primary-versus-control contrast; no cash savings.
- Original effort gate, original joint source-evidence and document
  coverage gate states, and source-specific aggregate bounds if allowed.
- Aggregate cross-provider case consistency and range of within-provider
  contrast bounds, with no provider ranking or population inference.

Unknown values remain unknown. Suppressed numeric metrics are null.
A failed or unresolved original decision is never converted to success
by suppression. A favorable complete suite decision still requires
independent implementation review.

The optional Markdown file is a human-readable subset of the canonical
JSON brief, including original decisions, declared costs and effort,
finite-panel bounds and original joint gate states. It is not a second
acceptance decision or a replacement for the canonical brief.

Both output files are exclusive new local files in private directories.
Keep the original private artifacts and independent pins for audit.
The tool never distributes the report externally.

## Reproduce the exact canonical brief

```sh
python -m evals.task_context_pilot_decision_brief build \
  "${COMMON[@]}" --members private-members \
  --suite private/suite.json --specification private/brief-policy.json \
  --specification-sha256 "$POLICY_PIN" \
  --verify-report private/decision-brief.json
```

The verification recomputes the original suite and compares exact
canonical output bytes. A new review, changed policy or altered
original artifacts requires deliberate investigation and new independent
pins. A matching brief does not verify actual provider transmission,
reviewer identity, billing, business outcomes, causality or deployment
readiness.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_decision_brief.py \
  tests/test_task_context_pilot_provider_suite.py \
  tests/test_task_context_pilot_coordinator.py
```

Synthetic tests cover exact original single/dual decisions, small-group
suppression, retained negative and unknown results, joint evidence,
independent digest changes, removal of private identifiers, and exact
CLI output reproduction.
