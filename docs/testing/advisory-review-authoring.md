# Author human advisory reviews without manual JSON editing

Use the original packet, history index, history bundle and review template
and their independently retained digests. Every selected item requires one
explicit declaration. Use --pending ITEM, --investigate ITEM REVIEWER DATE
STEP NOTE_PATH NOTE_BYTES_SHA256, --decline ITEM REVIEWER DATE NOTE_PATH
NOTE_BYTES_SHA256 or --need-context with the same arguments as decline.
The investigation step must be one originally listed in the template.

Run preview with these flags and --confirm-local, then export with
--output NEW_DECLARATION and --output-sha256 PREVIEW_PIN. Verify reproduces
the exact declaration. Use its byte digest directly in the existing human
review module. Item order is restored to the original template order,
regardless of command-line order. Missing and duplicate items are refused.

To revise an existing declaration, use preview-revision, export-revision
or verify-revision and add --base BASE --base-sha256 BASE_BYTES_PIN.
Declare only items to change. To return a previously declared review to
pending, use --withdraw ITEM REVIEWER DATE NOTE_PATH NOTE_BYTES_SHA256.
Each revision requires a new distinct note and preserves all earlier
notes. The resulting exact patch is compatible with the existing
declaration revision workflow, not an overwrite of the base.

Notes remain in their original local files, independently byte-pinned.
No reviewer identity, approval, chronology or semantic accuracy is
attested. No original action is resolved and no execution is authorized.
