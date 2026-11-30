# Bounded retained advisory reconciliation pages

The local page command reduces repeated context loading for operators and
agents working from an already retained reconciliation bundle. It checks all
saved bytes against the independent reconciliation receipt. This is explicitly
a retained-snapshot read, not fresh recomputation of original work evidence.
Use the original reconciliation verify operation with its original descriptor
and artifact paths to revalidate underlying source inputs separately.

The default page size is 25 actions; the maximum is 50. Every page also has
a 64 KiB byte ceiling. If a page is too large, choose a smaller size. The
plan itself is limited to 2 MiB. Nothing is silently truncated.

An optional categorical filter can match coverage, declared disposition,
action source (--action-source), continuity state, action type, original review step or retained
advisory concern. Repeat a filter flag for alternatives within that category.
Different categories are combined with AND. Every repeated require-flags
value must be true. The plan includes complete, matching and omitted
population counts, including retained original failures. A filter with no
matches produces zero pages, not a synthetic empty page.

```sh
python -m evals.task_context_pilot_delivery_advisory_pages preview \
  --source RECONCILIATION_BUNDLE --source-sha256 SOURCE_PIN \
  --coverage not_selected --page-size 20 --confirm-local
```

Retain the printed plan digest. Replace preview with export-plan and add
--plan-sha256 PLAN_PIN --output NEW_PLAN_JSON. The plan records independent
structured and exact byte digests for every deterministic page. Page order
follows original action ordinals and is not an urgency or risk ranking.

```sh
python -m evals.task_context_pilot_delivery_advisory_pages export-page \
  --source RECONCILIATION_BUNDLE --source-sha256 SOURCE_PIN \
  --plan PLAN_JSON --plan-sha256 PLAN_PIN --page-number 1 \
  --output NEW_PAGE_JSON --confirm-local
```

Replace export-page with verify-page to compare exact retained page bytes.
Each page contains the original and omitted population size, its own scope
and only allowlisted categorical facts. It excludes free-form AI advice,
human reviewer identifiers, note fingerprints and text, local paths and
exact original action payload fingerprints. The source and query digests
bind the page to the retained snapshot. They are not authentication or a
trusted timestamp. All files remain private and require separate authorization
before external distribution. No filter or review action closes any original
gate or authorizes execution.
