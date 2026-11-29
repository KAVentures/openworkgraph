# External pilot historical source-operation review (#1663)

This optional local operator workflow connects a private matched AI pilot
workspace to the existing OWG retained project source-check reviewer.
It does not replace the independently reviewed output and economics
pipeline, invoke an AI client, request a provider read or change source
records. It is intended for controlled action-oriented test cohorts in
an authorized isolated environment, not routine read-only information
tasks or arbitrary live customer records.

## Declare the exact source-check scope

Start with an independently pinned workspace created with the
[private workspace tool](MCP_TASK_CONTEXT_PILOT_WORKSPACE.md).
Before any outcomes are known, have the independent coordinator declare
source-check applicability for every holdout case:

* `source_operation_required`: each planned arm and replicate requires
  a distinct observed record and an exact confirmed project operation.
* `read_only_information_task`: no source mutation is an intended
  outcome; grade the output using the original independent rubric.
* `no_supported_source_operation`: the currently supported source checks
  cannot establish the expected operation. This is a declared limitation,
  not a pass, and should not be used to exclude difficult cases silently.

The current scope supports the existing confirmed operations:
GitHub PR merged, Stripe invoice paid, Stripe refund processor succeeded,
and Jira issue resolved. These are historical operational states, not
evidence of a customer outcome. Use existing project/process setup,
confirmed terminal expectations, and permitted observed opaque record
references. Do not invent references or create transactions merely
to populate the pilot. Source targets must be isolated across the
planned attempts; a record cannot serve multiple arms or replicates.

The source specification has this shape (the actual slot IDs must be
copied from the workspace plan; the example is only an excerpt of a
complete declaration):

```json
{
  "format": "openworkgraph.task-context-source-cohort-spec.v1",
  "case_scope": [
    {"case_id": "invoice01", "basis": "source_operation_required"},
    {"case_id": "support02", "basis": "read_only_information_task"}
  ],
  "targets": [
    {
      "slot_id": "ACTUAL_PLANNED_SLOT_SHA256",
      "idea_id": "idea_actual",
      "project_id": "project_actual",
      "idea_revision": 3,
      "terminal_activity_id": "settlement",
      "expected_operation": "stripe_invoice_paid",
      "resource_ref": "owg:r:0123456789abcdef0123456789abcdef"
    }
  ]
}
```

Include all holdout cases exactly once and all applicable slots in all
three arms, including replicates. Development cases and non-applicable
slots cannot be included in the target list. Each project must retain
the exact same idea revision, project specification and process
reference throughout review. Source target associations are explicit
operator declarations, not automatically verified correspondences to
the test case's source-state artifact.

Run the following command on the locally installed OWG system with
access to the correct authorized local project store:

```sh
python -m evals.task_context_pilot_source_cohort freeze \
  --workspace private-workspace --workspace-sha256 "$WORKSPACE_PIN" \
  --specification source-cohort-spec.json \
  --output private-source-plan.json --confirm-local
```

This checks local project expectations and freezes the exact workspace,
source-target and project basis. Independently retain the printed
source-plan digest before the pilot. The command cannot establish that
the declaration was prospective or that the selected population is
representative. No source provider is contacted.

## Collect original retained source-check documents

Operate the pilot using the existing workspace attempt workflow and
separately use the existing OWG project source-check interface where
a source read has been explicitly authorized. Retain the exact
original UTF-8 download, not a copied summary or reserialized JSON.
Do not perform unauthorized writes or attempt to change the source
state to make a review pass.

Create a new private directory for only the selected source-check
downloads. Name each file by its exact SHA-256 digest followed by
`.json`. Leave a missing document explicit rather than creating a
synthetic receipt. The source documents may contain sensitive company
data; do not share the directory with model-output reviewers.

Generate the complete document assignment template:

```sh
python -m evals.task_context_pilot_source_cohort template \
  --workspace private-workspace --workspace-sha256 "$WORKSPACE_PIN" \
  --source-plan private-source-plan.json --source-plan-sha256 "$SOURCE_PLAN_PIN" \
  --output private-source-assignments.json --confirm-local
```

Fill each planned applicable slot with the exact source document digest
or null. Retain every applicable slot; duplicate, extra or unassigned
documents are refused. Independently retain the canonical digest of
the completed assignment JSON using the existing canonical JSON
hashing convention (`evals.task_context_ablation.digest`).

## Reconcile source evidence

```sh
python -m evals.task_context_pilot_source_cohort review \
  --workspace private-workspace --workspace-sha256 "$WORKSPACE_PIN" \
  --source-plan private-source-plan.json --source-plan-sha256 "$SOURCE_PLAN_PIN" \
  --assignments private-source-assignments.json --assignments-sha256 "$ASSIGNMENTS_PIN" \
  --documents private-source-documents --output private-source-review.json \
  --confirm-local
```

The existing project source-cohort reviewer checks the original
document against the locally retained export digest and current
project expectation basis. Larger cohorts are divided into bounded
batches using the existing 25-case reviewer limit. The wrapper retains
unique targets and document assignments across all batches and checks
the project basis, document inventory and attempt inventory before
returning. It does not create an atomic cross-store snapshot. Changed
or unavailable retained references require investigation rather than
relabeling an old check as current.

The report shows each planned holdout slot, attempt disposition,
applicability, retained document reference, historical operation status
and local reference warnings. It separates missing documents, not
established operations, clean historical verification and stale or
otherwise review-required local references. A historically verified
source record can coexist with a failed or missing AI attempt. This
is explicitly reported, not converted into AI task success. Raw
source document bodies and opaque resource references are omitted
from the report, although the report remains private.

Keep the independently recomputed workspace output quality, safety,
cost and subgroup reports separately. This source report never
overrides any of their gates. Historical source operation verification
does not establish the AI caused it, the task succeeded, the same
source snapshot was used, permission existed, a business objective
was achieved or the current source state remains the same. Use actual
independent outcome verification and company-controlled deployment
approval for any further business decisions.

## Regression tests

```sh
python -m pytest -q tests/test_task_context_pilot_source_cohort.py \
  tests/test_project_source_cohort.py \
  tests/test_task_context_pilot_workspace.py \
  tests/test_task_context_pilot_workspace_review.py
```

The focused tests exercise the real shared source-cohort reconciliation
with substituted local retained-check boundaries. Live server/database,
authorization, connector and actual business-outcome acceptance are
still required.
