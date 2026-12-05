# Complete original-action advisory reconciliation

This optional private coordinator operation joins human advisory review
bundles back to the exact original registered continuity action inventory.
Unselected actions remain visible, including original failures or adverse
feedback. Multiple selections of an original action are retained as
observations, not independent votes.

Retain the original registered continuity descriptor paths and pins, the
registered bundle and its independent pin, plus each original minimized
advisory packet directory (including private custody), history index and
bundle, human template, declaration, notes and human review bundle.

Create a canonical local JSON declaration with format
openworkgraph.delivery-advisory-reconciliation-index.v1,
registered_continuity_bundle_sha256 and packets. Each packet entry has:

- packet_id: unique local identifier.
- ordinals: the original ordered selection, not packet-local item numbers.
- packet_dir and custody_sha256.
- history_index and history_index_sha256.
- history_bundle and history_bundle_sha256.
- human_template and human_template_sha256.
- human_declaration and human_declaration_sha256.
- human_bundle and human_bundle_sha256.

All paths must be canonical absolute private local paths, and all digests
must be independently retained. One to twelve packets are supported.
Run the following command and repeat the descriptor flags as required:

```sh
python -m evals.task_context_pilot_delivery_advisory_reconciliation preview \
  --descriptor FIRST --descriptor-sha256 FIRST_PIN \
  --descriptor SECOND --descriptor-sha256 SECOND_PIN \
  --source REGISTERED_BUNDLE --source-sha256 SOURCE_PIN \
  --index RECONCILIATION_INDEX --index-sha256 INDEX_PIN --confirm-local
```

Retain the preview digest; replace preview with export or verify and add
--bundle NEW_PRIVATE_DIRECTORY --bundle-sha256 PREVIEW_PIN. All original
packet custody and human review artifacts are recomputed. The JSON is
private and contains exact action fingerprints and human review declarations.
The static HTML excludes model text, note content, paths and declared
identifiers. The output is not an approval, priority ranking, inference of
representativeness, or resolution of the original action population.
