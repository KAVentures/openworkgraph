# Bounded private follow-up views

The follow-up inventory can be large. The view operator independently
reproduces it before returning a bounded page or a minimized static board.
An optional review is reproduced from its original declaration and note bytes.
There is no network access, source-system authentication or deployment authority.

## Query

Build a canonical JSON filter object using the pure helper
`task_context_pilot_delivery_advisory_customer_pilot_followup_query.specification`.
Every filter binds to the original follow-up digest and optional review digest.
The helper accepts a limit from 1 through 100, canonical category/priority
rosters, an exact arm or criterion, and optional review/due states. Empty
rosters mean no filter for that dimension. Exact source population counts,
matching counts, excluded counts and page positions are kept separately.
No owner or reviewer labels or private note text are returned.

```sh
python -m evals.advisory_investigation customer-pilot-followup-view query-preview \
  --index "$INDEX" --index-sha256 "$INDEX_PIN" --followup-sha256 "$FOLLOWUP_PIN" \
  --filters "$FILTERS" --filters-sha256 "$FILTERS_PIN" --confirm-local --show-private-json
```

For another page, retain the exact next_cursor object as canonical JSON
and its next_cursor_sha256 independently. Pass them using --cursor and
--cursor-sha256. The cursor is tied to the exact filter, source and previous
item; changing a filter, review or source invalidates it. The next cursor is
null when there are no remaining items. Query-export and query-verify take
--output and --expected-sha256; they require exact preview identity.

## Minimized board

Create a policy using
`task_context_pilot_delivery_advisory_customer_pilot_followup_board.policy`.
The two modes are decisions_only and bounded_counts. The latter enables
aggregate counts only if the declared overall frozen occurrence count reaches
an explicit minimum of 1 to 192. The board contains no per-arm counts,
item IDs, paths, note text, owner labels or reviewer labels. It still exposes
whether review categories and adverse declarations are present. This is a
private minimization mechanism, not anonymization or permission to share.

```sh
python -m evals.advisory_investigation customer-pilot-followup-view board-preview \
  --index "$INDEX" --index-sha256 "$INDEX_PIN" --followup-sha256 "$FOLLOWUP_PIN" \
  --policy "$POLICY" --policy-sha256 "$POLICY_PIN" --confirm-local
```

Use board-export and board-verify with a new private output directory and
the preview package digest. The directory contains a canonical JSON board,
fixed offline HTML and exact receipt. The HTML has a restrictive content
security policy, fixed styling and no links, scripts, forms or remote assets.

## Optional independently reproduced review

For either view, provide the entire group of declaration, declaration-sha256,
note-index, note-index-sha256, inspection-date and review-sha256 flags.
Partial groups are refused. The original follow-up is reproduced again
rather than trusting a copied report. Note custody remains local and outputs
must not overlap original source paths or notes. No original gate is resolved.
