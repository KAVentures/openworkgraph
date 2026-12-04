# Author portfolio progress from verified artifacts

Use the original continuity descriptor/source, packet plan and current
portfolio index flags, all with independently retained digests. The authoring
command generates a standard immutable progress patch. It derives the exact
packet custody directory from a retained review descriptor, instead of
requiring operators to copy it from a different JSON document.

Declare exported-only packets with --exported PACKET_NUMBER PACKET_DIRECTORY.
Declare registered reviews with --registered PACKET_NUMBER DESCRIPTOR PIN.
If revising a current registered declaration, also declare --revision-chain
PACKET_NUMBER INITIAL_DECLARATION INITIAL_PIN CHAIN_INDEX INDEX_PIN
CHAIN_BUNDLE BUNDLE_PIN. A previously retained chain may not be omitted
or silently replaced. Changes must be explicit, and no existing packet may
regress to an earlier custody state.

Run preview with --confirm-local, retain the printed byte digest, and run
export with --output NEW_PATCH --output-sha256 PREVIEW_PIN. Verify reproduces
the exact patch. Then use the existing advisory portfolio progress command
with the authored patch and its byte digest to produce a new immutable
portfolio index and progress receipt.

The authoring command revalidates the original planned packet, previous
portfolio, exact registered review and any declared revision chain before
writing. It does not mark original actions resolved, infer approval or
authorize provider communication or execution. No old artifact is modified.
