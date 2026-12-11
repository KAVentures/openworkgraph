# External pilot dual-review and adjudication

This optional layer builds on the external capture and opaque reviewer
packet described in [MCP_TASK_CONTEXT_EXTERNAL_BLINDED.md](MCP_TASK_CONTEXT_EXTERNAL_BLINDED.md).
It does not invoke models, grade outputs itself, authenticate identities or
establish reviewer independence.

## Freeze the declared reviewer roster

Use distinct opaque IDs for the two initial reviewers and a third
adjudicator. None may match any declared ground-truth reviewer in the
study. Retain the roster digest separately before collecting grades.
The tool verifies the original packet, key, profile, approved task
materials and retained attempt inventory; it cannot verify who actually
performed a review or when the roster was registered.

Example roster specification:

```json
{"first":"grader_a","second":"grader_b","adjudicator":"grader_c"}
```

All commands take the same private original plan, profile, attempt
directory, approved materials, original opaque review packet and key:

```sh
python -m evals.task_context_external_adjudication freeze \
  --plan plan.json --plan-sha256 "$PLAN_PIN" \
  --profile profile.json --profile-sha256 "$PROFILE_PIN" \
  --directory private-external-runs --materials materials.json \
  --packet reviewer-packet/packet.json \
  --key coordinator-key/key.json --key-sha256 "$KEY_PIN" \
  --spec reviewer-roster-spec.json --output roster.json --confirm-local
```

Give each initial reviewer their own copy of the original packet and
review template. Do not send the private mapping, other reviewer's
judgments, provider labels or adjudication checkpoint. Both reviewers
must submit complete judgments for all completed outputs using their
respective declared IDs. Missing attempts are not replaced with invented
outputs. No completed outputs means two empty review lists.

## Prepare disagreements for the third reviewer

```sh
python -m evals.task_context_external_adjudication prepare-adjudication \
  --plan plan.json --plan-sha256 "$PLAN_PIN" \
  --profile profile.json --profile-sha256 "$PROFILE_PIN" \
  --directory private-external-runs --materials materials.json \
  --packet reviewer-packet/packet.json \
  --key coordinator-key/key.json --key-sha256 "$KEY_PIN" \
  --roster roster.json --roster-sha256 "$ROSTER_PIN" \
  --first first-review.json --second second-review.json \
  --adjudication-dir adjudicator-packet \
  --private-dir adjudication-coordinator --confirm-local
```

This creates a bounded packet containing only disputed opaque review
entries with their original task, rubric, exact output, both scores and
which fields disagree. The packet does not contain slot IDs or reviewer
IDs. The coordinator retains the private checkpoint and its independent
digest. The adjudicator receives the packet and template after sensitive
data inspection. No disagreement means an empty packet and an empty
adjudication list.

Adjudication requires complete grading of exactly the disputed entries,
including a concise reason for each. The third judgment may differ from
both original reviewers. Initial judgments are preserved unchanged;
agreement is not treated as proof of correctness. Output text remains
untrusted data and must never be executed.

## Recompute the final review

```sh
python -m evals.task_context_external_adjudication review \
  --plan plan.json --plan-sha256 "$PLAN_PIN" \
  --profile profile.json --profile-sha256 "$PROFILE_PIN" \
  --directory private-external-runs --materials materials.json \
  --packet reviewer-packet/packet.json \
  --key coordinator-key/key.json --key-sha256 "$KEY_PIN" \
  --roster roster.json --roster-sha256 "$ROSTER_PIN" \
  --first first-review.json --second second-review.json \
  --adjudication-packet adjudicator-packet/packet.json \
  --checkpoint adjudication-coordinator/checkpoint.json \
  --checkpoint-sha256 "$CHECKPOINT_PIN" \
  --adjudications third-review.json \
  --costs cost-spec.json --costs-sha256 "$COST_PIN" \
  --criteria criteria.json --criteria-sha256 "$CRITERIA_PIN" \
  --strata strata.json --strata-sha256 "$STRATA_PIN" \
  --output private-adjudicated-review.json --confirm-local
```

Omit both strata options for pooled-only review. The final review
reconstructs the exact original external evaluation and optional
preregistered subgroup decision. It records both initial grades, every
adjudication reason, final submitted grades and disagreement counts.
A consequential wrong-action flag cleared by adjudication remains an
explicit safety dispute. Even if the adjudicated numerical criteria
pass, the combined decision requires additional evidence in that case.

The report makes no interrater reliability, representative sampling,
billing, actual execution or business-outcome inference. It is not
authority to deploy an agent or approve a skill. Initial grades,
adjudication reasons, source artifacts, identifiers and private digests
must be handled as confidential company material.

Run the new tests alongside the original external capture, blinded
review, economics, pilot and strata suite:

```sh
python -m pytest -q tests/test_task_context_external_adjudication.py \
  tests/test_task_context_external_blinded.py \
  tests/test_task_context_external_capture.py \
  tests/test_task_context_blinded_review.py \
  tests/test_task_context_pilot_strata.py
```
