# Independent retained-passage relevance review (#1663)

This optional local review complements the existing
[exact context evidence assembly](MCP_TASK_CONTEXT_PILOT_CONTEXT_EVIDENCE.md)
and [input lineage audit](MCP_TASK_CONTEXT_PILOT_INPUT_LINEAGE.md).
It does not replace the live retrieval benchmark, independent output
review, joint source checks, or original matched suite acceptance.

The review asks whether the exact selected excerpts cover independently
declared relevant and required passages in a finite retained artifact
population. It measures **bytes**, not semantic units, search rankings,
actual provider tokens, or the universe of potentially relevant company
evidence. The coordinator retains all original evidence and labels in
private custody. No external model is invoked.

## Prepare a complete review template

Use the original exact enrollment specification, evidence specification,
artifact directory, context plan, independent plan digest, and exported
contexts. The template checks all original retained bytes before creating
an explicit unknown label partition.

```sh
COMMON=(
  --enrollment-spec private/enrollment-spec.json
  --evidence-spec private/evidence-spec.json
  --artifacts private-artifacts
  --context-plan private/context-plan.json
  --context-plan-sha256 "$CONTEXT_PLAN_PIN"
  --contexts private-contexts
  --confirm-local
)
python -m evals.task_context_pilot_relevance template \
  "${COMMON[@]}" --output private/relevance-template.json
```

Assign the declared reviewer ID for every original case. This ID must
differ case-insensitively from that case's declared ground-truth reviewer
ID. The comparison is not identity authentication or a guarantee of
independence. Use an appropriately authorized independent reviewer.
The template contains no automatically inferred labels.

The reviewer should judge passages against the original approved task
and evidence conditions rather than the eventual model answer.
Predeclare the acceptance thresholds and retain the labels and
independent digests before analyzing output outcomes wherever possible.
This local tool does not verify prospective timing, reviewer blinding,
or absence of selective reporting.

## Label the retained artifact population

Every original case and artifact must appear in original order.
The reviewer labels each available artifact with a complete partition
of its exact byte interval from zero to the byte length. Each segment
has start (inclusive), end (exclusive), label and required.

- relevant: declared relevant to the original task.
- irrelevant: declared not relevant.
- unknown: relevance not established. Do not silently classify this
  as irrelevant.
- required: a separately declared material relevant segment, such
  as an exception, policy constraint, or necessary fact.

Example illustrative partition for an artifact of 48 UTF-8 bytes:

```json
[
  {"start": 0, "end": 18, "label": "relevant", "required": true},
  {"start": 18, "end": 30, "label": "unknown", "required": false},
  {"start": 30, "end": 48, "label": "irrelevant", "required": false}
]
```

Use actual byte offsets, not character positions. Segments must be
nonempty, contiguous, nonoverlapping and lie on valid UTF-8 boundaries.
Whitespace bytes must also be labeled. Required segments must be
relevant and should be meaningful complete passages, not arbitrary
fragments chosen to improve scores. An unavailable artifact has no
label segments because its bytes were not retained.

The review supports at most 128 segments per artifact and 12,000 in
total, with the original context and workspace byte limits. Do not
substitute a different retained artifact to make a label partition fit.

Retain the canonical digest of the complete reviewed label object,
using the existing ablation digest convention. The empty template
digest does not bind the completed reviewer declaration.

## Declare review thresholds

Provide a separate criteria JSON object. The following threshold values
are illustrative and must be approved for the actual study:

```json
{
  "format": "openworkgraph.task-context-relevance-criteria.v1",
  "context_plan_sha256": "ACTUAL_CONTEXT_PLAN_DIGEST",
  "primary_arm": "augmented",
  "min_precision_bps": 8000,
  "min_recall_bps": 8000,
  "min_required_complete_bps": 10000,
  "max_unavailable_case_bps": 0
}
```

Thresholds are integer basis points from 0 to 10,000. The primary arm
must be observed or augmented. Retain the canonical criteria digest
independently. These are optional passage-review gates, not a way to
change the original matched-suite thresholds.

## Recompute the review

```sh
COMMON+=(
  --labels private/completed-relevance.json
  --labels-sha256 "$LABELS_PIN"
  --criteria private/relevance-criteria.json
  --criteria-sha256 "$CRITERIA_PIN"
)
python -m evals.task_context_pilot_relevance review \
  "${COMMON[@]}" --output private/relevance-review.json
```

The program verifies exact retained artifacts and exported contexts,
checks the independent label and criteria pins, and intersects the
original selected ranges with the reviewed segment partition. It does
not infer relevance from the amount of text or the output score.

For a given arm:

* Precision is relevant selected bytes divided by all selected excerpt
  bytes. Unknown selected bytes can contribute zero through all of
  their bytes to the relevant numerator.
* Retained-pool recall is relevant selected bytes divided by relevant
  bytes in the original retained artifact pool. With known relevant
  bytes R, unknown bytes U, selected known relevant bytes r, and
  selected unknown bytes u, the extremal bounds for R > 0 are
  r/(R+U-u) and (r+u)/(R+u). Unavailable artifacts do not have a known
  byte denominator.
* With no known relevant bytes but unknown bytes, recall is bounded
  conservatively by zero and one, since a true relevant denominator
  may not exist. With no potentially relevant bytes, recall is null.
  An empty selection gives null precision.
* Required segments are classified fully selected, partly selected,
  or not selected. A case without declared required segments has
  unknown all-required coverage, not an automatic success.

Report both pooled-byte and equally weighted case-macro bounds, by
original development and holdout fold. Undefined case ratios contribute
a conservative zero-to-one interval to macro bounds, rather than
dropping the case. Paired primary-minus-control contrasts are conservative
outer bounds over the same case population, not sharp shared-label
bounds or confidence intervals.

The original holdout cases are the acceptance population. A known
threshold failure dominates unresolved thresholds. Passing all declared
thresholds still means independent review required. Missing artifacts
are separately counted and gated; a high retained recall does not prove
that missing artifacts are harmless. Required-passage coverage only
concerns explicitly declared retained passages.

The report contains case IDs, aggregate counts and original independent
digests, not reviewer IDs, raw text or private omission reasons.
Those identifiers and counts may still be sensitive. Keep the report
in authorized custody.

## Reproduce the exact report

```sh
python -m evals.task_context_pilot_relevance review \
  "${COMMON[@]}" --verify-report private/relevance-review.json
```

This independently recomputes the original review and compares exact
canonical output bytes. A changed artifact, context, label, criteria
or original plan is a refusal, not an automatic revised score.
The workflow is not an atomic filesystem snapshot.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_relevance.py \
  tests/test_task_context_pilot_context_evidence.py \
  tests/test_task_context_pilot_input_lineage.py
```

Tests include exhaustive small-population validation of the recall-bound
formula, partial required passages, irrelevant selected bytes, known
omissions, unknown labels, unavailable artifacts, changed independent
pins and exact CLI report reproduction.
