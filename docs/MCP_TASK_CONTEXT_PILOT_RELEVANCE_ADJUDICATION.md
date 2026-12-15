# Two-reviewer passage relevance and adjudication (#1663)

This optional local workflow extends the
[retained-passage relevance review](MCP_TASK_CONTEXT_PILOT_RELEVANCE.md).
It fixes a common exact UTF-8 passage partition before the two
declared reviewers submit relevance and required-passage judgments.
The original agreeing labels remain unchanged. Every disagreement
requires a third declared person's explicit bounded judgment and
reason. No automated consensus, external model invocation, authenticated
identity, blinding or semantic correctness is established.

## Freeze the common partition and roster

Generate the original relevance template against the approved retained
evidence and exported contexts. Keep every original case and artifact
in the original order. Split each available artifact into appropriate
meaningful contiguous byte ranges. Retain the null reviewer IDs,
unknown labels and false required flags: the common partition must not
contain either reviewer's judgments. Do not select boundaries after
examining the review outcomes to improve acceptance.

Create the adjudication specification with these exact fields:

```json
{
  "format": "openworkgraph.task-context-relevance-adjudication-spec.v1",
  "partition": {
    "format": "openworkgraph.task-context-relevance-spec.v1",
    "context_plan_sha256": "ACTUAL_CONTEXT_PLAN_DIGEST",
    "cases": []
  },
  "reviewers": {
    "first": "reviewer_one",
    "second": "reviewer_two",
    "adjudicator": "reviewer_three"
  }
}
```

The empty cases array is illustrative only; replace the whole partition
object with the exact complete unlabeled original relevance template
and reviewed passage boundaries. All three opaque reviewer IDs must
be case-insensitively distinct and must not match any declared
ground-truth reviewer ID in the enrolled case population.

Use the original retained evidence, context plan, independent plan digest
and exported contexts:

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
python -m evals.task_context_pilot_relevance_adjudication freeze \
  "${COMMON[@]}" --specification private/adjudication-spec.json \
  --output private/adjudication-plan.json
```

Retain the printed plan digest independently. The plan pins the exact
original context inventory, common passage boundaries, original retained
artifact digests, and declared roster. It is not authenticated prospective
registration.

## Collect both complete submissions

```sh
COMMON+=(
  --adjudication-plan private/adjudication-plan.json
  --adjudication-plan-sha256 "$ADJUDICATION_PIN"
)
python -m evals.task_context_pilot_relevance_adjudication reviewer-template \
  "${COMMON[@]}" --role first --output private/first-template.json
python -m evals.task_context_pilot_relevance_adjudication reviewer-template \
  "${COMMON[@]}" --role second --output private/second-template.json
```

Each reviewer receives the exact approved task and retained artifact
population through an authorized local review process. This tool does
not distribute artifacts, enforce isolation of reviewers, or establish
blinding. Keep the two completed submissions separately. Reviewers
must change only each segment's label and required flag; the exact
partition, ordering, case and artifact identifiers, digests and
declared reviewer ID remain unchanged.

Unknown relevance is explicit and required flags are allowed only on
relevant passages. Keep the original retained labels even if the
adjudicator later disagrees. Retain each completed submission's
canonical digest independently. The empty template digest does not
bind the later completed submission.

## Prepare exact disputes

```sh
COMMON+=(
  --first private/first-complete.json --first-sha256 "$FIRST_PIN"
  --second private/second-complete.json --second-sha256 "$SECOND_PIN"
)
python -m evals.task_context_pilot_relevance_adjudication prepare-disputes \
  "${COMMON[@]}" --output private/dispute-packet.json \
  --decision-template private/decision-template.json
```

The packet contains every exact disagreement in the original order.
Each dispute includes its stable opaque digest, original case and
artifact IDs, exact byte range and both original judgments. Agreed
segments do not appear in the dispute packet. No raw excerpt is copied
into it. It is a private coordinator artifact, not an anonymous
reviewer-only package. The adjudicator needs authorized access to
the original exact retained passage and task.

The packet reports counts of agreement, disagreements, label
disagreements, required-flag disagreements and disputed required
allegations. These are counts of frozen partition segments, not
chance-adjusted inter-rater reliability or independent case counts.

Retain the printed packet digest independently. The decision template
lists every disputed segment with null label, required and reason.
Complete all fields, preserving order and exact dispute IDs. Every
decision requires a nonempty bounded reason (up to 2,048 UTF-8 bytes).
No automatic majority rule, missing decision or unrecorded default is
allowed. A no-disagreement packet has an explicit empty decision list,
which is still independently pinned.

## Recompute adjudicated review

Use the original independently approved relevance criteria, unchanged
from the declared study. Retain the completed adjudicator decision
digest independently.

```sh
python -m evals.task_context_pilot_relevance_adjudication review \
  "${COMMON[@]}" --packet private/dispute-packet.json \
  --packet-sha256 "$PACKET_PIN" \
  --decisions private/completed-decisions.json \
  --decisions-sha256 "$DECISIONS_PIN" \
  --criteria private/relevance-criteria.json \
  --criteria-sha256 "$CRITERIA_PIN" \
  --output private/adjudicated-review.json \
  --final-labels private/final-labels.json
```

The original full submissions and exact dispute packet are recomputed
from the retained context before merging. Agreed labels are preserved,
disputes resolved exactly once, and the original passage geometry
remains unchanged. The final label object uses the declared adjudicator
ID for compatibility with the original relevance validator; it is not
a claim that the adjudicator personally labeled every agreed segment.

The original relevance review is rerun against the complete merged
label population and original thresholds. The report retains the
original decision, the independently pinned original submissions,
packet, adjudicator decisions and final label digest.

If either original reviewer alleged that a passage was required and
the adjudicator removes that required flag, the report records the
cleared allegation. An otherwise favorable original relevance
decision becomes additional_evidence_required. A known original
failure remains a failure. Review the retained allegation separately;
never treat its removal as automatic permission to proceed.

Use separate exclusive local output files. A multi-file write is not
an atomic transaction; inspect partial outputs if interrupted and
use fresh destinations for a deliberate rerun. Keep the original
partitions, labels, reasons, independent pins and final report in
authorized private custody.

This optional review is not the original suite decision. It does
not establish semantic retrieval correctness, provider execution,
business outcomes, reviewer identity, consent or deployment approval.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_relevance_adjudication.py \
  tests/test_task_context_pilot_relevance.py \
  tests/test_task_context_pilot_context_evidence.py
```

Tests cover complete agreement, explicit disputes, cleared required
allegations, preserved known failures, distinct declared roster,
exact common partition, complete independent submissions and the
private CLI workflow.
