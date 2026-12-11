# Retained advisory portfolio timeline

The timeline verifies an explicitly declared sequence of progress updates,
starting from the independently pinned initial portfolio index. Each step
must reproduce its exact base, patch, saved index and progress receipt.
The current portfolio is recomputed from all original source artifacts.

Create canonical JSON with format
openworkgraph.delivery-advisory-portfolio-timeline-index.v1,
plan_sha256, initial_index_bytes_sha256 and updates. Each update entry
contains update_id, patch_path, patch_bytes_sha256, bundle_path and
bundle_sha256. Paths are canonical absolute private paths. Retain the
index byte SHA-256 independently. Declare one to twelve distinct updates
in their original linked order.

```sh
python -m evals.task_context_pilot_delivery_advisory_portfolio_timeline preview \
  --descriptor FIRST --descriptor-sha256 FIRST_PIN \
  --descriptor SECOND --descriptor-sha256 SECOND_PIN \
  --source REGISTERED_BUNDLE --source-sha256 SOURCE_PIN \
  --plan PLAN --plan-sha256 PLAN_PIN \
  --initial-index INITIAL --initial-index-sha256 INITIAL_PIN \
  --timeline-index TIMELINE --timeline-index-sha256 TIMELINE_PIN --confirm-local
```

Retain the printed digest. Replace preview with export or verify and add
--bundle NEW_PRIVATE_DIRECTORY and --bundle-sha256 PREVIEW_PIN. The private
report shows every original action, packet transitions, state history,
original failure flags and prior reviews no longer current. Retained
revision-chain withdrawals remain visible when a current action is pending.
Unknown chain history remains unknown, not zero. The static HTML omits
identifiers, paths, note text and model advice.

The timeline cannot prove that omitted historical updates never existed.
It proves consistency of this explicitly retained sequence only, not a
trusted chronology, semantic quality or authority. Keep all original inputs.
Nothing is sent to a provider, no original action is closed, and no
execution is authorized.
