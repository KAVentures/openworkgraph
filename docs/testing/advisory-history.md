# Retained advisory comparison history

Use this private local workflow when successive external AI advisory
comparisons refer to the exact same minimized packet and declared member
population. Retain every original index, raw response, and comparison
bundle. The declared sequence is not a trusted timeline.

Create canonical JSON with format
openworkgraph.delivery-advisory-history-index.v1, packet_sha256, and rounds.
Each round has round_id, index_path, index_sha256, bundle_path and
bundle_sha256. Paths are canonical absolute local paths. Independent
comparison index byte digests and bundle digests are required. The order of
rounds is explicitly declared; two to eight rounds are supported.

Use the original packet pin and separately retain the history index's exact
byte SHA-256. Run:

```sh
python -m evals.task_context_pilot_delivery_advisory_history preview \
  --packet PACKET --packet-sha256 PACKET_PIN \
  --index HISTORY_INDEX --index-sha256 HISTORY_INDEX_PIN --confirm-local
```

Retain the printed digest. Replace preview with export and add
--bundle NEW_PRIVATE_DIRECTORY --bundle-sha256 PREVIEW_PIN. The verify
command takes the same arguments and recomputes every original comparison,
including all retained response bytes. No files are modified in place.

The JSON retains every declared member state and exact categorical advice,
including earlier disagreement, missing returns and withdrawal. A changed
byte digest is a replacement observation, not a semantic judgment. The
offline HTML excludes identifiers, paths and free-form model responses.
All artifacts remain private. Agreement does not prove truth, independence,
source provenance, historical completeness or approval. No original review
action is resolved and no provider is contacted.
