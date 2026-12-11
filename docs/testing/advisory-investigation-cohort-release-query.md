# Bounded release history retrieval

The release query projection exposes release summaries, group releases,
case releases, and case transitions. Every query retains the original
population, filtered population, offset and remaining matching rows.

Release filters operate on release numbers. For transitions the range
selects the destination release number. Case and group selectors must
refer to the original frozen roster. Change filters are supported only
for case transitions. An absent report remains a null observation.

Cursor identity binds the exact retained history and query digests.
Rows remain whole within explicit byte and row limits. No artifact
bodies, original file paths or private review prose are returned.
The filesystem caller must independently verify original history
custody before supplying the retained report to this projection.
