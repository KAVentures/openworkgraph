# Private same-packet advisory comparison

Use this optional local inspection only for explicitly declared returns from
the same minimized advisory packet. It is not a provider benchmark, independent
identity proof, outcome measurement, or an approval mechanism.

Generate a private canonical index:

```sh
python -m evals.task_context_pilot_delivery_advisory_comparison template \
  --packet PACKET_JSON --packet-sha256 PACKET_PIN \
  --member provider-a --member provider-b --output NEW_INDEX_JSON --confirm-local
```

All planned members initially have state not_received. Explicitly retain
declared_failed or not_received members even when there is no usable return.
For returned members, set state to returned, response_path to a distinct
canonical absolute local JSON file path, and response_bytes_sha256 to its
independently retained exact byte digest. This is a declared identity only,
not an authenticated provider identity. Retain the original packet and
response files privately. Use canonical JSON for the index (sorted keys,
compact separators, UTF-8, trailing newline as in the template).

Run index-digest with --packet, --packet-sha256, --index and --confirm-local
to obtain its exact byte digest; retain it separately. It validates the
declaration shape, not the original responses.

Run preview with the same arguments and --index-sha256 INDEX_PIN. Retain its
printed digest, replace preview with export and add --bundle NEW_DIRECTORY
--bundle-sha256 PREVIEW_PIN. Verify with the same arguments and verify command.
The private JSON retains all untrusted advice and explicit missing responses.
The static HTML only shows selected categorical counts and declared order
ranges. It excludes free text, paths and member identifiers.

Exact categorical disagreement is retained. Agreement among incomplete
returns is never described as complete agreement. Even full agreement does
not verify semantic advice or authorize any gate closure, review assignment,
provider ranking, business outcome or deployment.
