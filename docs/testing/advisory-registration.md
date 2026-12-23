# Register retained advisory reviews for reconciliation

Avoid manually copying packet-local item numbers and original ordinals.
The local registration command independently verifies an existing original
registered continuity bundle, private advisory packet custody, history,
human template, declaration, note files and human review bundle.

Record each packet review with the original descriptor and source arguments
used for registered continuity. Supply its local packet ID and these
existing independently pinned artifact pairs:

- --packet-dir and --custody-sha256
- --history-index and --history-index-sha256
- --history-bundle and --history-bundle-sha256
- --human-template and --human-template-sha256
- --human-declaration and --human-declaration-sha256
- --human-bundle and --human-bundle-sha256

Use record, --output NEW_DESCRIPTOR_JSON and --confirm-local.
Retain the printed descriptor digest. Original ordered ordinals are derived
from verified private custody, not accepted as a manually supplied mapping.

To compose an exact original reconciliation index, use:

```sh
python -m evals.task_context_pilot_delivery_advisory_registration preview-index \
  --descriptor FIRST --descriptor-sha256 FIRST_PIN \
  --descriptor SECOND --descriptor-sha256 SECOND_PIN \
  --source REGISTERED_BUNDLE --source-sha256 SOURCE_PIN \
  --packet-review-descriptor PACKET_DESCRIPTOR \
  --packet-review-descriptor-sha256 PACKET_DESCRIPTOR_PIN --confirm-local
```

Repeat the packet review descriptor arguments in explicit desired order.
Retain the printed index byte digest. Replace preview-index with export-index
and add --output NEW_INDEX_JSON --index-sha256 INDEX_PIN. Use verify-index
to reproduce the same bytes from all original inputs. The result can be
used directly with the existing advisory reconciliation operation.

All descriptors and indices contain private paths and evidence fingerprints;
do not send them to an external provider. Registration and composition do not
attest reviewer identity, semantic quality, independence or approval. No
original action is resolved and no provider is contacted.
