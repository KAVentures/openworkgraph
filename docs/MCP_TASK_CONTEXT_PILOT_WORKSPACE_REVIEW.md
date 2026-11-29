# Workspace-bound external AI pilot review (#1663)

This coordinator workflow connects the private pilot workspace directly to
existing opaque output review, dual-review adjudication, economics and
subgroup acceptance. It avoids re-entering the frozen plan, materials,
profile, criteria and optional strata pins for every operation. It does
not change the scoring or permission model.

Start with an independently pinned workspace prepared and operated using
[MCP_TASK_CONTEXT_PILOT_WORKSPACE.md](MCP_TASK_CONTEXT_PILOT_WORKSPACE.md).
Use the workspace status report to inspect the exact attempt population.
Complete or explicitly record failed and timed-out attempts; do not retry
or discard recorded/interrupted attempts.

## Freeze review mode and custody

Choose either single review or dual review. In dual mode, supply the
following roster specification with distinct declared reviewer IDs that
do not overlap any declared ground-truth reviewer:

```json
{"first":"grader_a","second":"grader_b","adjudicator":"grader_c"}
```

```sh
python -m evals.task_context_pilot_workspace_review prepare \
  --workspace private-workspace --workspace-sha256 "$WORKSPACE_PIN" \
  --mode dual --roster-spec roster-spec.json \
  --review-dir reviewer-packet --private-dir coordinator \
  --confirm-local
```

For single review use `--mode single` and omit the roster specification.
By default the command refuses any missing or interrupted planned slot.
If the study must be reviewed while incomplete, add `--allow-incomplete`
explicitly. This does not fill or remove those slots and cannot make
missing outcomes successful. Failed and timed-out terminal receipts are
not incomplete simply because they did not produce output.

The private directory contains `key.json` and `session.json`. Retain
the printed independent session digest and the private-key digest
(`private_key_sha256` in the session) separately. Do not send either
private file to the reviewers. The reviewer directory contains only
the opaque packet and grading template; inspect exact output and rubric
contents before distributing them. Use separate, new directories
outside the workspace. Do not change the review mode or roster after
seeing grades. The software cannot attest the timing or identities.

## Single review

Provide all completed opaque output judgments and the independently
pinned completed cost specification (a separately saved copy of the
workspace cost template). Run:

```sh
python -m evals.task_context_pilot_workspace_review review-single \
  --workspace private-workspace --workspace-sha256 "$WORKSPACE_PIN" \
  --packet reviewer-packet/packet.json \
  --key coordinator/key.json --key-sha256 "$KEY_PIN" \
  --session coordinator/session.json --session-sha256 "$SESSION_PIN" \
  --reviews independent-review.json \
  --costs cost-spec.json --costs-sha256 "$COST_PIN" \
  --output private-workspace-review.json --confirm-local
```

The existing independent review and complete attempt denominator are
recomputed. When the original workspace froze strata, these gates are
mandatory; the review command cannot silently switch to pooled-only.

## Dual review and third-person adjudication

Provide the original opaque packet separately to each initial reviewer.
Once both complete their judgments, prepare the exact disputed subset:

```sh
python -m evals.task_context_pilot_workspace_review prepare-disputes \
  --workspace private-workspace --workspace-sha256 "$WORKSPACE_PIN" \
  --packet reviewer-packet/packet.json \
  --key coordinator/key.json --key-sha256 "$KEY_PIN" \
  --session coordinator/session.json --session-sha256 "$SESSION_PIN" \
  --first first-review.json --second second-review.json \
  --dispute-dir adjudicator-packet --private-dir adjudication-coordinator \
  --confirm-local
```

Retain the printed checkpoint digest independently. These two new
directories must also be disjoint from the initial review and private
coordinator directories. After sensitive-data inspection, provide only
the adjudicator packet and template. See
[MCP_TASK_CONTEXT_EXTERNAL_ADJUDICATION.md](MCP_TASK_CONTEXT_EXTERNAL_ADJUDICATION.md).
No disputes means an empty adjudication list. Every actual dispute
requires the declared third reviewer's complete judgment and reason.

```sh
python -m evals.task_context_pilot_workspace_review review-dual \
  --workspace private-workspace --workspace-sha256 "$WORKSPACE_PIN" \
  --packet reviewer-packet/packet.json \
  --key coordinator/key.json --key-sha256 "$KEY_PIN" \
  --session coordinator/session.json --session-sha256 "$SESSION_PIN" \
  --first first-review.json --second second-review.json \
  --dispute-packet adjudicator-packet/packet.json \
  --checkpoint adjudication-coordinator/checkpoint.json \
  --checkpoint-sha256 "$CHECKPOINT_PIN" --decisions third-review.json \
  --costs cost-spec.json --costs-sha256 "$COST_PIN" \
  --output private-workspace-review.json --confirm-local
```

The final result retains all original review and adjudication details.
Cleared consequential-safety allegations remain explicit and block
an otherwise passing decision pending additional evidence. The
single-review command cannot bypass the frozen dual-review mode.

## Reproduce the final report

With exactly the same private inputs and independent pins, rerun the
chosen review command replacing `--output` with
`--verify-report private-workspace-review.json`. It performs the
original recomputation and verifies exact canonical output bytes without
overwriting the saved file. A changed receipt, source, prepared input,
cost declaration, reviewer packet or independent pin requires explicit
investigation; do not silently create a replacement to improve results.

The tool neither proves an actual provider run nor verifies representative
sampling, human identity, business outcomes, deployment permissions or
causal savings. The reports remain private company data. Partial writes
are not atomic transactions; preserve them, inspect them and use a new
destination. Full repository acceptance and real authorized source-based
outcome verification are still necessary.

```sh
python -m pytest -q tests/test_task_context_pilot_workspace_review.py \
  tests/test_task_context_pilot_workspace.py \
  tests/test_task_context_external_blinded.py \
  tests/test_task_context_external_adjudication.py
```
