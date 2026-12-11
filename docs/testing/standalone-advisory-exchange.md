# Standalone advisory exchange

This optional operator workflow needs only the minimized advisory-packet.json
and independently retained exact packet SHA-256. It does not need the private
custody mapping, registered continuity directory, or source artifacts.
Use private directories (mode 0700 on Unix) and files (0600).
Categorical validation cannot establish source provenance. Separate authorization
is required to send even minimized categories to an external provider.

Run:

```sh
python -m evals.task_context_pilot_delivery_advisory_exchange preview-prompt \
  --packet advisory-packet.json --packet-sha256 PACKET_PIN --confirm-local
```

Retain the printed digest independently. Replace preview-prompt with
export-prompt and add --bundle NEW_PROMPT_DIRECTORY --bundle-sha256 PREVIEW_PIN.
The directory contains prompt.txt (with the exact packet digest supplied),
response-template.json (intentionally incomplete until edited), and
prompt-receipt.json. Use verify-prompt with identical arguments.

If separately authorized, copy the prompt into an existing external AI.
Save the returned JSON privately without Markdown fences. Use
response-digest --response PROVIDER_JSON --confirm-local to obtain its exact
original byte digest, and retain it independently; this alone does not validate.

```sh
python -m evals.task_context_pilot_delivery_advisory_exchange preview-return \
  --packet advisory-packet.json --packet-sha256 PACKET_PIN \
  --response PROVIDER_JSON --response-bytes-sha256 ORIGINAL_RESPONSE_PIN \
  --confirm-local
```

Retain the printed digest. Replace preview-return with export-return and add
--bundle NEW_RETURN_DIRECTORY --bundle-sha256 PREVIEW_PIN. The result contains
canonical response.json and a receipt including canonical_response_sha256.
Use verify-return to reproduce the bundle. This is the canonical structured
digest needed by the original coordinator's review-return command; it still
recomputes the private original custody and source independently.

No provider is contacted, no external distribution or deployment is authorized,
and advice is not verified for correctness, identity, approval or closure.
Never send the private coordinator mapping to the external AI.
