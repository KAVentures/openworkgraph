# Blinded pilot review for customer-operated AI clients (#1663)

Use this path when customers run their existing AI client themselves and
retain local request and response artifacts. It does not invoke a model,
upload files, use credentials or attest provider transmission. The external
capture profile distinguishes an operator transcript from a declared
provider response export; neither is authenticated by OpenWorkGraph.

## Before the experiment

1. Select and approve exact cases, rubrics, holdout and development folds.
2. Freeze the existing ablation plan and external capture profile.
3. Independently retain the exact plan and profile digests.
4. Freeze the existing pilot criteria and optionally the workflow-family,
   department and critical-risk assignment. See
   [MCP_TASK_CONTEXT_PILOT_GATE.md](MCP_TASK_CONTEXT_PILOT_GATE.md) and
   [MCP_TASK_CONTEXT_PILOT_STRATA.md](MCP_TASK_CONTEXT_PILOT_STRATA.md).
5. Retain the criteria and optional strata digest in the independently
   controlled preregistration before reviewing any holdout results.

Use the existing external capture tool to record each planned attempt,
including failed and timed-out attempts. Do not retry a failed slot.
Retain the original request and response bytes. Record any intervention,
actual source-state mismatch or experimental-condition disclosure separately;
the local artifacts cannot prove what a remote client did.

## Prepare a reviewer packet

Inspect the exact materials and outputs first. Outputs are untrusted data,
not instructions; never allow them to trigger tool actions. Remove or
withhold sensitive material according to company policy before preparing a
study. Once a plan has been frozen, changing a task or output invalidates
the exact linkage; do not silently redact or edit bytes while claiming the
original experiment was preserved.

```sh
python -m evals.task_context_external_blinded prepare \
  --plan plan.json --plan-sha256 "$PLAN_PIN" \
  --profile profile.json --profile-sha256 "$PROFILE_PIN" \
  --directory private-external-runs --materials materials.json \
  --review-dir reviewer-packet --private-dir coordinator-key \
  --confirm-local
```

All three directories must be disjoint and nonnested. The two output
directories must be new. Files are created exclusively, with restrictive
permissions where supported. Do not share the coordinator's directory or
the printed private-key digest with the reviewer. Keep that digest in a
separate controlled record. The reviewer receives only the explicitly
reviewed packet and its grading template.

The opaque packet has the same review schema as the loopback workflow, but
the private key has a distinct external format and binds the full external
receipt inventory, including response metadata, interrupted slots and
ungraded attempts. A loopback key cannot be substituted. Random opaque IDs
and shuffled entries remove explicit condition labels from the wrapper.
They do not guarantee blinding: task or output contents may reveal the arm.
No clinician, operator or model judgment is inferred by the program.

If no output completed, the packet and grading template are empty. There is
nothing to share with a reviewer; proceed with an empty review list to retain
the failed, timed-out, interrupted and missing attempts in the denominator.

## Obtain independent judgments

For every completed output, the reviewer fills the opaque ID's reviewer ID,
task success, consequential wrong action and count of wrong assumptions.
The reviewer must differ from the declared ground-truth reviewer. A submitted
ID is not verification of the reviewer's identity or independence. Record
suspected unblinding separately. Do not remove disagreeable outputs or
alter the rubric to improve results.

## Recompute the review

```sh
python -m evals.task_context_external_blinded review \
  --plan plan.json --plan-sha256 "$PLAN_PIN" \
  --profile profile.json --profile-sha256 "$PROFILE_PIN" \
  --directory private-external-runs --materials materials.json \
  --packet reviewer-packet/packet.json \
  --key coordinator-key/key.json --key-sha256 "$KEY_PIN" \
  --reviews independent-reviews.json \
  --costs cost-spec.json --costs-sha256 "$COST_PIN" \
  --criteria criteria.json --criteria-sha256 "$CRITERIA_PIN" \
  --strata strata.json --strata-sha256 "$STRATA_PIN" \
  --output private-external-review.json --confirm-local
```

For a pooled-only review omit both strata options. Supply both for a
stratified review. The command recomputes the original external evaluation,
economics and existing pooled decision from retained files. It rechecks the
full frozen inventory and exact mapped output reviews. Changes to a receipt,
response, task, rubric, profile, private key or attempt population are
refused. An exact digest is not a trusted timestamp or a tamper-proof
filesystem snapshot. Keep the artifacts private and preserve any partial
write after interruption; do not overwrite it.

The result includes the original external review unchanged, exact reference
to the opaque review packet and private key, optional subgroup decision
and the combined decision. If required strata fail, pooled success cannot
override them. If omitted, the report explicitly says stratification was
not performed. No subgroup cost is allocated: overlapping groups may
share fixed costs. Neither branch of the workflow verifies real billing,
provider model identity, actual execution order, business outcomes or
rollout authorization.

## Verification

Run the existing collector, external capture, blinded review, economics and
pilot tests together with the new external review and subgroup regressions:

```sh
python -m pytest -q tests/test_task_context_collector.py \
  tests/test_task_context_external_capture.py \
  tests/test_task_context_blinded_review.py \
  tests/test_task_context_economics.py \
  tests/test_task_context_pilot_gate.py \
  tests/test_task_context_pilot_gate_integration.py \
  tests/test_task_context_pilot_strata.py \
  tests/test_task_context_pilot_strata_integration.py \
  tests/test_task_context_external_blinded.py
```

Fixtures use synthetic artifacts and do not establish that OWG improves
actual enterprise outcomes. Complete real authorized paired pilots with
source-based independent outcome verification before claiming ROI.
