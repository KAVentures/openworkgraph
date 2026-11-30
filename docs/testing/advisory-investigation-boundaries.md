# Batched candidate path checks

Investigation evidence intake uses an explicit OutputTargets collection
to pass the declaration, artifact index, retained artifact paths, and
optional destination through one original plan verification traversal.
The existing source-side disjoint-output checks still resolve every
candidate and compare it against every protected source. The collection
is only for read-only validation; it cannot be converted to a write path.

This avoids one complete plan reconstruction for each artifact. It does
not cache verification results across operations, weaken source protection,
or claim any measured performance improvement. Exact original evidence
bytes are still independently read and checked.
