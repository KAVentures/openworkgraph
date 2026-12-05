# Author a comparison round without manual JSON editing

Use the original minimized packet, independently retained packet digest,
fixed roster file and independently retained roster byte digest. Explicitly
declare each roster member once, with one of returned, declared_failed, or
not_received. Returned members require the exact original local response
file and independently retained byte digest.

```sh
python -m evals.task_context_pilot_delivery_advisory_round_authoring preview \
  --packet PACKET --packet-sha256 PACKET_PIN \
  --roster ROSTER --roster-sha256 ROSTER_PIN --round-id ROUND_ID \
  --returned member-a RESPONSE_FILE RESPONSE_BYTES_PIN \
  --failed member-b --not-received member-c --confirm-local
```

Retain the printed declaration byte digest. Replace preview with export
and add --output NEW_DECLARATION_JSON --declaration-sha256 PREVIEW_PIN.
Use verify with the same arguments to reproduce the exact declaration.
The original roster order is preserved regardless of command-line order.
No missing member is silently filled, and unknown or repeated members
are rejected. An invalid or altered response blocks the declaration.

The resulting file and byte digest can be used directly with the existing
advisory intake preview/export commands. Preserve all original response
bytes; this command never normalizes or modifies a provider return.
No provider is contacted, no identity or semantic judgment is attested,
and no external distribution or execution is authorized.
