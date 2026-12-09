# Private follow-up declaration authoring

Authoring avoids manual path copying and canonical JSON construction. All
operations reproduce exact original retained inputs, and export only
explicitly selected declarations. Preview prints the canonical byte digest.
Export requires that digest and a new private destination; verify reopens the
exact original inputs and compares the complete saved bytes. Authoring does
not submit any review, change a source, clear a gate, or authorize deployment.

The unified command is:

```sh
python -m evals.advisory_investigation customer-pilot-followup-author --help
```

Select preview, export or verify, then one declaration kind. Each kind has its
own --help. Use --confirm-local for every operation. Use --show-private-json
to inspect a receipt containing only source pins and bounded metadata, not
declaration contents or private paths. The actual declaration is written only
by explicit export. Save the independently retained preview digest before
exporting. Export and verify take --output and --expected-sha256.

## Build the original history index

```sh
python -m evals.advisory_investigation customer-pilot-followup-author preview history-index \
  --snapshot "$PACKAGE_ONE" "$PACKAGE_ONE_PIN" \
  --snapshot "$PACKAGE_TWO" "$PACKAGE_TWO_PIN" --confirm-local
```

Provide two to twelve original package root/digest pairs. The author validates
the complete retained history; it does not invent the prior package digests.
Retain the authored index byte digest as the --index-sha256 used later.

## Author a review template

Use review-template with the index, index-sha256, followup-sha256 and
confirm-local arguments. Every original item is initially unassigned.
Export a new file, edit a private copy and independently retain the resulting
canonical byte digest. Never reuse the template digest after editing.

## Build the note index

Use note-index with the same original follow-up arguments, declaration and
declaration-sha256, plus one --note BYTES_SHA256 PATH per submitted note.
The note roster must match every declared submission exactly; no additional
paths, duplicate notes or implicit note digests are permitted. An empty
roster is accepted only when no notes are declared.

## Build a bounded query

Use query with the original follow-up arguments and optional --kind,
--priority, --arm-id, --criterion, --limit. Use explicit category filters
rather than handwritten JSON. If review-state or due-state filters are
needed, provide the complete original declaration, note index, inspection
date and review digest group. The preview includes total and matching
inventory counts but no item records. The query itself can be reused with
the bounded view operator.

## Build the minimized board policy

```sh
python -m evals.advisory_investigation customer-pilot-followup-author preview board-policy \
  --index "$INDEX" --index-sha256 "$INDEX_PIN" --followup-sha256 "$FOLLOWUP_PIN" \
  --mode decisions_only --minimum-frozen-occurrences 1 --confirm-local
```

The mode and minimum are always explicit. Use bounded_counts only if the
private operator intends aggregate numeric detail. This is not permission
to distribute the result.

## Build the human-review history index

Use review-history-index with the original follow-up arguments and repeated
--review DECLARATION DECLARATION_SHA256 NOTE_INDEX NOTE_INDEX_SHA256
INSPECTION_DATE REVIEW_SHA256 groups. The author reproduces every original
review and the resulting retained history. Original note files may be reused
across snapshots, but the output must remain disjoint from all sources.

No external provider, customer source system, reviewer identity verification,
original gate resolution, execution or deployment is part of these operations.
