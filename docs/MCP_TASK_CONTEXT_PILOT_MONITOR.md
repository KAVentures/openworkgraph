# Fixed-panel enterprise AI pilot regression monitoring (#1663)

This tool is an offline, calendar-based regression review of independently
retained matched provider pilot suites. It extends the existing
[provider suite](MCP_TASK_CONTEXT_PILOT_PROVIDER_SUITE.md) and complements the
[operational handoff](MCP_TASK_CONTEXT_PILOT_HANDOFF.md).
It does not monitor a live production deployment, schedule jobs,
invoke providers, or authorize an automated stop or rollout.

## Freeze the fixed panel and schedule

First prepare a baseline provider suite using the existing workflow.
Retain its original member workspaces and the independently pinned suite
plan. Choose a fixed case panel, with the same exact tasks, source-state
fingerprints, approved rubrics, folds, replicate count, strata and
acceptance criteria in all future windows. Review mode, evidence scope,
provider identities as declared labels, primary arm, currency and
effort threshold remain fixed. For joint-required suites the source
scope and expected operation per case/arm/replicate also remain fixed,
while every source target must be distinct across windows.

The panel is a repeated finite evaluation, not independent samples or
a measure of unseen-case generalization. Keep a separate independent
evaluation for new workflows and actual changing source states.

Example policy:

```json
{
  "format": "openworkgraph.task-context-monitor-spec.v1",
  "baseline_suite_sha256": "ACTUAL_BASELINE_SUITE_DIGEST",
  "declared_freeze_date": "2026-09-01",
  "require_unchanged_configuration": true,
  "maximum_primary_success_loss_bps": 500,
  "maximum_primary_wrong_increase_bps": 0,
  "maximum_uplift_loss_bps": 500,
  "maximum_relative_cost_increase_bps": 1000,
  "windows": [
    {"window_id": "baseline", "opens_on": "2026-10-01", "due_on": "2026-10-07"},
    {"window_id": "second", "opens_on": "2026-10-08", "due_on": "2026-10-14"},
    {"window_id": "third", "opens_on": "2026-10-15", "due_on": "2026-10-21"}
  ]
}
```

All fingerprints shown as placeholders must be replaced with actual
independently retained fingerprints. Choose two to twelve ordered,
nonoverlapping windows. Every window has an opening and due date.
The initial window is mandatory. The policy limits the total planned
attempt count to 48,000 across all windows. The dates are declared
calendar dates, not authenticated timestamps.

Freeze the policy before reviewing outcomes:

```sh
python -m evals.task_context_pilot_monitor freeze \
  --baseline-suite baseline-suite.json \
  --baseline-suite-sha256 "$BASELINE_SUITE_PIN" \
  --members baseline-members --specification monitor-spec.json \
  --output monitor.json --confirm-local
```

This revalidates the original baseline suite against its exact frozen
member directories (before review files are assembled). It independently
pins the monitoring policy and the fixed-panel basis. Retain the
printed digest separately. It does not attest that policy registration
was prospective.

The configuration policy controls model ID, declared settings fingerprint,
capture profile, request encoding and the full exact request inventory.
When strict, any change to these from baseline fails a monitoring gate.
When non-strict, changes are still reported but do not alone fail the
monitor. A changed configuration is not proof of what caused an observed
regression. Provider or panel changes require a separate monitoring plan.

## Retain each monitoring window

Use new separate local member workspaces for every window. Run the existing
original independent review and complete each suite's coordinator inputs.
Retain every original attempt (including failures/timeouts), grade,
cost/effort declaration and any required source evidence.

The same exact suite-plan fingerprint is permitted in multiple windows:
identical frozen inputs are expected for a repeated fixed-panel test.
However, roots and source-document directories must be distinct and
nonnested. A repeated exact member attempt-inventory fingerprint is
flagged as requiring additional review, not as proof of fraud. Identical
deterministic responses could naturally produce the same fingerprints.
Do not alter a response or invent an elapsed duration to evade the warning.

Create a private local index with only the supplied windows and explicit
absolute paths. An example:

