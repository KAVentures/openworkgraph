# Registered delivery continuity

Use this optional private operator workflow after independently recording two
or more original worklist snapshot descriptors with the existing registration
command. It combines descriptor verification, original review recomputation,
exact retained worklist byte verification and continuity export.

Run the following command using the actual local paths and independently
retained descriptor digests (repeat both flags in declared snapshot order):

```sh
python -m evals.task_context_pilot_delivery_registered_continuity preview \
  --descriptor first.json --descriptor-sha256 FIRST_DIGEST \
  --descriptor second.json --descriptor-sha256 SECOND_DIGEST \
  --confirm-local
```

Retain the printed digest separately. Replace `preview` with `export` and add
`--bundle NEW_PRIVATE_DIRECTORY --bundle-sha256 PREVIEW_DIGEST` to produce the
index, specification, original continuity JSON/HTML/receipt and registered
receipt. The same flags with `verify` reproduce all saved bytes from original
artifacts and independently pinned descriptors. A changed or missing original
worklist bundle is refused, even if its descriptor and review digest still
exist. Use a new directory outside the protected original evidence.

The HTML remains a private ordinal-only review aid; the JSON and index contain
private identifiers and absolute paths. Do not distribute the bundle without
separate authorization. This is not a trusted timestamp, proof of historical
completeness, approval, identity attestation or deployment authorization.
No external AI or provider is invoked. Files must be retained for later
recomputation; no guarantee of an atomic multi-source snapshot is made.
