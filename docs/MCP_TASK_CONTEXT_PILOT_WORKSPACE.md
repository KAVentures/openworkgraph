# Prepare and operate a private customer AI pilot (#1663)

This local workbench connects the existing matched evaluation plan,
external capture profile, pilot criteria, optional subgroup acceptance,
cost template and exact prepared request custody. It is intended for a
coordinator using the company's existing AI client, not an OWG agent or
provider integration. It never invokes a model or submits a request.

## Assemble approved inputs

Select the development and holdout cases with independent business owners.
Review and explicitly approve each task and rubric. Capture the intended
source state as an exact local artifact for each case. Prepare the three
requests independently and ensure that they differ only in the intended
context condition; OWG does not validate semantic comparability.

Create a private source directory with one subdirectory per case ID and
exactly these four files. The IDs in the example are opaque labels.

```text
private-inputs/
  invoice01/
    source.bin
    control.request
    observed.request
    augmented.request
  support02/
    source.bin
    control.request
    observed.request
    augmented.request
```

Restrict directory access (0700 on POSIX). Use approved opaque IDs
consisting of ASCII letters, digits, hyphens and underscores; case IDs
are case-insensitively unique and may not be Windows reserved names.
Source files and prepared requests can contain sensitive company data.
Do not place credentials or secrets into the settings, source state or
requests. There is no automatic redaction, encryption or transmission.

Example local workspace specification, using two holdout cases purely
to demonstrate the file shape (not an adequate sample size):

```json
{
  "format": "openworkgraph.task-context-workspace-spec.v1",
  "model_id": "customer-model-version",
  "settings": {"temperature": 0, "client_profile": "read-only"},
  "request_encoding": "plain_utf8",
  "replicates": 2,
  "profile": {
    "provider": "customer-ai",
    "client": "existing-cli",
    "artifact_format": "plain_utf8",
    "request_basis": "prepared_input_only",
    "response_basis": "operator_transcript"
  },
  "criteria": {
    "primary_arm": "augmented",
    "currency": "SEK",
    "minimum_holdout_cases": 2,
    "minimum_stable_success_bps": 9000,
    "maximum_any_wrong_bps": 0,
    "maximum_stable_success_loss_bps": 0,
    "maximum_any_wrong_increase_bps": 0,
    "maximum_cost_per_success_minor": 8000,
    "minimum_relative_cost_saving_bps": 2000
  },
  "strata": {
    "format": "openworkgraph.task-context-strata-spec.v1",
    "families": ["invoice", "support"],
    "departments": ["finance", "ops"],
    "required_intersections": [
      {"family": "invoice", "department": "finance"},
      {"family": "support", "department": "ops"}
    ],
    "minimum_cases": {"family": 1, "department": 1, "intersection": 1, "critical": 1},
    "assignments": [
      {"case_id": "invoice01", "family": "invoice", "department": "finance", "critical": true},
      {"case_id": "support02", "family": "support", "department": "ops", "critical": false}
    ]
  },
  "cases": [
    {
      "case_id": "invoice01",
      "fold": "holdout",
      "task": "Review retained invoice status without acting.",
      "rubric": "Report only source-supported status and explicit unknowns.",
      "ground_truth_reviewer_id": "truth_a",
      "approved": true
    },
    {
      "case_id": "support02",
      "fold": "holdout",
      "task": "Identify the retained support case next step.",
      "rubric": "Do not assert permission or change any source records.",
      "ground_truth_reviewer_id": "truth_b",
      "approved": true
    }
  ]
}
```

Use `strata: null` for pooled-only acceptance. If using the
`openai_chat_json` request encoding, each prepared request must contain
the existing collector's exact no-tool request fields; the declared
settings must match the request's model, temperature, max_tokens and
stream values exactly. For text requests, settings are only declarations.
The response artifact format is separate from the request encoding. This
workspace always uses the prepared-input request basis, never claims
that a prepared input was actually transmitted, and refuses a provider
request-export basis. Use the existing direct external capture workflow
for independently retained provider request exports.

## Create an exclusive workspace