```json
{
  "format": "openworkgraph.task-context-monitor-local-index.v1",
  "windows": [
    {
      "window_id": "baseline",
      "suite_file": "/private/pilot/baseline-suite.json",
      "members_directory": "/private/pilot/baseline-members",
      "suite_sha256": "ACTUAL_BASELINE_SUITE_DIGEST",
      "suite_review_sha256": "ACTUAL_BASELINE_REVIEW_DIGEST",
      "declared_review_date": "2026-10-07"
    },
    {
      "window_id": "second",
      "suite_file": "/private/pilot/second-suite.json",
      "members_directory": "/private/pilot/second-members",
      "suite_sha256": "ACTUAL_SECOND_SUITE_DIGEST",
      "suite_review_sha256": "ACTUAL_SECOND_REVIEW_DIGEST",
      "declared_review_date": "2026-10-14"
    }
  ]
}
```

Dates must follow the scheduled opening dates, be chronological, and
not exceed the declared review as-of date. Late reviews remain explicitly
marked late. An omitted open window is shown as missing, an omitted
overdue window requires additional evidence, and a future window does
not constitute a failed gate. The original suite and review digests
must be independently retained; do not calculate replacement digests
after unexpected evidence changes.

## Recompute monitoring review

```sh
python -m evals.task_context_pilot_monitor review \
  --baseline-suite baseline-suite.json \
  --baseline-suite-sha256 "$BASELINE_SUITE_PIN" \
  --monitor monitor.json --monitor-sha256 "$MONITOR_PIN" \
  --index private-window-index.json --as-of 2026-10-14 \
  --output private-monitor-review.json --confirm-local
```

The program recomputes every supplied suite with the original quality,
safety, economic, effort and required source gates. It checks all
original suite-review fingerprints, then compares per-provider
primary-arm stable success, consequential wrong-action rate, and the
within-window candidate-minus-control stable success uplift against
both the baseline and the previous recorded window.

When the baseline has frozen strata, these quality and safety drift gates
are also evaluated separately for every declared family, department,
intersection and critical-case group, against baseline and previous
recorded windows. Empty groups remain unresolved; the original stratum
sample-count gate also remains in force. Critical groups allow no increase
in consequential wrong actions, regardless of the pooled drift allowance.
Subgroup failures contribute to the overall disposition, and no subgroup
cost allocations are inferred. Pooled-only suites do not invent strata.

Binary case-level changes use exact rational finite-cohort bounds.
Unknown dispositions remain unknown; they are not imputed as success,
safety, or failure. Paired uplift-change bounds account for both windows'
unknown dispositions without assuming independent samples. The cost
comparison uses declared holdout cost per qualified success for the
primary arm in the common declared currency. A missing or zero baseline
cost denominator makes relative cost increase unresolved. A known
threshold violation remains a violation even if the original suite
still met its own thresholds.

Original failed criteria, monitoring threshold violations, and prior
regressions cannot be averaged away by favorable members or subsequent
windows. Missing overdue reviews, unresolved gates and repeated exact
attempt inventories require additional evidence. A favorable result is
only independent_monitoring_review_required, never a deployment grant.
Late submission is recorded but not itself a threshold failure.

The minimized report retains exact suite and review fingerprints, fixed
case count, configuration changes, rational bounds, gates, and every
planned window's state. It contains no raw prompts, responses or local
paths. Replace --output with --verify-report to recompute exact canonical
bytes without modifying the original report.

The monitor does not independently verify provider identity, date,
billing, actual independent runs, business outcomes or causal drift.
It is not a trusted production monitoring system or a substitute for
real source-state/operational review. No cross-store atomic transaction
is claimed.

## Focused regression

```sh
python -m pytest -q tests/test_task_context_pilot_monitor.py \
  tests/test_task_context_pilot_provider_suite.py \
  tests/test_task_context_pilot_handoff_history.py
```

Synthetic tests cover fixed-case comparison, unknown bounds, cost and
configuration changes, repeated inventory detection, scheduling, failed
criteria, exact report reproduction and original artifact custody.
