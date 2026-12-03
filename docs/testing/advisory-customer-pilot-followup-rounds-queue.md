# Private round-ledger reconciliation and review queue

The multi-round ledger has an independent arithmetic validator. It
reconstructs the declared row-hash/state transitions from the original
inventory and optional initial review. It checks every round's assignment,
intake, selection, counts and submission history. This verifies retained
report consistency, not source-system truth or completeness. The local
operator separately reopens every exact original package and source.

## Reproduce the queue

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-queue preview \
  --index "$INDEX" --index-sha256 "$INDEX_PIN" --followup-sha256 "$FOLLOWUP_PIN" \
  --round-index "$ROUND_INDEX" --round-index-sha256 "$ROUND_INDEX_PIN" \
  --rounds-sha256 "$ROUNDS_PIN" --confirm-local
```

The operator reproduces the original round ledger and final selected review,
or retains the explicit absence of a final selection. It returns a queue over
every original follow-up item. Export or verify using --output and
--expected-sha256 with the independent queue preview digest.

Queue priorities are deterministic display categories, not decisions,
risk estimates or instructions. Multiple concerns can apply to one item,
so concern counts overlap. A submitted review does not clear an original
gate. Missing and explicitly pending returns remain distinct; the latest
selected exchange refers to the last round where that item was selected,
not necessarily the final round. The report retains prior candidate
submissions even when the candidate was not selected. Exact historical
note-digest reuse is a structural identity observation, not proof of
independence, misconduct, or duplicated real-world outcomes.

## Author a bounded query

Use query-spec-preview or query-spec-export with the original queue
arguments and --queue-sha256. The optional filters include priority,
concern, concern-match (any or all), original-kind, final-state, latest-round,
arm-id, criterion, and limit (1–100). The default detail mode is
category_only; choose exact_subject explicitly to include the original
structured subject. Both are private. The Python helper additionally
supports exact final due-state filtering.

The query preview prints its canonical byte digest. Export with the
independently retained digest. Page-preview, page-export and page-verify
take --filters and --filters-sha256. To continue, retain the exact
next_cursor object and next_cursor_sha256 from the previous page and
provide both --cursor and --cursor-sha256. A changed filter, queue,
previous item or offset invalidates a cursor.

Every page retains the original frozen inventory count, matching and
excluded counts, and exact offset. Category-only rows omit original
subjects; both modes omit owner/reviewer labels and note bytes or note
digests. The queue itself contains private historical note identities and
structured subjects; do not distribute it without a separate authorized
review. No anonymity, authenticated chronology, source truth, original
gate resolution, access, deployment or business action is established.