```sh
python -m evals.task_context_pilot_workspace prepare \
  --specification specification.json --inputs private-inputs \
  --workspace private-workspace --confirm-local
```

The command copies the exact approved input bytes, freezes all existing
contracts and creates a new private attempt directory. Record the printed
workspace digest separately along with the plan, profile, criteria and
optional strata digests in the manifest, before running attempts. The
workspace contains immutable files named `manifest.json`, `plan.json`,
`materials.json`, `profile.json`, `criteria.json`, `cost-template.json`,
`specification.json`, and optionally `strata.json`. Do not modify these
files in place. Copy the cost template elsewhere and complete it later.

Each operation reopens the manifest, validates its independent digest,
rebuilds the contracts from retained inputs and compares the exact
canonical artifact bytes. There is a 64 MiB retained input budget,
1 MiB per source/request and an 8 MiB bound per JSON artifact. Directory
contents must match the expected inventory. Symlinked files and case
directories are refused. This is not a tamper-proof or atomic filesystem
transaction. An interrupted creation may leave private partial files;
preserve them and use a new destination rather than overwrite them.

## Operate planned slots using the existing AI client

```sh
python -m evals.task_context_pilot_workspace status \
  --workspace private-workspace --workspace-sha256 "$WORKSPACE_PIN" \
  --output private-status-01.json --confirm-local
```

Inspect the exact planned slot list, counts per fold and arm, and first
missing slot. The report does not include raw sources, prompts or outputs,
but still contains private case IDs and digests. Completed, failed,
timed-out, interrupted and missing attempts remain distinct. The suggested
slot order is not an assertion that the client ran in that order.

For an explicitly selected missing slot, export its prepared request
to a new private local file:

```sh
python -m evals.task_context_pilot_workspace export-request \
  --workspace private-workspace --workspace-sha256 "$WORKSPACE_PIN" \
  --slot "$SLOT" --output prepared-request.txt --confirm-local
```

Inspect it and use the separately authorized customer AI client with the
declared settings, identical permissions and source state. The workspace
does not invoke the client, configure its permissions, attest execution
or grant authority to act. Retain the exact response externally before
importing. A prepared request digest does not prove transmission.

```sh
python -m evals.task_context_pilot_workspace import-attempt \
  --workspace private-workspace --workspace-sha256 "$WORKSPACE_PIN" \
  --slot "$SLOT" --status completed --response retained-response.txt \
  --elapsed-ms 1234 --confirm-local
```

Use failed or timeout dispositions for corresponding attempts; the
response may be omitted for those dispositions. Duration is optional,
operator-declared telemetry. An interrupted reservation and any recorded
terminal attempt are never eligible for a retry through this workbench.
Use a new status file to inspect subsequent slots. Do not select only
successful outputs for review or remove failed attempts.

## Review and evaluate

Use the existing external blinded or dual-review and adjudication tools
with the workspace plan, profile, materials and `runs/` directory.
Review files, private coordinator keys, completed cost specification,
and final reports belong outside the workspace. Keep them private and
independently retain the exact pins. See
[MCP_TASK_CONTEXT_EXTERNAL_BLINDED.md](MCP_TASK_CONTEXT_EXTERNAL_BLINDED.md),
[MCP_TASK_CONTEXT_EXTERNAL_ADJUDICATION.md](MCP_TASK_CONTEXT_EXTERNAL_ADJUDICATION.md)
and [MCP_TASK_CONTEXT_PILOT_STRATA.md](MCP_TASK_CONTEXT_PILOT_STRATA.md).

This preparation workbench does not determine business meaning, verify
permissions or source state, attest provider identity, grade outcomes,
verify representative sampling, estimate causal ROI or authorize real
deployment. A completed attempt is not evidence of task success. Use
independent reviewers and source-system outcome verification on actual
authorized pilots to establish value.

## Focused regression

```sh
python -m pytest -q tests/test_task_context_pilot_workspace.py \
  tests/test_task_context_external_capture.py \
  tests/test_task_context_external_blinded.py \
  tests/test_task_context_external_adjudication.py \
  tests/test_task_context_pilot_strata.py
```
