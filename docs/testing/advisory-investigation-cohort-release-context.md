# Bounded release history context bundles

A plan declares up to eight distinct exact release history queries and
explicit page and aggregate byte budgets. Each query may start at its
own source-bound cursor. The history is checked once and every query
population is prepared once. Each emitted page is byte-for-byte identical
to the corresponding standalone query page.

Pages are considered in deterministic round-robin order. The aggregate
byte budget includes the canonical receipt, page files, and their
exact reference metadata. If a whole page cannot fit, that query does
not advance, while other smaller pages may still fit. A zero-page
bundle explicitly reports no progress. The receipt alone must fit.

Every query retains its total, matching, excluded, prior, emitted and
remaining row counts. Empty matching populations require a retained
empty page to count as complete. Query populations may overlap, so
counts must not be summed as distinct cases or outcomes.

Continuation derives only from an exact recomputed prior receipt. It
keeps incomplete query identities and their exact cursors, and excludes
already completed queries. A budget that cannot fit a page must be
increased to make progress. Context consumption, external distribution,
actual business outcome and execution are not established.
