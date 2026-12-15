# Successor pilot exact reuse screening (#1663)

This local workflow is intended for teams revising their AI implementation
after inspecting development examples. It complements the
[development remediation tool](MCP_TASK_CONTEXT_PILOT_DEVELOPMENT_REMEDIATION.md)
and [input lineage audit](MCP_TASK_CONTEXT_PILOT_INPUT_LINEAGE.md).
It does not certify fresh sampling, semantic independence, absence of
information leakage, business success or permission to deploy.

## Prepare two separately retained input chains

Keep the complete earlier pilot preparation and its independently retained
suite, context, request and enrollment digests. Do not remove unfavorable
reviews or revise earlier input files to make a new panel look independent.

Prepare a successor panel with genuinely new approved holdout examples.
Use the same provider roster, model/settings/profile, evaluation criteria,
currency, replicate count, review mode, evidence scope, effort threshold
and stratum policy. The case assignments can change. The new holdout must
contain at least as many cases as the previous holdout. This strict policy
is intended to keep a particular comparison protocol stable, not to
prevent separately designed experiments with different configurations.
For a materially different evaluation policy, design and document a
separate experiment.

Use distinct private directories for the two complete preparation chains.
The original retained-input lineage audit independently checks the exact
bytes and manifests of both panels. Joint-required source registration
must be retained for both, and joint thresholds must remain unchanged.
The source-target identifiers must not be reused across panels.

Create a separate private index JSON file for each chain. It contains
exactly the following keys, with local path values:

```json
{
  "members": "/private/pilot/members",
  "suite": "/private/pilot/suite.json",
  "enrollment_spec": "/private/pilot/enrollment-spec.json",
  "evidence_spec": "/private/pilot/evidence-spec.json",
  "context_plan": "/private/pilot/context-plan.json",
  "request_plan": "/private/pilot/request-plan.json",
  "enrollment_plan": "/private/pilot/enrollment-plan.json",
  "pins": "/private/pilot/input-lineage-pins.json",
  "paths": {
    "artifacts": "/private/pilot/artifacts",
    "contexts": "/private/pilot/contexts",
    "instruction": "/private/pilot/instruction.txt",
    "requests": "/private/pilot/requests",
    "sources": "/private/pilot/sources"
  }
}
```

These are illustrative paths. Use the actual original and successor
files. The earlier index can refer to a complete review-ready member
layout by adding --previous-review-ready. Earlier output reviews are
not scored by this workflow.

## Declare the exact shared baseline allowance

Create a private successor specification:

```json
{
  "format": "openworkgraph.task-context-successor-panel-spec.v1",
  "previous_suite_sha256": "ACTUAL_PREVIOUS_SUITE_DIGEST",
  "successor_suite_sha256": "ACTUAL_SUCCESSOR_SUITE_DIGEST",
  "allowed_shared_baseline_sha256": []
}
```

The digest values above are placeholders. If the same native baseline
document is deliberately used for multiple cases or across panels, list
its exact retained content SHA-256 in sorted order. The list is limited
to 2,000 distinct digests. Every allowance must be used by a successor
holdout collision. Unused allowances are refused rather than silently
becoming future permission.

An allowance applies only to artifacts consistently declared as
common_baseline on both sides of a collision. Reclassifying previously
observed work or reviewed knowledge as baseline does not exempt it.
The allowance never exempts a repeated exact source state, prepared
request or source target. A matching baseline may legitimately lead to
an identical request for a generic task; this conservative workflow
still flags the identical request for review rather than silently
asserting independence. Use a properly designed separate test protocol
when that exact reuse is intentional.

The allowance is a declaration for this exact digest screen, not proof
of document authenticity, authorization or appropriateness.

## Freeze before collecting successor attempts

```sh
COMMON=(
  --previous-index private/previous-index.json
  --successor-index private/successor-index.json
  --specification private/successor-specification.json
  --specification-sha256 "$SUCCESSOR_SPEC_PIN"
  --confirm-local
)
python -m evals.task_context_pilot_successor_panel freeze \
  "${COMMON[@]}" --output private/successor-plan.json
```

The successor must have no terminal or interrupted attempts. The original
panel need not be pristine. Keep the printed successor plan digest
independently. The local pre-attempt check is not a trusted timestamp.

The screen detects exact overlaps between the successor holdout and
all earlier cases, as well as other successor cases:

- case identifiers, compared case-insensitively against the earlier panel;
- exact source-state bytes, including source/artifact cross-role reuse;
- identical prepared request bytes across provider members and arms;
- exact retained artifact content, except explicitly allowed shared baseline;
- reuse of original joint source target references.

Every retained artifact is screened even when omitted from a particular
context. A case may generate multiple collision records. The collision
counts are not independent case counts. The same overlap between two
successor holdout cases may appear in both cases' records. Resource
references are represented by their canonical digest, not raw reference
text.

The plan reports a clear exact screen or detected exact reuse.
It does not automatically repair the panel, replace cases or remove
previous evidence. An exact reuse finding is a blocker for this specific
successor protocol. Inspect the original artifacts and make a separately
approved study-design decision; do not remove a collision by relabeling
an artifact or changing inconsequential bytes.

A clear screen cannot detect paraphrases, transformed source content,
related business records, shared employees, unretained data, prior
reviewer access, or semantic leakage. It is not proof of a statistically
independent or representative holdout. A human must review these issues.

## Recompute the original successor review

Complete the successor's original matched-suite evaluation and independently
retain its original suite review digest. Retain all original output review
inputs in the original review-ready layout. For joint-required pilots,
retain all source assignment declarations and original source documents.

```sh
python -m evals.task_context_pilot_successor_panel review \
  "${COMMON[@]}" --plan private/successor-plan.json \
  --plan-sha256 "$SUCCESSOR_PLAN_PIN" \
  --suite-review-sha256 "$SUCCESSOR_SUITE_REVIEW_PIN" \
  --output private/successor-review.json
```

The original full successor suite review is recomputed from its retained
inputs. Its original decision and per-member decisions remain visible.
An exact reuse finding or original suite failure produces criteria_not_met.
Unresolved original evidence remains additional_evidence_required when
there is no known failure. A favorable result still requires independent
review. No earlier outcome is compared, no claim of improved quality
between different panels is made, and no existing relevance or operational
handoff gate is replaced.

To reproduce the exact report, repeat the corresponding command with
--verify-report instead of --output. Verification requires all original
inputs and independent digests. A freeze report cannot be regenerated
after attempts have been collected; the later review instead recomputes
the immutable original screen through its verification path.

Keep these reports private. Case identifiers, retained content digests,
and exact overlap counts are potentially sensitive. The report does not
contain raw evidence or prepared prompt text.

## Tests

```sh
python -m pytest -q tests/test_task_context_pilot_successor_panel.py \
  tests/test_task_context_pilot_input_lineage.py \
  tests/test_task_context_pilot_development_remediation.py
```

The synthetic tests cover exact case, request, source and artifact reuse,
cross-role reuse, explicitly allowed shared baseline, unchanged criteria,
original outcome failures, independent digests, pre-attempt freeze and
exact CLI reproduction. Real prospective customer validation remains
necessary.
