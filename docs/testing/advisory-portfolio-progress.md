# Immutable advisory portfolio progress

Do not overwrite an existing portfolio declaration. The progress command
creates a new index and a receipt of exact changed packet rows. It retains
the original index, packet artifacts, review descriptors and revision
chains for verification.

Use the original descriptor, source, plan and index arguments from the
portfolio command. Run patch-template with repeated --packet-number flags
and --output NEW_PATCH_JSON. Each change includes an independently
recomputed expected prior-row digest and an incomplete replacement.

Fill each replacement with the full new packet row as specified in
advisory-portfolio.md. The new state may move from explicitly unexported
to exported or registered, or from exported to registered. Existing
packet custody directories cannot change. A registered review must retain
the exact advisory history and template. A changed current declaration
requires a verified chain beginning at the earlier declaration, or extending
the complete previously declared chain. A new review can be pending after
an explicit withdrawal; this is not lost progress or authorization.

Run preview with the original input flags and --patch PATCH_JSON
--patch-sha256 PATCH_BYTES_PIN instead of the packet-number and output
flags. Retain the printed digest. Replace preview with export or verify,
adding --bundle NEW_PRIVATE_DIRECTORY --bundle-sha256 PREVIEW_PIN.
Use the resulting index.json and revised_index_bytes_sha256 from its receipt
with the portfolio command to inspect current status.

This is a local, declared progress transition and does not prove the
historical completeness of the retained artifacts. It never authorizes
provider communication, approval, execution, or original action closure.
