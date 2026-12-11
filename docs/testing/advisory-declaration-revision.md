# Immutable human advisory declaration revisions

A later human review may differ from an earlier declaration. Never overwrite
the earlier declaration or its notes. The revision command requires the
complete original history and template, the independently retained base
declaration and all its notes, and an explicit patch for selected items.

Use the same packet, history index, history source and human template
arguments as advisory-human-review.md. Supply --base BASE_JSON
--base-sha256 BASE_BYTES_PIN. Use patch-template with repeated --item flags,
--output NEW_PATCH_JSON and --confirm-local. The resulting private patch
has exact expected prior-row digests and deliberately incomplete changes.

For each change choose operation declare or withdraw. Declare requires
a nonpending supported human review state, a selected original investigation
step only when appropriate, declared reviewer ID and review date, plus a
new private note absolute path and exact byte SHA-256. Withdraw requires an
existing nonpending declaration, state pending, no selected step, a declared
reviewer and date and a separate new withdrawal note. The revised current
declaration marks the item pending, but the revision receipt retains the
previous note fingerprint and the withdrawal note fingerprint. Dates are
declared, not trusted; a reversal is explicitly reported.

Use preview with the original input arguments, --patch PATCH_JSON and
--patch-sha256 PATCH_BYTES_PIN, replacing the patch-template item and output
flags. Retain the printed digest. Replace preview with export or verify and
add --bundle NEW_PRIVATE_DIRECTORY --bundle-sha256 PREVIEW_PIN. The exported
declaration.json can be used as the current declaration for the existing
human review workflow with revised_declaration_bytes_sha256 from the
revision receipt. The base declaration, its notes, patch and revision notes
must remain available for independent verification.

This does not make the current-only review report a complete history.
Retain the revision receipts and original declarations separately. No
reviewer identity, trusted chronology, semantic quality or authority is
attested. No original action is resolved and no provider is contacted.
