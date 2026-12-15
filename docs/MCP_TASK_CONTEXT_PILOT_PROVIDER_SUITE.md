# Matched multi-provider enterprise pilot suites (#1663)

This tool coordinates two to eight independently prepared customer-operated
AI workspaces. It compares OWG context against native AI control **within**
each declared provider, then reports consistency across the same finite
holdout population. It does not rank providers, treat repeated case
evaluations as independent samples, invoke AI, or authorize deployment.

## Prepare comparable workspaces

Use the existing
[private pilot workspace](MCP_TASK_CONTEXT_PILOT_WORKSPACE.md) for each
provider. The suite requires exact matching case order, case IDs, folds,
source-state fingerprints, task fingerprints, approved rubrics and
ground-truth reviewer declarations, replicate counts, acceptance
thresholds and optional department/workflow/risk strata. Provider
model/settings and exact prepared request bytes may differ because
clients have different formats. Keep the intended arm meaning, access
scope, documentation and source conditions comparable independently;
the tool cannot verify semantic equivalence, actual transmission or
provider identity.

Use one private parent directory with one member subdirectory per
opaque ID. Each member contains its own complete workspace. The
member roots must be distinct and nonnested. For example:

```text
private-provider-members/
  provider_a/
    workspace/
  provider_b/
    workspace/
```

Choose the same review mode for every member. For action-oriented cohorts
that require retained source-operation evidence, choose
`joint_required`, include independently frozen source plans and joint
criteria in each member directory, and retain every original source
document separately. See
[MCP_TASK_CONTEXT_PILOT_SOURCE_COHORT.md](MCP_TASK_CONTEXT_PILOT_SOURCE_COHORT.md)
and [MCP_TASK_CONTEXT_PILOT_JOINT_EVIDENCE.md](MCP_TASK_CONTEXT_PILOT_JOINT_EVIDENCE.md).
The source applicability, expected operation per case/arm/replicate,
and joint thresholds must match across members. Every attempt must
use a distinct source target, including across providers. For read-only
output evaluation only, use `output_only`, explicitly acknowledge the
scope, and leave the source/joint pins null. This cannot establish
whether a real source operation occurred.

Example prospective specification (replace placeholder pins with the
actual independently retained digests):

```json
{
  "format": "openworkgraph.task-context-provider-suite-spec.v1",
  "review_mode": "single",
  "evidence_scope": "output_only",
  "minimum_effort_reduction_bps": 2000,
  "members": [
    {
      "member_id": "provider_a",
      "workspace_sha256": "ACTUAL_WORKSPACE_A_DIGEST",
      "source_plan_sha256": null,
      "joint_criteria_sha256": null
    },
    {
      "member_id": "provider_b",
      "workspace_sha256": "ACTUAL_WORKSPACE_B_DIGEST",
      "source_plan_sha256": null,
      "joint_criteria_sha256": null
    }
  ]
}
```

For joint scope replace null source and joint pins with the exact pins
and add `source-plan.json` and `joint-criteria.json` to each member
directory. The freeze command runs on the local OWG installation for
joint scope; no provider source read is performed. Freeze before
evaluating the outcomes:

```sh
python -m evals.task_context_pilot_provider_suite freeze \
  --members private-provider-members --specification suite-spec.json \
  --output suite.json --confirm-local
```

Retain the printed suite digest independently. This is not a trusted
timestamp and does not attest prospective registration.

## Record implementation person-time

Each member must supply a complete implementation effort specification,
independently pinned. The template is available from the local Python
helper:

```python
from evals import task_context_pilot_workspace as ws
from evals import task_context_pilot_effort as effort
from evals import task_context_ablation as ab

# root and workspace_pin are the member's exact private workspace and pin.
_, artifacts, _ = ws.open_workspace(root, workspace_pin)
template = effort.template(artifacts["plan"], workspace_pin)
# After completing the declarations, independently retain ab.digest(template).
```

For each fold and arm declare fixed setup, maintenance and training.
For every case and arm declare discovery, skill authoring,
implementation review and handoff. Each component is either null
(unknown) or a bounded integer person-minute declaration:

