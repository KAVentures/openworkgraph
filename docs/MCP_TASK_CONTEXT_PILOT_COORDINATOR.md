# Read-only matched pilot coordinator readiness (#1663)

This tool connects the existing local matched pilot suite, batch attempt
exchange, independent reviewer workflows, retained joint source evidence,
and acceptance decision. It does not create attempts, distribute reviewer
packages, change evidence, invoke a model, read live providers, approve
deployment, or authorize business actions.

The coordinator can inspect incomplete member stages explicitly without
inventing absent outcomes. Invalid or stale supplied artifacts cause the
inspection to refuse, rather than being silently counted as absent.

## Prepare the original suite

Use the original [matched provider suite](MCP_TASK_CONTEXT_PILOT_PROVIDER_SUITE.md)
and [matched batch exchange](MCP_TASK_CONTEXT_PILOT_SUITE_BATCH.md).
Retain the frozen suite, independently pinned workspace plans, exact
attempt inventories and, for joint-required studies, original source plans
and joint criteria. The original member directories use the pre-review
layout, while this coordinator's separate staging directories contain
review inputs. This avoids overwriting the original private workspaces.

Generate one explicit stage declaration per provider:

```sh
COMMON=(
  --members private-members
  --suite private/suite.json
  --suite-sha256 "$SUITE_PIN"
  --confirm-local
)
python -m evals.task_context_pilot_coordinator template \
  "${COMMON[@]}" --output private/stage-templates.json
```

The generated JSON object maps each member ID to a stage declaration.
An empty stage is valid and means no review or source artifacts have yet
been declared. The template does not assess or modify existing attempts.

Example declaration for an original verified reviewer session that has
not yet been assembled into final review inputs:

```json
{
  "format": "openworkgraph.task-context-coordinator-stage.v1",
  "member_id": "provider_a",
  "workspace_sha256": "ACTUAL_WORKSPACE_DIGEST",
  "session_sha256": "ACTUAL_REVIEW_SESSION_DIGEST",
  "key_sha256": "ACTUAL_PRIVATE_KEY_DIGEST",
  "review_input_sha256": null,
  "source_assignments_sha256": null
}
```

All fingerprints are placeholders. Use the actual independently retained
canonical digests of the original artifacts. Do not calculate replacement
digests to conceal unexpected changes. Every stage must identify the
exact original workspace. Session and private key digests must both be
null or both be present. A final review input requires both. An
output-only suite cannot declare source assignments.

## Stage original private artifacts

Use separate private coordinator directories, not public reviewer
directories. Each provider has one directory named by its frozen member
ID. Include every provider, even if it has no review artifacts.

For a member with no supplied artifacts:

```text
private-staging/
  provider_a/
    stage.json
```

For a member with a prepared original reviewer session:

```text
private-staging/
  provider_a/
    stage.json
    packet.json
    key.json
    session.json
```

Copy the exact original opaque packet and private coordinator key and
session. Do not distribute this directory to reviewers. If the attempt
inventory has changed since session preparation, this inspection will
refuse. Retain the old session separately and deliberately prepare a
new original session when appropriate. Do not edit an old session to
make it fit new outputs.

For a member with completed assembled review inputs:

```text
private-staging/
  provider_a/
    stage.json
    review.json
```

The review.json file must be the exact original complete coordinator
bundle from [review assembly](MCP_TASK_CONTEXT_PILOT_REVIEW_ASSEMBLY.md).
It contains the original session, packet, private key, complete grades,
costs and effort inputs. In dual mode it also retains the original
adjudication materials. Set review_input_sha256 to the separately
retained canonical bundle digest. The session and key digests still
belong in stage.json, but do not copy extra separate files when
review.json already contains them.

For a joint-required member with retained source return artifacts, add:

```text
    assignments.json
    source-documents/
```

Set source_assignments_sha256 to the original independently retained
canonical assignments digest. The source documents must conform to
the existing [joint source evidence](MCP_TASK_CONTEXT_PILOT_JOINT_EVIDENCE.md)
contract. The original source plan and joint criteria remain in the
original member directories. Source returns can be inspected before
human output review is complete, but cannot independently establish
overall task success. Missing source documents declared explicitly in
the original assignments remain missing, not verified.

Only the exact declared files and directories are allowed. Use private
regular files without symbolic/hard links, and private directories.
Keep the complete staging directory separate from the member workspaces.
The JSON staging budget is 64 MiB total, in addition to original
per-file and source-evidence limits. All review data remains sensitive.

Create a separate stage-pins.json object mapping each member ID to the
independently retained canonical digest of its completed stage.json.
The empty template digest does not bind your later declarations.

## Inspect and reproduce readiness

```sh
python -m evals.task_context_pilot_coordinator inspect \
  "${COMMON[@]}" --staging private-staging \
  --stage-pins private/stage-pins.json --output private/readiness.json
```

The minimized report contains, for every member:

- Exact current attempt inventory and status fingerprints, missing,
  interrupted, failed, timed-out and completed counts, and the next
  missing slot ID. It does not recommend retrying an interrupted
  or failed slot.
- Verified original session fingerprint, packet fingerprint, declared
  review mode, opaque entry count and explicit incomplete-inventory
  policy, when supplied. No private mapping or raw text is included.
- Recomputed original output review decision and independent effort gate
  when a complete assembled bundle is supplied.
- Recomputed retained historical source review and disposition counts
  when a joint source return is supplied. This is not a live source
  read or a verified causal association.
- Original member decision when all required member artifacts exist.
  The original full suite is recomputed only when every member has
  the required artifacts, retaining all original quality, safety,
  economics, effort, strata and joint gates.
- Review-only next actions for missing/interrupted attempts, missing
  reviewer sessions, assembly, source returns, known failures, and
  remaining evidence. These are inspection hints, not execution tasks.

An explicitly incomplete session may be reviewed by the original
contract; it does not turn missing attempts into successes. A known
output/effort/member failure remains visible even if other members
are not yet reviewed. A missing stage does not count as a passing gate.
The report separates the coordinator disposition from the exact
original full-suite decision; a favorable complete review is still
only declared_criteria_met_review_required.

The report contains no raw source, prompt, output, grade, private key,
or local file path. Opaque identifiers and fingerprints may still
be sensitive and must remain in authorized custody.

To reproduce the exact report without overwriting it:

```sh
python -m evals.task_context_pilot_coordinator inspect \
  "${COMMON[@]}" --staging private-staging \
  --stage-pins private/stage-pins.json --verify-report private/readiness.json
```

The tool checks the original attempt inventories and stage inputs
again before emitting a result. It cannot provide an atomic transaction
across stores or authenticate the people supplying the evidence. Keep
the original artifacts and independent pins for audit.

Continue the original operational handoff and longitudinal monitoring
after a complete suite review. No successful inspection establishes
actual provider transmission, reviewer independence, business outcomes,
deployment readiness, or execution authority.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_coordinator.py \
  tests/test_task_context_pilot_provider_suite.py \
  tests/test_task_context_pilot_review_assembly.py
```

Synthetic tests cover partial and complete member stages, known failures,
stale sessions, exact independent pins, dual review, joint-required
source evidence, and exact CLI report reproduction.
