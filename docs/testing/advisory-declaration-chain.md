# Complete retained human advisory declaration revision chain

A current declaration and a standalone revision are not a complete history.
This optional local chain command independently verifies each retained
revision in explicitly declared order, starting at an original independently
pinned human declaration. Each next revision must reproduce the exact
previous bundle's declaration bytes. All original notes and withdrawal
notes must remain available, including notes removed from current review.

Create canonical JSON with format
openworkgraph.delivery-advisory-declaration-revision-chain-index.v1,
template_sha256, initial_declaration_bytes_sha256 and revisions. Each
revision entry contains revision_id, patch_path, patch_bytes_sha256,
bundle_path and bundle_sha256. Paths are canonical absolute private local
paths. Retain the exact index byte SHA-256 independently.

Use the original packet, history index, source, template and base flags
from the declaration revision workflow, together with the chain index:

```sh
python -m evals.task_context_pilot_delivery_advisory_declaration_chain preview \
  --packet PACKET --packet-sha256 PACKET_PIN \
  --index HISTORY_INDEX --index-sha256 HISTORY_INDEX_PIN \
  --source HISTORY_BUNDLE --source-sha256 HISTORY_PIN \
  --template TEMPLATE --template-sha256 TEMPLATE_PIN \
  --base INITIAL_DECLARATION --base-sha256 INITIAL_PIN \
  --chain-index CHAIN_INDEX --chain-index-sha256 CHAIN_INDEX_PIN --confirm-local
```

Retain the printed digest. Replace preview with export or verify and add
--bundle NEW_PRIVATE_DIRECTORY --bundle-sha256 PREVIEW_PIN. The report
preserves item-level state history, withdrawn reviews, date reversals and
changed declared dispositions. Notes cannot be reused across the retained
chain, even if the original note was withdrawn from the current declaration.
The offline HTML contains only ordinal categories, not identifiers,
note fingerprints or note text. All artifacts remain private.

The chain proves consistency of the explicitly retained input sequence,
not that the sequence is historically complete, externally authenticated,
chronologically trusted or independently reviewed. A declared investigation
or later review never closes an original action. No provider is contacted,
no gate is overridden, and no deployment is authorized.
