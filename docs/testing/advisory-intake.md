# Operator intake of external advisory responses

This local intake operation prepares a comparison round using a fixed
independently pinned roster. No provider is contacted. It records exact
response bytes and explicit missing and failed declarations. Returned
advice remains untrusted.

First use the existing advisory comparison template command with the
original minimized packet, packet byte digest, and explicit declared
member IDs. Keep this all-not-received roster separate and immutable.

```sh
python -m evals.task_context_pilot_delivery_advisory_intake template \
  --packet PACKET --packet-sha256 PACKET_PIN \
  --roster ROSTER --roster-sha256 ROSTER_BYTES_PIN \
  --round-id ROUND_ID --output NEW_ROUND_JSON --confirm-local
```

Complete the round declaration. For each member use returned with the
canonical absolute response path and exact original response byte SHA-256,
or not_received or declared_failed without a response path or digest.
Do not change the member population or order. The declaration must be
canonical JSON and independently byte-pinned.

Run preview with the original packet and roster arguments, replacing
--round-id and --output with --declaration ROUND_JSON and
--declaration-sha256 ROUND_PIN. Retain the printed digest. Replace preview
with export and add --bundle NEW_PRIVATE_DIRECTORY and --bundle-sha256
PREVIEW_PIN. The result contains comparison-index.json, the original
comparison bundle in comparison/, and intake-receipt.json. Use verify
to reproduce the same bytes from the original declarations and returns.

## Retained history

Create an explicit canonical history intake declaration with format
openworkgraph.delivery-advisory-history-intake.v1, packet_sha256,
roster_bytes_sha256 and rounds. Each round entry has round_id,
declaration_path, declaration_sha256, intake_bundle and
intake_bundle_sha256. Paths are canonical absolute private paths.
Retain two to eight distinct rounds in declared order.

Run preview-history with the original packet and roster flags plus
--history-spec HISTORY_SPEC and --history-spec-sha256 SPEC_PIN.
Replace preview-history with export-history and add --output NEW_INDEX
and --index-sha256 PREVIEW_PIN. The index is directly compatible with the
advisory history command. Verify-history reproduces its exact bytes.

No claim of identity, independent responses, semantic accuracy, delivery,
trusted chronology or gate resolution is made. Keep all raw returns,
private roster, declarations and intake artifacts local.
