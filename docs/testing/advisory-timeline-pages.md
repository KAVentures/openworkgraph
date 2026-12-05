# Bounded private portfolio timeline context

Read an already retained independently pinned timeline without loading the
entire report into an agent's context. The source receipt and exact files
are verified. This is snapshot verification, not fresh recomputation of
underlying work evidence. Use the timeline verify command for that.

Choose a page size from 1 to 50 (default 25). Pages also have an independent
64 KiB ceiling and the plan has a 2 MiB ceiling. Nothing is silently
truncated. Filter using repeated --state, --initial-state, --chain-state,
--action-source, --action-type, --continuity-state, --concern or --history.
Within each category alternatives are OR; different categories combine
with AND. Repeated --require-flags and --require-chain-flags must all be
true. Unknown chain history does not match a known true flag. Counts for
known chain events only cover explicitly verified declared chains.

```sh
python -m evals.task_context_pilot_delivery_advisory_timeline_pages preview \
  --source TIMELINE_BUNDLE --source-sha256 TIMELINE_PIN \
  --state review_pending --history unknown --page-size 20 --confirm-local
```

Retain the digest; replace preview with export-plan and add
--plan-sha256 PLAN_PIN --output NEW_PLAN_JSON. The plan includes complete,
matching and omitted counts and exact byte digests for every page.

```sh
python -m evals.task_context_pilot_delivery_advisory_timeline_pages export-page \
  --source TIMELINE_BUNDLE --source-sha256 TIMELINE_PIN \
  --plan PLAN --plan-sha256 PLAN_PIN --page-number 1 \
  --output NEW_PAGE_JSON --confirm-local
```

Replace export-page with verify-page to compare exact bytes. Pages contain
only allowlisted categorical action histories, original ordinals, packet
numbers and counts. They omit reviewer identifiers, note fingerprints and
content, model rationale, exact action fingerprints and local paths.
Unknown historical counts are represented as null, not zero. A filter
with no matches has zero pages, not an invented empty page.

All pages remain private; separate authorization is required to share
anything externally. No page represents a ranking, original action
resolution, trusted chronology, semantic finding or execution authority.
