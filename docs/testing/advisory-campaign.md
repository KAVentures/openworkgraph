# Cross-plan advisory campaign coverage

The campaign command joins two to eight distinct verified planned portfolios
on the same exact original registered continuity source. Every original
action stays visible, including actions outside all plans. A selected
action can be unexported, exported, pending, or declared reviewed in
different plans. These are retained local observations, not independent
votes or evidence of provider delivery.

Create canonical JSON with format
openworkgraph.delivery-advisory-campaign-index.v1,
registered_continuity_bundle_sha256 and portfolios. Each portfolio entry
contains portfolio_id, plan_path, plan_sha256, index_path, index_sha256,
bundle_path and bundle_sha256. Paths are canonical absolute private
paths and each plan must be distinct. Retain the index byte digest.

```sh
python -m evals.task_context_pilot_delivery_advisory_campaign preview \
  --descriptor FIRST --descriptor-sha256 FIRST_PIN \
  --descriptor SECOND --descriptor-sha256 SECOND_PIN \
  --source REGISTERED_BUNDLE --source-sha256 SOURCE_PIN \
  --index CAMPAIGN_INDEX --index-sha256 INDEX_PIN --confirm-local
```

Retain the preview digest; replace preview with export or verify and add
--bundle NEW_PRIVATE_DIRECTORY --bundle-sha256 PREVIEW_PIN. The result
recomputes each original portfolio and verifies its retained exact files.

Repeated exact custody is counted separately from distinct custody.
Conflicting declared categories stay visible even when the exact custody
is repeated. The report does not count multiple copied or overlapping
reviews as independent corroboration. Historical withdrawal and reversal
counts are maxima observed in one declared chain, not sums across
overlapping plans; unknown history stays null.

The report's JSON remains private. The offline HTML contains only
ordinal categories, coverage and counts, not private paths, identifiers,
model rationale or notes. No provider is contacted, no original action
is closed and no execution is authorized.
