# Exact evidence excerpt assembly for matched pilots (#1663)

This tool prepares the context files consumed by the existing
[request constructor](MCP_TASK_CONTEXT_PILOT_REQUESTS.md) and
[matched enrollment](MCP_TASK_CONTEXT_PILOT_ENROLLMENT.md).
It does not retrieve live evidence, identify relevant artifacts, choose
experimental conditions, or infer the truth of captured work.

Use the actual authorized retained text artifacts selected by a human
coordinator. Keep private provenance and omission decisions separate
from the model-facing excerpt text. This tool verifies exact local
bytes and the declared condition rules, not the authenticity of
artifact provenance, actual source state, semantic comparability,
consent or completeness of business evidence.

## Declare the exact local evidence population

Create a private artifact directory containing one case directory per
original enrolled case. Each available artifact is a UTF-8 text file
named by its declared opaque artifact ID followed by .txt. Unavailable
artifacts have no file. Use private regular files, with no symbolic or
hard links. Files are limited to 1 MiB, the total retained input to
128 MiB, and the complete case population to 2,000 artifacts (64 per
case).

Example layout:

```text
private-artifacts/
  invoice1/
    common-doc.txt
    observation.txt
    approved-knowledge.txt
  claim2/
    common-doc.txt
```

Include every enrolled case, including development cases. Do not copy
a raw source artifact or unapproved document merely to satisfy the
file layout. The selected artifacts should be the exact authorized
native documentation, retained OWG observations, or separately
reviewed knowledge relevant to the declared comparison. Retain the
source export's provenance separately. Text may contain confidential
or adversarial content; inspect and authorize every selected excerpt.

The evidence specification contains format
openworkgraph.task-context-evidence-context-spec.v1,
enrollment_specification_sha256 (the independently retained original
enrollment specification digest), and cases in the original order.

Each case declares case_id, artifacts and arms. Each artifact declares:

| Field | Meaning |
| --- | --- |
| artifact_id | Safe opaque local identifier, unique within the case |
| declared_role | common_baseline, observed_work, reviewed_knowledge, or other_approved |
| content_sha256 | Independent SHA-256 of exact retained file bytes; null if unavailable |
| allowed_arms | Explicit permitted arm list in control, observed, augmented order |

Role and eligibility are coordinator declarations, not authenticated
source provenance. The tool rejects duplicate exact available content
within a case to prevent simple relabeling or double counting. It
does not detect semantic duplication or intentionally false labels.

## Declare every disposition

The arms object contains control, observed and augmented. Each arm
contains exactly one decision per artifact, in the intended order.
The decisions contain artifact_id, state, ranges and reason.

- included: available and explicitly eligible; reason null; one to
  32 ordered nonoverlapping exact byte ranges.
- omitted: available but not selected; ranges empty; nonempty private
  omission reason.
- unavailable: no independently retained content; ranges empty;
  nonempty private reason for missing evidence.

An included range is half-open: start is inclusive and end is
exclusive. Offsets refer to exact UTF-8 file bytes, not character
indices. Both offsets must fall on a valid UTF-8 excerpt boundary,
and the excerpt cannot be empty or whitespace-only.

Example included decision:

```json
{
  "artifact_id": "common-doc",
  "state": "included",
  "ranges": [{"start": 0, "end": 48}],
  "reason": null
}
```

Example unavailable decision:

```json
{
  "artifact_id": "unretained-record",
  "state": "unavailable",
  "ranges": [],
  "reason": "Original approved export unavailable."
}
```

The example range is illustrative, not a prescribed slice. Inspect
each actual range. Every retained common-baseline artifact must use
the same exact ranges in all three arms, in consistent relative
order. Unavailable common-baseline artifacts remain unavailable in
every arm. Declared observed_work and reviewed_knowledge cannot be
eligible in control. Other approved material has explicitly declared
eligibility. These are structural checks on declarations, not proof
that native AI receives an equivalent baseline or that an excerpt
originated in OWG.

The three resulting contexts must be distinct for each case. If the
available evidence cannot support the intended distinct conditions,
stop and resolve the study design rather than inventing differences.

## Preflight, export, and verify

```sh
COMMON=(
  --enrollment-spec private/enrollment-spec.json
  --evidence-spec private/evidence-spec.json
  --artifacts private-artifacts
  --confirm-local
)
python -m evals.task_context_pilot_context_evidence preflight \
  "${COMMON[@]}" --output private/context-plan.json
```

Preflight reopens every exact retained file and independently derives
the entire context inventory without writing model-facing content.
The private plan records every declared artifact, retained byte count,
independent fingerprint, selected range and range fingerprint,
omission/unavailability reason, and rendered context digest. It does
not include raw selected or withheld text. Retain the printed plan
digest independently.

```sh
COMMON+=(
  --context-plan private/context-plan.json
  --context-plan-sha256 "$CONTEXT_PLAN_PIN"
  --contexts private-contexts
)
python -m evals.task_context_pilot_context_evidence export \
  "${COMMON[@]}" --receipt private/context-export.json
```

The tool writes a new exclusive private context directory, checks
every exported byte and rechecks the retained input inventory.
It refuses changes to the independent plan or retained artifact bytes.
A partial filesystem failure may leave a partially created directory;
inspect it and use a new destination rather than silently overwriting.

Each generated context is canonical UTF-8 JSON with a fixed notice
that selected excerpts may be incomplete, and only selected evidence
entries with ordinal identifiers and exact excerpt text. It does not
include artifact IDs, roles, private omission reasons, hashes,
offsets, withheld bytes, or model/arm metadata. Selected text itself
can disclose such information and remain adversarial. Inspect it
before approving external transmission. JSON encoding is not an
enforcement mechanism for an external model.

Each context must fit the original 512 KiB context limit and all
contexts the aggregate 128 MiB bound. Excerpts are never silently
truncated. A separate request-construction preflight checks the
rendered provider request limits.

```sh
python -m evals.task_context_pilot_context_evidence verify \
  "${COMMON[@]}" --output private/context-verification.json
```

The verification receipt is identical to the successful export
receipt for the same exact inventory. It attests local byte equality,
not source identity, consent, provider transmission or business truth.

## Continue the original evaluation

Use the verified context directory directly in the existing request
preflight. Keep the private evidence specification, plan, exact
artifact files and independent pins for review. Then use the original
enrollment, matched batch, independent reviewer and suite decision
workflows. The original source-evidence requirement remains unchanged.

```sh
python -m pytest -q tests/test_task_context_pilot_context_evidence.py \
  tests/test_task_context_pilot_requests.py \
  tests/test_task_context_pilot_enrollment.py
```

Synthetic tests cover exact UTF-8 byte-range provenance, declared
common-baseline consistency, control eligibility, missing and omitted
evidence, privacy boundaries, exact independent digests, original
request/enrollment/review integration and complete local CLI.
