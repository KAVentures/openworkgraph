# Joint output-quality and retained source-evidence acceptance (#1663)

This optional local review connects the existing private workspace review
to the existing retained project source-cohort review for action-oriented
holdout cases. It does not replace either original review. Read-only
information tasks remain evaluated by their original rubric and do not
acquire fictitious source-operation requirements.

## Declare the additional criteria

First create the exact independently pinned
[pilot workspace](MCP_TASK_CONTEXT_PILOT_WORKSPACE.md) and
[prospective source cohort](MCP_TASK_CONTEXT_PILOT_SOURCE_COHORT.md).
The source cohort must explicitly select every applicable arm and
replicate, using isolated source targets, and account for every holdout
case. Do not select only the successful cases after observing results.

Have the independent coordinator declare the additional joint criteria
before testing. Example:

```json
{
  "format": "openworkgraph.task-context-joint-evidence-spec.v1",
  "minimum_source_cases": 1,
  "minimum_document_coverage_bps": 10000,
  "minimum_primary_joint_success_bps": 9000,
  "maximum_primary_joint_success_loss_bps": 500
}
```

These example thresholds and sample size are illustrative, not a
recommendation for adequate statistical power or commercial acceptance.
The primary arm is inherited from the workspace's original criteria.

The document coverage threshold is evaluated separately in each of the
three arms, at the case level: all planned replicates of a case need
their original source documents reviewed without a reference warning.
A document can satisfy coverage while the operation remains not
established. Coverage is not a success or safety metric.

The stable joint evidence criterion counts a case only when every
replicate is both output-qualified according to the original independent
review and supported by clean historical operation evidence. It does not
count a missing or stale receipt as a proven failed operation; it keeps
the possible disposition unknown. Paired loss bounds compare the
primary arm against control on the same declared action cases.

Freeze the additional criteria using the existing local OWG store:

```sh
python -m evals.task_context_pilot_joint_evidence freeze \
  --workspace private-workspace --workspace-sha256 "$WORKSPACE_PIN" \
  --source-plan private-source-plan.json --source-plan-sha256 "$SOURCE_PLAN_PIN" \
  --specification joint-spec.json --output joint-criteria.json --confirm-local
```

Retain the printed digest independently. The software cannot establish
that this registration was actually prospective or that the declared
cases are representative.

## Recompute both original reviews

After operating the planned pilot, collect the original output grading,
cost declarations, and exact original retained source-check documents.
Prepare the frozen
[workspace review session](MCP_TASK_CONTEXT_PILOT_WORKSPACE_REVIEW.md)
using its existing single- or dual-review workflow. Keep every planned
attempt and use an explicit null source assignment for missing documents.

For a single-review workspace:

```sh
python -m evals.task_context_pilot_joint_evidence review-single \
  --workspace private-workspace --workspace-sha256 "$WORKSPACE_PIN" \
  --source-plan private-source-plan.json --source-plan-sha256 "$SOURCE_PLAN_PIN" \
  --joint-criteria joint-criteria.json --joint-criteria-sha256 "$JOINT_CRITERIA_PIN" \
  --assignments private-source-assignments.json --assignments-sha256 "$ASSIGNMENTS_PIN" \
  --documents private-source-documents \
  --packet reviewer-packet/packet.json \
  --key coordinator/key.json --key-sha256 "$KEY_PIN" \
  --session coordinator/session.json --session-sha256 "$SESSION_PIN" \
  --reviews independent-review.json \
  --costs cost-spec.json --costs-sha256 "$COST_PIN" \
  --output private-joint-review.json --confirm-local
```

For a dual-review workspace, use the existing independent reviewers and
third-person adjudication workflow before the following command:

```sh
python -m evals.task_context_pilot_joint_evidence review-dual \
  --workspace private-workspace --workspace-sha256 "$WORKSPACE_PIN" \
  --source-plan private-source-plan.json --source-plan-sha256 "$SOURCE_PLAN_PIN" \
  --joint-criteria joint-criteria.json --joint-criteria-sha256 "$JOINT_CRITERIA_PIN" \
  --assignments private-source-assignments.json --assignments-sha256 "$ASSIGNMENTS_PIN" \
  --documents private-source-documents \
  --packet reviewer-packet/packet.json \
  --key coordinator/key.json --key-sha256 "$KEY_PIN" \
  --session coordinator/session.json --session-sha256 "$SESSION_PIN" \
  --first first-review.json --second second-review.json \
  --dispute-packet adjudicator-packet/packet.json \
  --checkpoint adjudication-coordinator/checkpoint.json \
  --checkpoint-sha256 "$CHECKPOINT_PIN" --decisions third-review.json \
  --costs cost-spec.json --costs-sha256 "$COST_PIN" \
  --output private-joint-review.json --confirm-local
```

The joint review recomputes both original reviews from exact retained
private artifacts, not from supplied summary reports. It checks all
planned slot identities, attempt dispositions and inventory pins and
refuses changed project references or source documents. It is not an
atomic cross-store snapshot. It preserves the original review mode,
preregistered strata, cost gates and unresolved adjudication issues.

The minimized joint report records both original review digests, the
applicable source slots, case-level bounds and paired differences,
document coverage gates and the combined review decision. Keep both
original full reports separately for audit. To reproduce the joint
report with the same original artifacts, replace `--output` with
`--verify-report private-joint-review.json`. This does not overwrite the
saved file. All report outputs belong outside reviewer directories,
the workspace and the source document inventory.

## Interpret the combined result

* A prior quality, safety or cost failure remains a failure.
* Missing source documentation or unresolved historical source evidence
  cannot produce an otherwise unqualified passing decision.
* A clean historical operation can coexist with a failed AI output or
  even a missing AI attempt. It never substitutes for output review.
* Known failure of the joint threshold is a criterion failure;
  uncertainty or insufficient document coverage requires more evidence.
* A pass is still only a declared finite-cohort result requiring
  independent review. It does not authorize deployment.

Historical operation status cannot establish agent causality, actual
provider transmission, source-target association, current state,
business success, customer outcomes, population-level improvement or
causal ROI. The additional evidence gate is not proof of any of these.
Keep reports and original inputs private. The CLI performs no model
invocation, provider read or business write.

## Regression tests

```sh
python -m pytest -q tests/test_task_context_pilot_joint_evidence.py \
  tests/test_task_context_pilot_source_cohort.py \
  tests/test_task_context_pilot_workspace_review.py \
  tests/test_project_source_cohort.py
```

These tests use real deterministic review logic with substituted retained
source-check boundaries. Full server, connector, browser and authorized
customer-pilot acceptance remain necessary.
