# Matched multi-provider pilot batch exchange (#1663)

This coordinator workflow extends the
[private workspace batch exchange](MCP_TASK_CONTEXT_PILOT_BATCH.md)
to the existing [matched provider suite](MCP_TASK_CONTEXT_PILOT_PROVIDER_SUITE.md).
It does not invoke providers, send requests over a network, authorize
business actions, or retry failed or interrupted attempts.

A matched suite evaluates each provider independently on the same
frozen case population. Each member retains its own original request
bytes, settings, slot identifiers, responses, receipts and independent
review. Matching case, arm and replicate does not establish semantic
equivalence, actual execution order, independent runs or outcome truth.

## Inspect the exact matched attempt inventory

Prepare and freeze the original provider suite, with every member
workspace and, for joint-required suites, the original source plans
and joint criteria. Use the existing private member directory layout.
This command operates before assembly of member review inputs.

```sh
COMMON=(
  --members private-members
  --suite private/suite.json
  --suite-sha256 "$SUITE_PIN"
  --confirm-local
)
python -m evals.task_context_pilot_suite_batch status \
  "${COMMON[@]}" --output private/suite-status.json
```

The status report contains every original matched case/arm/replicate
tuple, its provider-specific slot IDs and current dispositions. It
distinguishes all-members-missing, all-members-terminal and mixed
dispositions. A terminal receipt is not a successful business task.
An interrupted slot remains interrupted and is never made eligible
for an automatic retry. No raw request, output or source content is
included in this status report.

## Select and freeze a matched batch

Select tuples for which all members are missing. Every tuple requires
one case ID, arm and replicate index from the frozen suite. The tool
maps these to the exact original per-member slot IDs.

Example specification (use actual case IDs and exact suite digest):

```json
{
  "format": "openworkgraph.task-context-suite-batch-spec.v1",
  "suite_sha256": "ACTUAL_SUITE_DIGEST",
  "selection": [
    {"case_id": "invoice1", "arm": "control", "replicate": 1},
    {"case_id": "invoice1", "arm": "observed", "replicate": 1},
    {"case_id": "invoice1", "arm": "augmented", "replicate": 1}
  ]
}
```

The selection may include up to 128 tuples and no more than 512
provider slots in total. The aggregate request budget is 128 MiB.
Selection does not alter the original planned order, case population
or acceptance criteria. Do not select only favorable cases to hide
missing or failed attempts. The original suite still evaluates all
planned slots. Where members have mixed dispositions, use the
original per-workspace batch exchange to inspect and complete
genuinely missing slots; never retry an already occupied slot.

```sh
python -m evals.task_context_pilot_suite_batch freeze \
  "${COMMON[@]}" --specification private/selection.json \
  --output private/suite-batch.json
```

Retain the printed digest independently. The batch binds every
original member plan and baseline attempt inventory. Joint-required
scope is revalidated against the original source plan and criteria;
no source operations are invoked.

## Export provider-specific requests

```sh
COMMON+=(
  --suite-batch private/suite-batch.json
  --suite-batch-sha256 "$BATCH_PIN"
)
python -m evals.task_context_pilot_suite_batch export \
  "${COMMON[@]}" --output private/requests \
  --receipt private/export-receipt.json
```

A new private request directory contains one subdirectory per
provider member. Each contains the original exact slot request
files. The private export receipt records each member's exact
request inventory. It is not proof of actual transmission.

Keep the directories separate from the workspace and returned
responses. Inspect and approve each original request for the
organization's existing AI client. Only transfer authorized
material; the program cannot authenticate consent or permission.

## Prepare and retain returned attempts

```sh
python -m evals.task_context_pilot_suite_batch template \
  "${COMMON[@]}" --output private/returns-template.json
```

The template is a JSON object keyed by exact provider member IDs.
Each member value is the original workspace batch return declaration.
Complete a copy of the template and retain each member declaration
digest independently. The separate digest file is a JSON object
mapping exact member IDs to canonical declaration SHA-256 values.

Create a new private response directory with one subdirectory per
member, even when a member has no responses yet. Retain the exact
response bytes under the corresponding original slot ID followed
by .response. Use the original per-workspace return conventions:
pending, completed, failed or timeout; null timing if unavailable;
no invented response or timing values. Every selected member slot
must be explicitly declared, including pending slots.

Example layout:

```text
private/requests/
  provider_a/
    <slot-id>.request
  provider_b/
    <slot-id>.request
private/returned-responses/
  provider_a/
    <slot-id>.response
  provider_b/
```

Only exact referenced files are allowed. The aggregate response
budget is 128 MiB, in addition to original per-member and per-file
limits. Do not mix provider response files or change source conditions.
The original returned bytes and independent pins must remain available.

## Preflight all members before import

```sh
COMMON+=(
  --requests private/requests
  --returns private/returned-responses
  --declarations private/completed-returns.json
  --declaration-pins private/return-pins.json
)
python -m evals.task_context_pilot_suite_batch preflight \
  "${COMMON[@]}" --output private/suite-preflight.json
```

The coordinator recomputes every original per-member preflight
before writing any attempt. It refuses missing or extra members,
invalid return files, changed baseline receipts, unexpected
attempts or interrupted imports. All member preflights and the
total provider-slot counts are reported. Do not treat provider
slots as independent cases or infer a quality result.

Retain and inspect the printed suite preflight digest, then
explicitly approve the local import:

```sh
python -m evals.task_context_pilot_suite_batch import \
  "${COMMON[@]}" --suite-preflight-sha256 "$PREFLIGHT_PIN" \
  --output private/import-receipt.json
```

The import recomputes the entire suite preflight and requires the
exact independent digest, then invokes each original per-member
batch import. It preserves member-specific receipts and pending
slots. No model execution occurs.

Do not modify the workspace concurrently. There is no cross-member
atomic transaction. If an I/O failure occurs after an earlier member
has been imported, inspect the retained state and recompute a new
suite preflight. Existing identical receipts are not rewritten.
An interrupted slot must be investigated independently and is not
automatically retried. Never delete or conceal a retained failure
to obtain a favorable suite result. New declarations for previously
pending returns require independently retained updated pins and a
fresh preflight.

## Continue the original evaluation

Once attempts have been retained, use the original workspace review
sessions, independent reviewer packages, cost and effort declarations,
optional source evidence, and matched provider suite review. The
original quality, safety, strata, effort and economics gates remain
mandatory. Successful batch import does not imply actual provider
identity, execution order, business outcome verification, causal
improvement or deployment permission.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_suite_batch.py \
  tests/test_task_context_pilot_batch.py \
  tests/test_task_context_pilot_provider_suite.py
```

The synthetic tests cover matched selection, independent member
requests, original full-suite review, missing and mixed states, invalid
later-member returns, interrupted coordinator recovery, exact pin
checks, joint-required scope and the complete local CLI.
