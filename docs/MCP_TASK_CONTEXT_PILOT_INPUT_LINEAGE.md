# Exact retained pilot input lineage audit (#1663)

This read-only coordinator audit connects the optional
[retained evidence excerpt assembly](MCP_TASK_CONTEXT_PILOT_CONTEXT_EVIDENCE.md),
[request preparation](MCP_TASK_CONTEXT_PILOT_REQUESTS.md),
[matched enrollment](MCP_TASK_CONTEXT_PILOT_ENROLLMENT.md), and original
frozen provider suite. It independently recomputes every original stage
from retained artifacts, rather than trusting saved receipts or summary
counts.

This is an audit of prepared local input bytes. It does not retrieve
live sources, inspect attempt receipts, validate human review, measure
actual model token use, verify external transmission or authorize
deployment. The original source and outcome review gates remain
mandatory.

## Retain the original chain

Keep the independently approved enrollment and evidence specifications,
the exact original retained text artifacts, exact context exports,
approved common instruction, exact rendered requests, common source
corpus, original enrolled provider workspaces and original suite.

Retain the four original plan digests independently of the files.
Provide them in a private JSON object with exactly these keys:

```json
{
  "context_sha256": "ACTUAL_CONTEXT_PLAN_DIGEST",
  "request_sha256": "ACTUAL_REQUEST_PLAN_DIGEST",
  "enrollment_sha256": "ACTUAL_ENROLLMENT_PLAN_DIGEST",
  "suite_sha256": "ACTUAL_FROZEN_SUITE_DIGEST"
}
```

All fingerprints shown above are placeholders. Do not recalculate
replacement expected digests to conceal unexpected changes. The
original plan files and separate independent digests must match.
This is not authenticated prospective registration.

The source corpus and retained excerpt artifacts are deliberately
separate. The audit checks each against its original contract,
not that the declared excerpt provenance is truthful or that the
raw source-state artifact should have been sent to an AI client.

Use private local directories and files. The five input locations
and provider workspaces must be disjoint, and the original source
registration files remain beside the workspace for joint-required
suites. Source registration is revalidated with the existing local
checker and cannot be replaced by output-only scope.

## Run the audit

```sh
COMMON=(
  --members private-members
  --suite private/suite.json
  --enrollment-spec private/enrollment-spec.json
  --evidence-spec private/evidence-spec.json
  --context-plan private/context-plan.json
  --request-plan private/request-plan.json
  --enrollment-plan private/enrollment.json
  --pins private/input-lineage-pins.json
  --artifacts private-artifacts
  --contexts private-contexts
  --instruction private/approved-instruction.txt
  --requests private-requests
  --sources private-sources
  --confirm-local
)
python -m evals.task_context_pilot_input_lineage \
  "${COMMON[@]}" --output private/input-lineage.json
```

Use the original member layout. If it already contains the original
complete review-ready member input bundles, explicitly add
--review-ready; these are not scored or used as evidence of outcomes.

The audit checks:

1. All exact available retained artifacts, original declared role
   and arm decisions, excerpt range fingerprints and the exact
   exported context files against the independently pinned context plan.
2. The approved instruction, original enrollment specification,
   exact context digests, provider settings and rendered requests
   against the independently pinned request plan.
3. The original matched enrollment plan, including the shared
   source corpus and per-provider exact request bytes.
4. The original frozen suite, every member workspace digest,
   criteria, optional strata, declared settings, common case basis,
   review mode, evidence scope and effort threshold.
5. The actual retained source and request bytes inside every member
   workspace against the corresponding original input files.

Each original stage is recomputed again before emitting the report.
The check is read-only and not an atomic filesystem snapshot.
Do not modify inputs concurrently. Any mismatch fails the audit
rather than inventing a missing artifact or silently approving a
different suite.

## Interpret the deterministic accounting

The report retains the original independent fingerprints and
aggregates artifact dispositions by unique case and original fold.
For development and holdout separately, it reports:

- Number of cases, retained artifacts, unavailable artifacts and
  total retained artifact bytes.
- Included, omitted and unavailable artifact counts per arm,
  also separated by declared evidence role.
- Exact selected excerpt bytes and rendered context bytes per arm.

Provider-specific request bytes and copied source-state bytes are
reported separately per member. The unique-case evidence counts
are not multiplied by provider or replicate count. Counts of
artifacts shared across different cases are per-case occurrences,
not global unique document counts.

These values are byte accounting over the declared local population.
They are not retrieval precision/recall, semantic coverage, actual
AI token consumption, latency, cost, provider quality, outcome
truth, or proof of time savings. The audit does not infer a better
experimental arm from the amount of evidence.

The minimized report contains member IDs and fingerprints but no raw
excerpt, instruction, source or request text, or private omission
reasons. Identifiers and fingerprints remain potentially sensitive;
retain the report in authorized custody.

The report is independent of subsequent attempt collection. A
matching report after attempts were added verifies the same immutable
prepared inputs, not the execution or outcomes of those attempts.

## Reproduce the report

```sh
python -m evals.task_context_pilot_input_lineage \
  "${COMMON[@]}" --verify-report private/input-lineage.json
```

Verification independently recomputes the original chain and compares
the exact report bytes. If inputs or declared study scope have changed,
investigate the mismatch rather than editing the report. Continue with
the original independent pilot review, source verification and
operational acceptance.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_input_lineage.py \
  tests/test_task_context_pilot_context_evidence.py \
  tests/test_task_context_pilot_requests.py \
  tests/test_task_context_pilot_enrollment.py
```

Synthetic tests cover exact stage-chain reproduction, every changed
input stage, original suite scope preservation, joint-required source
registration, byte accounting over unique cases, stability after
attempt collection, and exact CLI report verification.
