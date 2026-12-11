# Enterprise pilot implementation handoff (#1663)

This local coordinator workflow connects the existing matched provider suite
to explicit operational review obligations. It is not a deployment controller.
It does not verify permissions, authenticate reviewers, validate the semantic
content of evidence, invoke models or authorize business actions.

The original matched provider suite, including its quality, safety, cost,
strata, effort and optional retained source-evidence decisions, is recomputed
from the original private artifacts. An independently retained suite-review
digest must match. A known failure cannot become a passing handoff merely
because the operational declarations are favorable.

## 1. Freeze the operational review plan

After preparing the [matched suite](MCP_TASK_CONTEXT_PILOT_PROVIDER_SUITE.md)
and before reviewing its outcomes, declare an operational owner and independent
reviewer ID for each of the following obligations for every provider member:

| Obligation | Evidence to be independently reviewed |
| --- | --- |
| permission_and_security_review | Explicit least-privilege scope, approved identities, source and destination boundaries, data-handling and incident policies |
| source_state_isolation | Isolation of test and production state, separation of matched attempt targets, reproducible input and environment boundaries |
| independent_business_outcome_review | Independently inspected actual business outputs and source state, acceptance criteria, known attribution limits |
| rollback_and_human_override | Documented human override, stop mechanisms, tested rollback/recovery and bounded consequences |
| drift_monitoring_and_stop_conditions | Explicit review cadence, monitored metrics, change triggers and stop thresholds |
| operational_ownership_and_support | Accountable operator, escalation and support plan, maintenance and ownership arrangements |

These examples describe what humans should review; the program does not
inspect or authenticate those claims. The six required obligations cannot be
omitted, including for an output-only pilot. An output-only suite's underlying
scope remains unchanged.

Use one opaque operational owner ID per member and a declared reviewer ID for
each obligation. The reviewer ID must differ from the member owner ID, ignoring
case. This is a declared separation, not identity or independence attestation.
Specify a maximum review age of 1–366 calendar days separately for every
obligation. The freeze date is explicitly declared, not a trusted timestamp.

Example specification excerpt (include every member and all six obligations):

```json
{
  "format": "openworkgraph.task-context-handoff-spec.v1",
  "suite_sha256": "ACTUAL_SUITE_DIGEST",
  "declared_freeze_date": "2026-10-01",
  "members": [
    {
      "member_id": "provider_a",
      "operational_owner_id": "owner_a",
      "obligations": [
        {
          "obligation": "permission_and_security_review",
          "reviewer_id": "security_reviewer",
          "maximum_age_days": 30
        }
      ]
    }
  ]
}
```

The example is intentionally incomplete and will be refused until every
member and obligation is included. Freeze the plan using the original
provider member directories, before review inputs are added:

```sh
python -m evals.task_context_pilot_handoff freeze \
  --members private-provider-members \
  --suite suite.json --suite-sha256 "$SUITE_PIN" \
  --specification handoff-spec.json --output handoff.json --confirm-local
```

Independently retain the printed handoff digest. For joint-required suites,
the original source plans and criteria must still be retained and valid.

## 2. Retain the exact original suite review

Use the original suite coordinator workflow to complete the member review
inputs, retain the original independent grading, adjudication and cost/effort
declarations, and recompute the full suite. Retain the suite result digest
independently. Any change to the original suite review requires investigation
and a separately reviewed handoff declaration; a new digest is not a substitute
for the original decision.

Generate the declaration template:

```sh
python -m evals.task_context_pilot_handoff template \
  --members private-provider-members \
  --suite suite.json --suite-sha256 "$SUITE_PIN" \
  --handoff handoff.json --handoff-sha256 "$HANDOFF_PIN" \
  --suite-review-sha256 "$SUITE_REVIEW_PIN" \
  --output handoff-declarations-template.json --confirm-local
```

The template contains a pending row for every operational obligation.
For a pending obligation, reviewer ID, review date and evidence digest must
remain null. For a reviewed obligation declare either `declared_satisfied`
or `declared_blocked`, using the frozen reviewer ID and the date of the
actual declared review. Each reviewed row requires a unique retained evidence
file. Do not copy one file across obligations or providers merely to complete
the inventory.

```json
{
  "member_id": "provider_a",
  "obligation": "permission_and_security_review",
  "disposition": "declared_satisfied",
  "reviewer_id": "security_reviewer",
  "review_date": "2026-10-10",
  "evidence_sha256": "ACTUAL_RETAINED_FILE_DIGEST"
}
```

Retain each original evidence file as its exact raw bytes in a separate
private evidence directory, named by its lowercase SHA-256 digest and
the extension .bin. This does not convert the file format; it only gives
the retained file a deterministic name. All files must be private regular
files without symbolic/hard links. The evidence folder must contain exactly
the referenced files, with no extras. Each file is bounded to 2 MiB and the
total inventory to 48 MiB. Keep sensitive original evidence under authorized
local custody. The report does not contain its raw content.

Retain the canonical digest of the complete declarations independently
using the existing ablation digest convention. The empty template digest
does not bind the completed declarations.

## 3. Recompute the review-only handoff

```sh
python -m evals.task_context_pilot_handoff review \
  --members private-provider-members \
  --suite suite.json --suite-sha256 "$SUITE_PIN" \
  --handoff handoff.json --handoff-sha256 "$HANDOFF_PIN" \
  --suite-review-sha256 "$SUITE_REVIEW_PIN" \
  --declarations completed-declarations.json \
  --declarations-sha256 "$DECLARATIONS_PIN" \
  --evidence private-handoff-evidence --as-of 2026-10-20 \
  --output handoff-review.json --confirm-local
```

The as-of date is explicit to make the review reproducible. It is not
authenticated current time. Use the actual appropriate review date.
Dates preceding the declared freeze or future relative to the as-of
date are refused. A satisfied declaration is expired when its age
exceeds its declared maximum; a blocked declaration remains blocked
even when old. Pending, expired and blocked states are never silently
converted to satisfied.

A failed underlying suite/member or a declared blocked obligation results
in a blocked handoff. Unresolved original criteria, pending evidence or
expired satisfied declarations require additional evidence. Only when
all declared original criteria and all current declarations are satisfied
does the report say independent_implementation_review_required. Even
that disposition is **not deployment readiness or permission**.

To reproduce the exact report without modifying it, replace --output
with --verify-report handoff-review.json and use the exact same as-of date,
original inputs and independently retained digests. A different date
can legitimately produce a different review report. The output must
remain outside both member and evidence custody, under a private parent
directory.

## Interpretation and limitations

The report binds the recomputed original suite result and exact evidence
bytes to the declared operational scope. It cannot establish that the
review was actually prospective, that the evidence is true, that a named
reviewer is independent or authenticated, that source records match the
real business outcome, or that safeguards were actually tested. The
declared owner is not authenticated. No execution authorization, business
outcome verification, rollback verification, or deployment readiness is
asserted. Keep the original suite and all original evidence for independent
human review. There is no cross-store atomic transaction.

Run the focused regression:
```sh
python -m pytest -q tests/test_task_context_pilot_handoff.py \
  tests/test_task_context_pilot_provider_suite.py \
  tests/test_task_context_pilot_joint_evidence.py
```
