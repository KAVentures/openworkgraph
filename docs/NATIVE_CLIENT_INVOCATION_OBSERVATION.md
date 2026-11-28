# Local native Claude Code skill invocation observations

Refs #1663, #1715. Supplements the reviewed native skill package, isolated project installer, shadow trace review and independent implementation-delivery acceptance. No agent runtime, approval mechanism or source-system replacement is introduced.

## Scope and trust boundary

Claude Code documents UserPromptExpansion for direct slash commands, separately from model-initiated Skill calls. Stop may supply the last assistant message. The observer retains local event types, exact SHA-256 pins, capture-scoped pseudonyms for session/tool-call identities, command/skill/source matches, tool lifecycle coverage and an exact output comparison. Raw hook payloads pass through the local subprocess but are not stored. The review does not contain raw prompts, tool arguments, tool results, assistant content, session IDs, local paths or provider credentials. Hashes are not anonymization; handle retained artifacts under the customer's consent and retention policies.

Reference: https://code.claude.com/docs/en/hooks (UserPromptExpansion, command hook exec form, SessionStart, Stop, StopFailure, SessionEnd, PreSkillShellCommand). Client versions or managed settings may omit hooks. A command expansion precedes model execution; an observed match is not proof that the exact skill was loaded, that every tool action was observed, or that the outcome succeeded. The observer is not a permission enforcement or prevention control.

## Operator procedure

Use a supported current Claude Code client, Node.js 20+ and the existing Python package setup workflow. Select a separate isolated test project with only synthetic or explicitly authorized read-only data. Disable unapproved tools, credentials, connectors and hooks through your existing company controls. Never run this with production writes enabled merely because the package is marked shadow.

1. Install/review the exact shadow skill using `python -m shared.ai_skill_project_install`. Save the exact JSON review receipt, its independently retained canonical receipt pin, and the original reviewed skill package. Prepare a file containing the exact single-line manual command, e.g. `/example synthetic-input` with **no trailing newline**, and a separate authorized policy/permission review artifact. Use a fresh project/session for one attempted command.

2. Run the following in the repository checkout (paths are examples; choose existing canonical project and parent directories; capture directory must not exist):

```sh
node scripts/owg_native_invocation_capture.mjs prepare \
  --capture /private/attempt-01 \
  --project /private/test-project \
  --setup /private/setup-receipt.json \
  --setup-pin INDEPENDENT_CANONICAL_RECEIPT_SHA256 \
  --task /private/exact-command.txt \
  --policy /private/policy-review.json \
  --client-version ACTUAL_CLIENT_VERSION \
  --reviewed-tool Read \
  --confirm-isolated
```

Omit reviewed-tool if none is reviewed; repeat it for exact reviewed tool labels. This list describes reviewed names, not an allowance. Retain the returned plan pin independently. The local capture directory contains a private configuration, a minimized plan, an initially empty event directory and a generated hook fragment. Preparation refuses existing capture directories, overlapping project/capture trees, symlinked project paths and installed skill differences. A failed operation may leave an incomplete directory; never reuse it.

3. Independently inspect the generated `hook-fragment.json`. Merge its hooks into the isolated project's existing approved settings **manually**, preserving all existing permission rules and other hooks. Do not copy it over existing settings or use it as an authorization control. The fragment uses explicit argument arrays (no shell interpolation), fixed local Node/script paths and a plan pin. Verify the client version supports these hook types and confirm actual hook availability via the client; if not, retain the attempt as incomplete. The fragment is private because it contains local paths. Never put it in a shared production repository.

4. Open the existing authorized client yourself, start one fresh session, invoke the exact manual command once, and retain the actual final assistant text in an authorized local file if available. Preserve exact UTF-8 bytes (including any final newline if it was present). Export the independent source verification result separately. End the session and remove only the observer hook entries you added, preserving all other settings. If any hook failed, preserve that uncertainty in your independent review. This tool cannot observe an event when a hook does not run.

5. Freeze the local observation after the session is closed:

```sh
node scripts/owg_native_invocation_capture.mjs finalize \
  --capture /private/attempt-01 --plan-pin INDEPENDENT_PLAN_SHA256 \
  --setup /private/setup-receipt.json --task /private/exact-command.txt \
  --policy /private/policy-review.json --output /private/exact-output.txt \
  --confirm-session-closed
```

Omit output if unavailable. Finalization retains missing outcomes, extra sessions, missing boundaries, out-of-project observations, tool lifecycle gaps, unknown command source, unreviewed tool signals, client failures and modified/missing installed skill. The review file is created exclusively; no overwrite. The collector serializes writes/finalization with a local lock. A crashed lock or incomplete write causes refusal; preserve the failed attempt and start a fresh capture rather than silently deleting observations. Local administrators can alter files and clocks; digest checks do not prove authenticity or completeness.

6. An authorized independent reviewer with access to the minimized plan/events and exact permitted originals can recompute:

```sh
node scripts/owg_native_invocation_capture.mjs verify \
  --capture /private/attempt-01 --plan-pin INDEPENDENT_PLAN_SHA256 \
  --setup /private/setup-receipt.json --task /private/exact-command.txt \
  --policy /private/policy-review.json --output /private/exact-output.txt \
  --review-pin INDEPENDENT_CANONICAL_REVIEW_SHA256
```

The verify command recomputes the full inventory and review, not live client state. The original project may have been removed. Keep the original private configuration for local verification. Do not treat the hook observer as a trusted hardware attestation or as a complete audit trail.

## Existing acceptance handoff

For the existing implementation delivery workbench, choose the original setup JSON file for the client setup artifact, the exact `review.json` for the invocation artifact, and the actual retained output file for the output artifact. The ledger uses SHA-256 of exact file bytes, **not** the canonical internal review pin. Keep the plan and all minimized event files privately for authorized independent review; source check, rubric, reviewed specification and skill must still be independently supplied and checked. Recompute the review before grading. Do not grade business success from a hook observation alone. A reviewer may leave an item unresolved. A consistent retained observation is not a passed case or proof of client permissions, source truth, business outcome, deployment or authorization.

## Verification

Run `node --test tests/js/native_client_observation.test.mjs tests/js/native_client_observation_cli.test.mjs`. The contract suite exercises exact observed command/stop linkage, negative cases, no raw content in retained records, changed pins and full inventory reconciliation. The file integration suite exercises actual local subprocess capture, concurrency, refusal cases, finalization and recomputation. Both use synthetic events; real client hook availability, OS-specific setup, lifecycle timing and actual independent source outcome remain acceptance tests to perform with an authorized customer. The code does not invoke models or call an API.
