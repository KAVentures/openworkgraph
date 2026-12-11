# Matched pilot enrollment from a common approved corpus (#1663)

This local coordinator workflow prepares the original matched provider
workspaces from one common, human-approved case/source corpus and
provider-specific exact prepared requests. It replaces repetitive manual
workspace setup, without inventing task descriptions, rubrics, model
settings, or requests. It does not invoke models, verify live sources,
authorize source actions, or grant deployment permission.

## Prepare the common specification

Start with the exact common case and criteria fields described in
[MCP_TASK_CONTEXT_PILOT_WORKSPACE.md](MCP_TASK_CONTEXT_PILOT_WORKSPACE.md).
Use the original human-approved task, rubric, ground-truth reviewer ID,
fold, and approved flag for every case. The criteria, strata (or explicit
null), and replicate count are shared by all enrolled providers.

The enrollment specification uses the following keys:

| Field | Meaning |
| --- | --- |
| format | openworkgraph.task-context-enrollment-spec.v1 |
| cases | Original complete workspace case declarations |
| criteria | Original shared acceptance thresholds |
| strata | Original frozen strata specification, or null |
| replicates | Two to five planned replicates |
| review_mode | single or dual |
| evidence_scope | output_only or joint_required |
| minimum_effort_reduction_bps | Original declared threshold, or null |
| members | Two to eight provider-specific declarations |

Each member contains exactly member_id, model_id, settings,
request_encoding, and profile, using the original workspace rules.
Member IDs and declared provider labels must be distinct, including
case-insensitive aliases. Do not copy model settings between providers
unless those are the exact reviewed settings for that provider.

The scope is an explicit decision. For a joint-required enrollment,
preparing workspaces does not produce an output-only substitute suite.
The original retained source plans and joint criteria must be
registered before finalization.

## Retain exact inputs

Prepare separate private directories for the common source files and
provider-specific requests:

```text
private-sources/
  invoice1/
    source.bin
  claim2/
    source.bin
private-requests/
  provider_a/
    invoice1/
      control.request
      observed.request
      augmented.request
    claim2/
      control.request
      observed.request
      augmented.request
  provider_b/
    invoice1/
      control.request
      observed.request
      augmented.request
    claim2/
      control.request
      observed.request
      augmented.request
```

This is only an example of a two-case corpus. Every enrolled case and
member must be present, without additional files. Each source.bin is
the exact original retained source artifact approved for that case.
The three distinct request files for each provider are the exact
prepared inputs for its control, observed and augmented arms.

Use private directories and files. Symbolic links, hard links and
nonprivate files are refused for enrollment inputs. Plain UTF-8 and
the original strict no-tool JSON request format are supported. The
original request encoding and declared settings must match. Provider
requests need not be byte-identical across members; semantic arm
comparability remains a separate human review responsibility.

The aggregate replicated input budget is 128 MiB, in addition to
the original per-workspace and per-file budgets. Each original
workspace retains its own exact copy of the common source corpus.

## Preflight all original workspaces

```sh
COMMON=(
  --specification private/enrollment-spec.json
  --sources private-sources
  --requests private-requests
  --confirm-local
)
python -m evals.task_context_pilot_enrollment preflight \
  "${COMMON[@]}" --output private/enrollment.json
```

Preflight is read-only. It derives every original workspace plan,
profile, criteria, optional strata and input inventory before any
workspace is created. It checks the common matched case basis and
all individual provider input constraints, including the total
planned attempt budget. Retain the printed enrollment digest
independently. No raw request, source, task or rubric text is included
in the plan.

Inspect and approve the precise original inputs and frozen plan.
A valid digest is not evidence of source truth, informed consent,
representative sampling or actual provider execution.

## Prepare all workspaces

```sh
python -m evals.task_context_pilot_enrollment prepare \
  "${COMMON[@]}" --enrollment private/enrollment.json \
  --enrollment-sha256 "$ENROLLMENT_PIN" \
  --output private-members --receipt private/preparation-receipt.json
```

The program recomputes the exact preflight and refuses changed
inputs before creating the destination. It creates a new exclusive
private directory with one workspace per provider:

```text
private-members/
  provider_a/
    workspace/
  provider_b/
    workspace/
```

Each workspace uses the original private workspace implementation and
is reopened to verify its exact independently derived manifest. No
attempt is created. Keep the receipt and enrollment plan separately.

There is no atomic multi-workspace filesystem transaction. A failure
may leave a partially prepared directory. Do not overwrite that
directory or silently delete evidence; inspect the retained state and
use a new destination if appropriate.

## Finalize the original matched suite

For output-only enrollment:

```sh
python -m evals.task_context_pilot_enrollment finalize \
  --members private-members --enrollment private/enrollment.json \
  --enrollment-sha256 "$ENROLLMENT_PIN" --confirm-local \
  --output private/suite.json
```

For joint-required enrollment, first use the original source-cohort
and joint-criteria freeze tools with each workspace. Place the exact
source-plan.json and joint-criteria.json beside the corresponding
workspace, not inside it. Supply the independently retained
registration pins as a JSON object keyed by exact provider member IDs.
Each value contains source_plan_sha256 and joint_criteria_sha256.

Then add --registration-pins private/registration-pins.json to the
finalize command. The original source checker and suite freeze
revalidate the complete source scope, operation matching, and unique
resource targets. A missing registration or incorrect independent
pin cannot be replaced by output-only scope.

Finalization requires every planned attempt to still be missing.
This prevents late finalization through this workflow but is not
authenticated prospective registration. It checks the original
matched basis and exact workspace fingerprints. The resulting
suite.json is the original provider suite format and can be used
directly with all existing batch, reviewer, coordinator, decision
brief and handoff workflows.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_enrollment.py \
  tests/test_task_context_pilot_workspace.py \
  tests/test_task_context_pilot_provider_suite.py
```

Synthetic tests cover exact common source bytes, distinct provider
requests, original single/dual suite review, strict JSON settings,
all-member preflight, private-file custody, explicit joint scope,
independent pin changes, and complete local CLI preparation.
Real consenting enterprise enrollment and original deployment
acceptance remain necessary.
