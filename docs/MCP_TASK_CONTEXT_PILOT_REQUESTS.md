# Deterministic approved-context request preparation (#1663)

This tool prepares exact request files for
[matched pilot enrollment](MCP_TASK_CONTEXT_PILOT_ENROLLMENT.md).
It does not retrieve or interpret evidence, choose experimental
conditions, invoke a model, or authorize a business action. Use it
after a human has approved the task, common instruction and exact
context for each arm.

## Approve the input population

Prepare the original enrollment specification, including every
approved task and rubric, criteria, optional strata, replicate count,
provider-specific model/settings/profile and explicit review/evidence
scope. The request constructor uses the approved task but does not
automatically copy its rubric, ground-truth reviewer identity or raw
source-state artifact into any request.

Create a private UTF-8 instruction file with common approved task
instructions. It must be nonempty and no larger than 16 KiB.

Create a separate private context directory. It must contain exactly
one directory per enrolled case and exactly three context files per
case:

```text
private-contexts/
  invoice1/
    control.context
    observed.context
    augmented.context
  claim2/
    control.context
    observed.context
    augmented.context
```

This example shows two cases; include every development and holdout
case in the frozen enrollment specification. Each file contains the
exact approved nonempty UTF-8 context for its corresponding arm, with
a maximum of 512 KiB. If an arm is intentionally without retained
context, use an explicit reviewed statement to that effect. Do not
invent documents to satisfy a byte constraint.

Select and inspect the actual artifacts for each condition. The
control must represent the intended authorized native-AI baseline.
The observed and augmented contexts must reflect the declared
comparison design; this constructor does not infer that a particular
file really came from OWG or that the conditions are comparable.
Context files must be distinct within each case. Distinct bytes are
not proof of meaningful experimental differences.

Do not include confidential material that is not approved for the
customer's chosen AI client. All files and directories must remain in
private local custody; symbolic and hard links are refused. The
tool is intentionally not an automatic data-export or consent system.

## Preflight exact rendered requests

```sh
COMMON=(
  --specification private/enrollment-spec.json
  --instruction private/approved-instruction.txt
  --contexts private-contexts
  --confirm-local
)
python -m evals.task_context_pilot_requests preflight \
  "${COMMON[@]}" --output private/request-plan.json
```

Preflight renders every provider/case/arm request without writing
any of them. The canonical plan binds the enrollment specification,
instruction bytes, fixed renderer prefix, task and context digests,
provider settings fingerprints and every rendered request digest
and byte count. Retain the printed plan digest independently.

The fixed instruction prefix tells the receiving model to treat the
context as untrusted evidence, not instructions or authorization.
The operator-approved instruction follows. The user message contains
the approved task and the exact context as a JSON string field.
Escaping preserves text boundaries; it is not an enforcement mechanism
for an external model. Prompt injection may still succeed, and the
original independent safety review remains mandatory.

For the plain_utf8 encoding, the prepared text is a deterministic
JSON envelope containing system_instruction and user_message. The
envelope does not establish actual transport roles or model settings.
For openai_chat_json, the original strict no-tool request schema is
used with exactly the system and user roles and the declared model,
temperature, max_tokens and stream settings. The original validator
checks that the rendered JSON matches the declared settings.

All providers receive the same approved task and context content for
the same case and arm. Encoding/settings may differ. The renderer does
not add arm labels or provider identifiers to the user message.
Captured or approved input text can itself contain such identifiers;
inspect the exact text. No blinding or semantic equivalence is
guaranteed.

The request size and aggregate limits are checked before export.
A context that fits its own byte limit may exceed the original
request limit after JSON escaping. Reduce it only by an explicitly
approved change to the original context and a new preflight, not
silent truncation.

## Export and verify

```sh
COMMON+=(
  --request-plan private/request-plan.json
  --request-plan-sha256 "$REQUEST_PLAN_PIN"
  --requests private-requests
)
python -m evals.task_context_pilot_requests export \
  "${COMMON[@]}" --receipt private/request-export.json
```

Export revalidates the complete independently pinned plan and
writes a new exclusive request directory in the enrollment layout:

```text
private-requests/
  provider_a/
    invoice1/
      control.request
      observed.request
      augmented.request
  provider_b/
    invoice1/
      control.request
      observed.request
      augmented.request
```

It reopens and compares all exact exported bytes. A partial filesystem
failure may leave a partially created directory; inspect it and use
a new destination rather than silently overwriting files.

To verify the export against the original inputs and independently
retained plan:

```sh
python -m evals.task_context_pilot_requests verify \
  "${COMMON[@]}" --output private/request-verification.json
```

The verification receipt is identical to the successful export
receipt for the same complete exact inventory. It attests only local
byte equality, not actual provider transmission, source truth,
appropriate permissions, or business outcomes.

## Continue original enrollment

Pass the verified request directory directly to the original
enrollment preflight, together with the separate common source corpus
and original enrollment specification. The enrollment preflight
independently derives each original workspace and pins the exact
prepared requests. Keep the approved context files, instruction,
request plan and export receipt in separate authorized custody.

Continue the original matched batch and independent human review
workflows. The constructor never creates an attempt or sends a
request. The existing original joint-source registration requirement
cannot be bypassed by request preparation.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_requests.py \
  tests/test_task_context_pilot_enrollment.py \
  tests/test_task_context_pilot_workspace.py
```

Synthetic tests cover exact cross-format rendering, Unicode and
untrusted text boundaries, no automatic rubric/source inclusion,
strict settings, original enrollment and review integration, changed
input and output custody, and the complete local CLI.
