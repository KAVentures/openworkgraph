# Development-only evidence remediation and candidate comparison

This local review workflow helps improve context selection after inspecting
the original development cases. It uses exact retained evidence and explicit
human passage labels, rather than automatically proposing a new workflow,
changing permissions or tuning an existing holdout.

The tool complements the [evidence context assembly](MCP_TASK_CONTEXT_PILOT_CONTEXT_EVIDENCE.md)
and [relevance review](MCP_TASK_CONTEXT_PILOT_RELEVANCE.md). It does not replace
the original pilot evaluation or deployment review.

## Retain the original preparation

Use the original enrollment and evidence specifications, retained artifact
directory, frozen context plan and its independent digest, and the original
exported contexts. The original population is checked against the exact
retained bytes and plan every time.

```sh
COMMON=(
  --enrollment-spec private/enrollment-spec.json
  --evidence-spec private/evidence-spec.json
  --artifacts private-artifacts
  --context-plan private/context-plan.json
  --context-plan-sha256 "$ORIGINAL_CONTEXT_PIN"
  --contexts private-contexts
  --confirm-local
)
python -m evals.task_context_pilot_development_remediation template \
  "${COMMON[@]}" --output private/development-label-template.json
```

The generated template contains only the original development cases. It does
not include holdout relevance labels or holdout case metrics. For each
development case, complete the original retained-passage label format:
reviewer ID, exact artifact content fingerprints, and an exhaustive UTF-8
byte partition labeled relevant, irrelevant or unknown. A required flag
is permitted only on a relevant segment.

The development declaration uses the format
`openworkgraph.task-context-development-relevance-spec.v1`, rather than the
full evaluation relevance specification. Keep the original context plan
digest and exact development case population unchanged. Retain the completed
declaration and its canonical digest independently.

Use a development reviewer distinct from the original declared ground-truth
reviewer. Declared identity and independence are not authenticated.

## Inspect the development-only worklist

```sh
python -m evals.task_context_pilot_development_remediation worklist \
  "${COMMON[@]}" --labels private/development-labels.json \
  --labels-sha256 "$DEVELOPMENT_LABELS_PIN" \
  --output private/development-worklist.json
```

The worklist identifies exact affected byte ranges, including their retained
fingerprints and original declared evidence role:

| Action | Meaning |
| --- | --- |
| review_missing_required_passage | Eligible required passage not fully selected |
| review_missing_relevant_passage | Eligible relevant passage not fully selected |
| review_ineligible_required_passage | Required passage unavailable to the arm under existing eligibility rules |
| record_ineligible_relevant_passage | Relevant passage not eligible for that arm |
| review_selected_irrelevant_passage | Selected bytes labeled irrelevant |
| review_selected_unknown_passage | Selected bytes with unknown relevance |
| review_unselected_unknown_passage | Unselected bytes with unknown relevance |
| investigate_unavailable_artifact | Declared artifact has no retained bytes |

The worklist contains private artifact IDs and ranges, but not raw retained
passage text, private omission reasons, or reviewer IDs. Inspect the retained
artifact at its exact byte offset under the existing permissions and review
process. Do not copy the worklist to an external AI service without approval.

An ineligible passage is **not** a recommendation to transfer it to another
arm, change source access, or weaken the native control. Common baseline
selection must remain consistent across all arms. Unavailable evidence is
recorded without inventing a missing byte denominator. Unknown labels remain
unknown.

Counts describe inspection actions, not independent task cases. One artifact
may generate multiple actions, including different arms. No proposed
selection is automatically written.

## Prepare a development-only candidate

Copy the original evidence specification into a separate private candidate
file. Explicitly edit only the development cases' arm decisions, using the
original evidence context assembly rules. Do not edit the original artifact
inventory, content fingerprints, role declarations or arm eligibility.

Every original holdout case's entire evidence declaration must remain
unchanged, including omission reasons and selection ordering. The candidate
must refer to the same original enrollment specification and exact retained
artifact files.

```sh
python -m evals.task_context_pilot_development_remediation candidate-preflight \
  "${COMMON[@]}" --candidate-spec private/candidate-evidence-spec.json \
  --output private/candidate-context-plan.json
```

This independently preflights the proposed original-format context plan,
including the existing restrictions on common baseline consistency and
control-arm evidence. It does not export a context, modify the original plan,
or approve the candidate. Keep the candidate plan and printed digest.

Use the original context exporter to produce candidate contexts in a fresh
private directory:

```sh
python -m evals.task_context_pilot_context_evidence export \
  --enrollment-spec private/enrollment-spec.json \
  --evidence-spec private/candidate-evidence-spec.json \
  --artifacts private-artifacts \
  --context-plan private/candidate-context-plan.json \
  --context-plan-sha256 "$CANDIDATE_CONTEXT_PIN" \
  --contexts private-candidate-contexts --confirm-local \
  --receipt private/candidate-context-receipt.json
```

The original context export remains unchanged.

## Compare exact candidate selections

```sh
python -m evals.task_context_pilot_development_remediation compare \
  "${COMMON[@]}" --labels private/development-labels.json \
  --labels-sha256 "$DEVELOPMENT_LABELS_PIN" \
  --candidate-spec private/candidate-evidence-spec.json \
  --candidate-plan private/candidate-context-plan.json \
  --candidate-plan-sha256 "$CANDIDATE_CONTEXT_PIN" \
  --candidate-contexts private-candidate-contexts \
  --output private/development-comparison.json
```

The comparison re-verifies both complete retained context exports. All
original holdout plan rows, including rendered context digests, must
remain identical. Development artifact roles, eligibility and fingerprints
must also remain identical. Only development selections may change.

The report shows original and candidate development-only relevance metrics,
including exact gained and lost selected byte counts by declared label,
required-passage coverage, and candidate byte totals. A changed order,
range geometry, or private reason is recorded even if the selected byte
union is unchanged. The private reasons themselves are not copied.

These are descriptive retained-pool metrics over the same development
labels. They are not estimates of retrieval precision over unseen company
records, provider token use, quality-qualified business success, cost
savings, or deployment readiness. A favorable development comparison is
not an acceptance decision. The tool does not infer a better selection or
recommend overriding the original gates.

To reproduce any of the four reports, rerun the corresponding command
with `--verify-report` in place of `--output` and the exact original
inputs. The local verification is read-only and not an atomic snapshot.

## Fresh evaluation is still necessary

Keep development feedback and independent holdout review separate. This
tool checks a structural development/holdout boundary, but does not
authenticate reviewer access or guarantee that someone has not already
seen a holdout result. Do not treat an exposed or iteratively tuned holdout
as fresh validation.

A new workflow/context version should undergo a new prospectively designed
evaluation with a genuinely fresh holdout where necessary. Preserve original
negative results and all previously retained evaluation artifacts. Never
overwrite the original review or use this comparison as permission to
invoke an external model or deploy a skill.

## Regression tests

```sh
python -m pytest -q tests/test_task_context_pilot_development_remediation.py \
  tests/test_task_context_pilot_context_evidence.py \
  tests/test_task_context_pilot_relevance.py
```

Tests include exhaustive small interval-set comparisons, exact retained
range fingerprints, development-only labels, withheld case preservation,
changed selection geometry and ordering, private report reproduction,
and rejection of changed independent pins or evidence eligibility.
