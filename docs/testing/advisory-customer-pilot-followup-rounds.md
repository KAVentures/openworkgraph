# Explicit multi-round reviewer lineage

The retained round chain connects guarded assignment amendments, reviewer
exchange selections, returned candidate packages and explicit coordinator
decisions. Use this when a local pilot needs multiple successive rounds.
The chain preserves the original frozen inventory and earlier candidate
submissions even when a candidate was not selected for further inspection.

## Index shape

Create a canonical JSON object using the pure specification helper in
`task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_operator`.
The format is
`openworkgraph.delivery-advisory-customer-pilot-followup-rounds-index.v1`.

The object contains followup_sha256, initial_review and rounds. The
initial_review is either null (the first round then requires an initial
assignment amendment) or a binding with declaration, note_index,
inspection_date and review_sha256. File bindings are objects containing
path and bytes_sha256. Package bindings contain root and package_sha256.
All paths are explicit private absolute paths. Digest values must be
retained independently of the files.

Each round contains exactly:

- assignment: null to reuse the selected incoming review, or an object
  containing amendment (file binding) and package (retained assignment
  package binding).
- selection: original exchange selection file binding.
- return_index: original candidate intake return index file binding.
- candidate_inspection_date: declared ISO date used for that intake.
- candidate_package: retained candidate intake package binding.
- intake_history: null or an object containing index (file binding) and
  history_sha256. The candidate must be its exact final checkpoint.
- decision_declaration: original explicit coordinator declaration file binding.
- reason: absolute local path to the exact private decision reason.
- decision_package: retained coordinator decision package binding.

There may be one to eight ordered rounds. The next round's incoming
review is derived only from the verified selected-review descriptor of the
previous round. A deferred selection terminates the chain. Retained
candidate, assignment and decision packages must be distinct private
directories. Original immutable note files may be referenced in later
rounds. An output or index must not overlap any source file or directory.

## Reproduce the retained chain

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds preview \
  --index "$INDEX" --index-sha256 "$INDEX_PIN" --followup-sha256 "$FOLLOWUP_PIN" \
  --round-index "$ROUND_INDEX" --round-index-sha256 "$ROUND_INDEX_PIN" --confirm-local
```

Export or verify using the same arguments and --output and
--expected-sha256. The operator reproduces every original retained package
and verifies the exact source identities again. The helper index_preview
also reproduces the complete chain before returning the canonical index
and its independent byte digest; index_retain writes or verifies those
bytes exclusively.

The report contains round source digests, declared dates, original gate
state counts, selection decisions, acknowledgment rosters, changed item
identities, candidate and selected submission histories. Original adverse
candidate submissions remain visible even if an earlier decision retained
the original review instead. Later favorable declarations do not establish
clearance. Previously selected submitted review rows cannot be changed by
assignment or intake.

No private note text, reason text, owner/reviewer labels or filesystem
paths appear in the report. It is still private and can contain stable
source and item digests. It is not anonymization. Neither identity nor
chronology is authenticated, complete history is not established, no
source is modified, and no gate, external distribution, deployment or
business execution is authorized.
