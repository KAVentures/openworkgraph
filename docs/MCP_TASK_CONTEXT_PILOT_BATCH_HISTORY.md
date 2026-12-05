# Matched pilot closed-exchange history reconciliation (#1663)

This read-only operator audit connects multiple independently retained
[closed exchanges](MCP_TASK_CONTEXT_PILOT_BATCH_CLOSURE.md) from the
same original matched suite. Each closure is reverified from the
original prepared requests, retained return files, independent
declaration digests and current terminal receipts.

The history is an explicitly declared order, not a trusted timeline.
The audit does not operate a provider, import or retry a task, repair
an interruption, or approve business execution.

## Retain the original closures

Close each batch using the original closure tool before collecting
unrelated later attempts. Retain the immutable planner exchange,
return files, completed declarations and independent declaration
digests, original closure report and independent closure digest.

Create a private history specification with up to 128 distinct
closed exchanges in the declared order:

```json
{
  "format": "openworkgraph.task-context-closed-exchange-history-spec.v1",
  "suite_sha256": "ACTUAL_ORIGINAL_SUITE_DIGEST",
  "exchanges": [
    {
      "exchange_id": "first",
      "closed_exchange_sha256": "ACTUAL_FIRST_CLOSURE_DIGEST",
      "batch_planner_preview_sha256": "ACTUAL_FIRST_PREVIEW_DIGEST",
      "planner_export_sha256": "ACTUAL_FIRST_EXPORT_DIGEST"
    },
    {
      "exchange_id": "second",
      "closed_exchange_sha256": "ACTUAL_SECOND_CLOSURE_DIGEST",
      "batch_planner_preview_sha256": "ACTUAL_SECOND_PREVIEW_DIGEST",
      "planner_export_sha256": "ACTUAL_SECOND_EXPORT_DIGEST"
    }
  ]
}
```

All fingerprints shown above are placeholders. Use the actual
independently retained originals. The audit rejects duplicate
exchange identifiers or closure digests. Retain the canonical
history specification digest independently.

Supply a separate private index JSON object, keyed by exactly the
declared exchange identifiers, with local path values:

```json
{
  "first": {
    "exchange": "/private/first-exchange",
    "returns": "/private/first-returns",
    "declarations": "/private/first-declarations.json",
    "declaration_pins": "/private/first-declaration-pins.json",
    "closed": "/private/first-closure.json"
  },
  "second": {
    "exchange": "/private/second-exchange",
    "returns": "/private/second-returns",
    "declarations": "/private/second-declarations.json",
    "declaration_pins": "/private/second-declaration-pins.json",
    "closed": "/private/second-closure.json"
  }
}
```

The example paths are illustrative only. Exchange and return directories
must be private and disjoint from one another and the original workspaces.
Keep review-ready member files in their original locations.

## Audit current receipt coverage

```sh
COMMON=(
  --members private-unified-bundle/members
  --suite private-unified-bundle/suite.json
  --suite-sha256 "$SUITE_PIN"
  --specification private/history-specification.json
  --specification-sha256 "$HISTORY_SPEC_PIN"
  --index private/closure-index.json
  --confirm-local
)
python -m evals.task_context_pilot_batch_history \
  "${COMMON[@]}" --output private/current-history.json
```

For the complete review-ready member layout add --review-ready.
Joint-required suites still require the original source registration
and local options checker.

Every original closure is independently reverified. Each later
declared exchange must preserve the exact terminal receipt digests
of all earlier baselines and selected slots. A selected slot
cannot appear in more than one closure. Incorrect declared order,
changed earlier receipts or missing original evidence refuses the
audit instead of silently constructing a different history.

The report reconciles every current terminal local receipt with
the declared closed-exchange population. Uncovered receipts are
classified separately:

| Category | Meaning |
| --- | --- |
| initial baseline | Receipt already in the first declared exchange baseline |
| between exchanges | Receipt newly present in a later declared baseline |
| after last exchange | Current receipt not present in the retained declared history |

These labels describe the structural relationship of exact receipt
inventories. They are not verified real-world timestamps. An uncovered
receipt could be legitimately collected outside this planner; the tool
does not fabricate a closure or treat it as unauthorized merely because
it is not covered.

The report also retains currently interrupted slots, original declared
interrupted slots and any later selected slot that appeared in an
earlier declared interruption population. Investigate such changes
separately. The tool does not attest historical interruption presence
or recommend retrying an interrupted operation.

All counts are provider slots, not independent human cases or successful
business outcomes. Complete coverage of current terminal receipts
does not imply complete coverage of the planned suite: other slots
may still be missing. The original independent suite acceptance
remains necessary.

If uncovered receipts, current interruptions or previously declared
interrupted slots later selected exist, the history report is
additional_evidence_required. Otherwise it is
closed_exchange_coverage_review_required. Neither is permission to
deploy or an outcome-quality judgment.

## Retain and reverify the report

```sh
python -m evals.task_context_pilot_batch_history \
  "${COMMON[@]}" --verify-report private/current-history.json
```

Verification compares the exact report bytes with a fresh current
inventory reconciliation. If new receipts were added, preserve
the earlier report and create a separately retained new audit
against the deliberately updated history. Do not edit the old report
or its independent digest.

All reports contain potentially sensitive receipt and slot identifiers
and digests. Keep them private. No raw request, output, or source
text is included. This is a sequence of local reads, not an atomic
snapshot or a trusted chronological ledger.

## Regression

```sh
python -m pytest -q tests/test_task_context_pilot_batch_history.py \
  tests/test_task_context_pilot_batch_closure.py \
  tests/test_task_context_pilot_batch_planner.py
```

Tests cover exact sequential closure history, preexisting and intervening
receipts, uncovered later receipts, current interruptions, wrong order,
missing or altered custody, and exact CLI report verification.
