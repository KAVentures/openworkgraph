# Chronological enterprise implementation review and remediation (#1663)

This tool extends the [enterprise pilot handoff](MCP_TASK_CONTEXT_PILOT_HANDOFF.md).
It reconstructs an exact bounded history of handoff reviews against the same
frozen provider suite and handoff obligations, and generates a worklist for the
declared owner. It does not create an agent task, send notifications, execute
remediation, or authorize deployment.

## Keep the original reviews

Retain every independently pinned handoff result, together with all original
private member workspaces, grades, cost/effort declarations, joint-source
artifacts where applicable, handoff declarations and exact evidence files.
Preserve the review dates used to generate those results.

A historical snapshot cannot be reconstructed from a summary alone. If the
attempt inventory or source review changes, preserve separate complete original
snapshots; a changed local project basis may make historical review impossible.
The same immutable member directory may be reused across multiple historical
declaration reviews only while the original suite result reproduces exactly.
Do not modify historical inputs to make them reproducible.

Create a private local index with two to twelve chronological snapshots.
Every path is an explicit absolute local filesystem path, not a URL.
The dates must increase strictly. Keep this index private: it contains local
paths to original artifacts.

```json
{
  "format": "openworkgraph.task-context-handoff-history-local-index.v1",
  "snapshots": [
    {
      "snapshot_id": "initial",
      "members_directory": "/private/pilot/members",
      "declarations_file": "/private/pilot/initial-declarations.json",
      "evidence_directory": "/private/pilot/initial-evidence",
      "as_of": "2026-10-20",
      "suite_review_sha256": "ACTUAL_SUITE_REVIEW_DIGEST",
      "declarations_sha256": "ACTUAL_DECLARATIONS_DIGEST",
      "handoff_review_sha256": "ACTUAL_INITIAL_HANDOFF_REVIEW_DIGEST"
    },
    {
      "snapshot_id": "later",
      "members_directory": "/private/pilot/members",
      "declarations_file": "/private/pilot/later-declarations.json",
      "evidence_directory": "/private/pilot/later-evidence",
      "as_of": "2026-10-21",
      "suite_review_sha256": "ACTUAL_SUITE_REVIEW_DIGEST",
      "declarations_sha256": "ACTUAL_LATER_DECLARATIONS_DIGEST",
      "handoff_review_sha256": "ACTUAL_LATER_HANDOFF_REVIEW_DIGEST"
    }
  ]
}
```

All fingerprints in this example are placeholders. Obtain the actual
independently retained pins from the original workflows. The local index
is a locator, not an attestation of any file contents.

## Freeze the exact historical scope

```sh
python -m evals.task_context_pilot_handoff_history specification \
  --index private-index.json --suite suite.json --suite-sha256 "$SUITE_PIN" \
  --handoff handoff.json --handoff-sha256 "$HANDOFF_PIN" \
  --output history-spec.json --confirm-local
```

This produces an exact chronological list of independently pinned review
snapshots, without local paths. Every original handoff review is recomputed.
Independently retain the printed specification digest. A history can only
account for the snapshots it includes; it cannot establish that the submitted
history is complete or that no earlier block existed. Do not truncate a
history to remove a known unresolved block.

## Declare every change

```sh
python -m evals.task_context_pilot_handoff_history prepare-changes \
  --index private-index.json --suite suite.json --suite-sha256 "$SUITE_PIN" \
  --handoff handoff.json --handoff-sha256 "$HANDOFF_PIN" \
  --history-spec history-spec.json --history-spec-sha256 "$HISTORY_SPEC_PIN" \
  --output changes-template.json --confirm-local
```

Each changed declaration produces an exact change row with a required
reason and the fingerprints of both old and new declarations. The
deterministic reasons distinguish initial review, new block, withdrawal,
repeat review, and corrective action review. A change in the as-of date
alone is not a changed declaration; an expired review remains visible
without manufacturing a remediation note.

Supply a distinct original remediation note for every change. Retain the
exact note bytes in a separate private folder named by the SHA-256 digest
plus .bin, then fill each remediation_note_sha256 field. The note should
explain the actual change and its limitations to an independent reviewer.
The tool validates the bytes and required change population, not the
truth or sufficiency of the note. A note may not reuse a review evidence
digest or another change's note. Each note is limited to 128 KiB and the
total note inventory to 32 MiB; no unrelated files are accepted.

Reviewed dates cannot move backwards. Repeating an existing reviewed
disposition requires a later review date and newly retained evidence.
A previously declared block survives withdrawal into pending and remains
unresolved across every included snapshot until a newly retained
corrective review postdates the block and explicitly records its change.
A later block remains visible even if the earlier one was closed.
The report does not verify that the corrective action actually occurred.

Independently retain the canonical digest of the completed changes
declaration. Do not overwrite or replace the original snapshots.

## Recompute history and worklist

```sh
python -m evals.task_context_pilot_handoff_history review \
  --index private-index.json --suite suite.json --suite-sha256 "$SUITE_PIN" \
  --handoff handoff.json --handoff-sha256 "$HANDOFF_PIN" \
  --history-spec history-spec.json --history-spec-sha256 "$HISTORY_SPEC_PIN" \
  --changes changes.json --changes-sha256 "$CHANGES_PIN" \
  --notes private-remediation-notes --output history-review.json --confirm-local
```

Every historical and current handoff is recomputed from its original inputs.
The report records all included snapshot pins and original dispositions,
the carried declared blocks, and the exact changed declarations. It contains
no evidence or note bodies and no local paths.

The current worklist includes a declared owner, action, blocking status
and due date for every obligation. Pending reviews and unresolved blocks
are due on the current declared as-of date; expired reviews are due on
the first day after the last current day; current reviews are scheduled
for that same future renewal date. An unresolved or failed original suite
gets its own blocking review action. Dates are calendar dates relative to
the declared as-of date, not authenticated deadlines or scheduled jobs.

A current handoff remains blocked if any included prior declared block
remains unresolved. A favorable current quality or cost result does not
override that block. Missing or expired evidence requires more review.
When all included requirements are declared satisfied, independent
implementation review is still required. No deployment permission or
business-outcome verification is granted.

Use --verify-report in place of --output, pointing to the existing report,
to recompute and compare its exact canonical bytes without overwriting.
A changed historical input, missing note, local reference or independent
digest requires investigation. The workflow performs bounded repeated
recomputation, not an atomic transaction across stores.

## Focused regression

```sh
python -m pytest -q tests/test_task_context_pilot_handoff_history.py \
  tests/test_task_context_pilot_handoff.py \
  tests/test_task_context_pilot_provider_suite.py
```

Synthetic tests cover exact historical reproduction, expiry, blocked
withdrawal, corrective review, note custody, and the complete local CLI.
Real enterprise review, source-state verification, operational monitoring,
and full integrated repository acceptance remain necessary.
