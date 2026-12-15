# Explicit local revision authoring

The lineage revision authoring operator converts a human-authored intent into
the existing evidence or acceptance patch format. It derives declaration
preconditions and replacement byte digests rather than asking the operator to
calculate every task and slot digest manually. It does not apply the patch.

Use the current lineage scope's revision-base operation to obtain the exact
plan digest, prior declaration digest, and current evidence report digest
(if any). Retain canonical compact intent JSON with the following fields:

- format: openworkgraph.delivery-advisory-investigation-lineage-revision-intent.v1
- scope_sha256: exact retained scope digest
- kind: evidence_revision or acceptance_revision
- investigation_plan_sha256: current plan digest
- investigation_evidence_sha256: current evidence report digest, or null for
  evidence revisions that do not yet have a retained report
- previous_declaration_sha256: current revision base declaration digest
- declared_revision_date: null for evidence; explicit ISO date for acceptance
- task_edits: nonempty array of explicit edits

For evidence edits each task has task_id, state, blocked_reason, and
artifact_edits. Each slot edit has artifact_id, state, and path. A retained
slot names an absolute canonical private file; a removed slot has null path.
Task and slot identities must already exist in the independently verified
base. An omitted slot is unchanged. For acceptance edits each task has
task_id, state, review_date, note, and reason. A pending decision has null
review_date and note; the reason is still required.

Invoke the module:

    python -m evals.task_context_pilot_delivery_advisory_investigation_lineage_revision_author_operator preview --scope /private/scope.json --scope-sha256 SCOPE_PIN --intent /private/intent.json --intent-sha256 INTENT_PIN --confirm-local

Supply real independently retained digests in place of the placeholders.
After reviewing the categorical receipt, use export with the same arguments
and --output NEW_PRIVATE_DIRECTORY --expected-sha256 RECEIPT_PIN.
The directory contains patch.json, replacement-index.json (evidence only),
and authoring-receipt.json. Use the existing scope revision preview/export
operations with these generated patch and index pins. Verify can recompute
the authored bundle against the original scope, intent and replacement files.

The scope and intent must remain unchanged, source paths must be separate,
and replacement files must retain their exact bytes. Private text is
contained only in the authored patch, not echoed in the categorical receipt.
The authoring receipt does not establish evidence completeness, review
authenticity, execution authorization, or permission to distribute material.