```json
{"person_minutes": 45, "basis": "measured", "source_sha256": "ACTUAL_TIMESHEET_DIGEST"}
```

Allowed bases are measured, estimated, allocated, and declared_zero.
Measured/allocated require a digest reference; declared_zero requires
zero and a null source reference. The program does not validate the
underlying timesheet or allocation. Exclude task-runtime elapsed time
and per-attempt review already covered by the existing economics
workflow. Sum actual person-time, not calendar elapsed time, and
allocate shared work consistently across arms/providers before entry.
Do not duplicate shared work or omit development costs. Unknown cells
block complete totals. A zero control denominator blocks a relative
reduction estimate even if all components are otherwise known.

The optional minimum effort reduction threshold is measured over both
development and holdout, including fixed work. It is a separately
declared gate for each provider, not a financial savings calculation.
A null threshold reports effort without making it an acceptance
criterion. The original task quality, safety, and cost gates remain
mandatory.

## Complete review inputs

Operate each member with its existing AI client. Record every planned
attempt, including failures and timeouts. Prepare each member's
[workspace review session](MCP_TASK_CONTEXT_PILOT_WORKSPACE_REVIEW.md)
with the frozen suite review mode. Keep reviewer packets and coordinator
keys disjoint during review. Once reviews are collected, the coordinator
assembles a private `review.json` per member. It contains actual JSON
objects, not file path references:

- `packet`, `key`, `key_sha256`, `session`, `session_sha256`
- `costs`, `costs_sha256`, `effort`, `effort_sha256`
- Single mode: `reviews`
- Dual mode: `first`, `second`, `dispute_packet`, `checkpoint`,
  `checkpoint_sha256`, `decisions`

The suite's coordinator-only review file contains the private mapping;
never send it to graders or expose it through MCP. Digests must be the
independently retained pins, not replacement hashes calculated after an
unexpected change. All files remain private. Joint scope also requires
`assignments.json`, `assignments-pin.json` (the JSON string digest),
and `source-documents/` per member, using the existing source-cohort
format. No unrelated files are accepted in member directories.

```sh
python -m evals.task_context_pilot_provider_suite review \
  --members private-provider-members --suite suite.json \
  --suite-sha256 "$SUITE_PIN" --output private-suite-review.json \
  --confirm-local
```

The program recomputes each original single/dual workspace review,
including quality, safety, subgroup and cost gates. Joint scope
also recomputes each original joint retained source review and
requires its output-review digest to match. It reports separately
the original output-only decision and the joint evidence decision.
It validates declared cost provider/model/currency and complete
effort input. All planned providers must be present. The suite checks
the attempt inventories again after all reviews; there is no atomic
cross-store transaction.

The resulting report includes member-level declared gates, exact
digest references, cost per qualified success, implementation effort
and within-provider paired quality/safety contrast bounds. The
cross-provider consistency matrix uses unique holdout cases, not
pooled case-provider observations. Its range is a finite descriptive
envelope of within-provider bounds. It is not a confidence interval
or a provider ranking. The matrix concerns submitted output grades
only; joint evidence coverage and gates remain separately visible
for each member.

Any failed member gate fails the suite, and any unresolved required
gate requires more evidence. A pass still requires independent
review. Replace `--output` with `--verify-report private-suite-review.json`
to reproduce exact canonical bytes without overwriting the result.
No actual customer outcomes, source causality, provider identity,
time sources, billing, causal ROI, representative sampling or
deployment permission are established by this tool.

## Focused regression

```sh
python -m pytest -q tests/test_task_context_pilot_provider_suite.py \
  tests/test_task_context_pilot_effort.py \
  tests/test_task_context_pilot_joint_evidence.py \
  tests/test_task_context_pilot_workspace_review.py
```

Fixtures use synthetic declared providers and outcomes, with the
existing deterministic review paths and substituted local source
checker boundaries. A real matched enterprise pilot and full
integrated repository acceptance remain necessary.
