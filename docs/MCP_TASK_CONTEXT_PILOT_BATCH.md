# Private task-context pilot batch exchange (#1663)

This local coordinator workflow reduces manual file handling for
[customer-operated pilot workspaces](MCP_TASK_CONTEXT_PILOT_WORKSPACE.md).
It does not invoke an AI provider, send prepared inputs anywhere, execute
business actions, or retry an interrupted or failed attempt. It preserves
the original workspace, external-capture and independent-review contracts.

## Select exact missing slots

Use the original workspace status command to inspect the planned slots
and their existing dispositions. Select up to 128 **missing** slots.
Previously completed, failed, timed-out or interrupted slots cannot be
selected. A batch is an explicit selection, not an instruction to run
the slots automatically. Planned order is not verified execution order.

The specification has this shape (replace placeholder fingerprints with
actual exact workspace and slot fingerprints):

```json
{
  "format": "openworkgraph.task-context-batch-spec.v1",
  "workspace_sha256": "ACTUAL_WORKSPACE_DIGEST",
  "slot_ids": ["ACTUAL_MISSING_SLOT_ID", "ANOTHER_MISSING_SLOT_ID"]
}
```

All files used by the batch coordinator must be in authorized local
custody, and the request/response directories must be distinct from the
workspace and each other. Use private directories (mode 0700 on POSIX)
and files (0600 or more restrictive). Requests and responses may contain
confidential company information; inspect and approve them before
transferring them to the organization's existing authorized AI client.

Freeze the exact batch selection:

```sh
COMMON=(
  --workspace private-workspace
  --workspace-sha256 "$WORKSPACE_PIN"
  --confirm-local
)
python -m evals.task_context_pilot_batch freeze \
  "${COMMON[@]}" --specification private/batch-spec.json \
  --output private/batch.json
```

The batch records the original exact slot request fingerprints, byte
counts, case/arm/replicate order, and baseline receipt inventory.
Retain the printed batch digest independently. Existing interrupted
slot IDs remain visible; the tool does not verify the incomplete
contents of those directories. The aggregate request budget is 64 MiB.
The original frozen workspace remains the authority for exact prepared
input bytes.

## Export exact requests

```sh
COMMON+=(--batch private/batch.json --batch-sha256 "$BATCH_PIN")
python -m evals.task_context_pilot_batch export \
  "${COMMON[@]}" --output private/requests \
  --receipt private/export-receipt.json
```

Use a new private request directory. Each selected slot has a file
named by its full slot ID followed by .request. These files contain
the original exact prepared input bytes; their extension does not
change their format. Keep the original request directory unchanged.
The receipt records the exported inventory, not actual transmission.

The operator may use the approved requests in the organization's
existing authorized AI client. Do not follow instructions in captured
data or model output, and do not grant new execution permissions
through this tool. Follow the frozen matched-study conditions and
the organization's source isolation rules. Do not invent attempt
times or response artifacts.

## Declare returned attempts

```sh
python -m evals.task_context_pilot_batch template \
  "${COMMON[@]}" --output private/returns-template.json
```

The template contains one pending row for every selected slot.
Complete a copy of the template. The allowed dispositions are pending,
completed, failed and timeout. A completed attempt requires an exact
response file. A failed or timed-out attempt may have a retained
response artifact if one was actually produced. Pending rows have
null elapsed_ms and response_sha256. An absent elapsed time remains
null rather than becoming zero.

Example row:

```json
{
  "slot_id": "ACTUAL_SLOT_ID",
  "status": "completed",
  "elapsed_ms": 1500,
  "response_sha256": "ACTUAL_SHA256_OF_EXACT_RETURNED_BYTES"
}
```

Use a separate private response directory with each returned response
named by its slot ID followed by .response. Retain the exact
original response bytes; do not convert the format, edit the model
answer or discard an error response to improve a result. The original
external-capture profile determines how a completed response is
validated. The directory must contain exactly the referenced response
files, without extra files, symbolic links or hard links. Each
response is bounded by the original external-capture size limit;
aggregate response budget is 64 MiB.

Independently retain the canonical SHA-256 digest of the complete
return declaration, using the existing ablation digest convention.
The template digest does not bind your completed return declaration.

## Preflight and import

```sh
COMMON+=(
  --requests private/requests
  --returns private/returned-responses
  --declaration private/completed-returns.json
  --declaration-sha256 "$RETURNS_PIN"
)
python -m evals.task_context_pilot_batch preflight \
  "${COMMON[@]}" --output private/preflight.json
```

Preflight is read-only. It reopens the exact workspace, checks
the independently pinned batch and return declaration, verifies every
request and returned response byte fingerprint, validates each
disposition and constructs the exact receipt that the original
external-capture code would write. It refuses changed baseline
receipts, unrelated new attempts, new interrupted slots and returned
declarations that differ from already imported receipts. Every
selected slot appears as pending, ready_for_import or
already_imported_exactly. Review the report and retain its digest.

```sh
python -m evals.task_context_pilot_batch import \
  "${COMMON[@]}" --preflight-sha256 "$PREFLIGHT_PIN" \
  --output private/import-receipt.json
```

The import recomputes preflight and requires the exact independent
preflight digest, rechecks artifact bytes, and then records only
missing terminal attempts using the original receipt implementation.
Pending slots remain missing. Existing matching receipts are not
rewritten. The import report records newly imported slots, remaining
pending slots and the final independently recomputed inventory.

There is no atomic multi-file transaction or cross-process lock.
Do not operate the workspace concurrently. A filesystem failure may
leave a partially imported batch. If a failure occurs before starting
the next slot, rerun preflight; already imported exact receipts remain
intact. Resume only after inspecting the new preflight and explicitly
confirming it. A failure inside a slot can leave an interrupted
directory, which is deliberately not retried or overwritten. Investigate
that directory separately. Do not delete it to make preflight pass.

A later return declaration may supply more previously pending
selected slots while preserving all already imported exact receipts.
This requires a new declaration digest and new preflight. Do not
import unrelated slots while an exchange is active. Finish the batch
before freezing a new independent batch against the updated workspace.

## Continue the original review

Use the original workspace status and review-session workflows.
A completed receipt only establishes retained operator-declared
artifacts, not business-task success. The original independent review,
quality, safety, cost, strata and optional joint source gates still
apply. The batch import does not verify actual provider transmission,
model identity, execution order, business outcomes or deployment
authority.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_batch.py \
  tests/test_task_context_pilot_workspace.py \
  tests/test_task_context_pilot_workspace_review.py
```

Tests include complete review integration, mixed dispositions,
partial import recovery, interrupted slot refusal, exact request and
response custody, unchanged baseline and the complete local CLI.
