# Inspect an explicit retained append package history

The artifact-only integrity route checks one package at a time. This
additional route checks an explicitly declared sequence of at least two
and at most ten retained append packages. It is not a discovery tool,
a source replay, or proof that this is the latest or only history.

Create a canonical index with
`trace_lineage_append_history_operator.specification(packages)`.
Each tuple contains a package kind, absolute private package directory,
independently recorded outer receipt digest, and inspection byte limit.
Supported kinds are ordinary lineage, human decision, and refreshed
human decision as documented in the artifact integrity route. The
index rejects repeated receipts, aliased or nested package directories,
and out-of-order package ordinals.

Use the dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-history`
with `--append-history-index`, its independent
`--append-history-index-sha256`, `--max-inspection-bytes`, and
`--confirm-local`. Run `preview`, retain its digest, and optionally
use `export` and `verify` with an exclusive private output path and
the preview digest.

The report contains aggregate counts, artifact-level digests,
individual package integrity summaries, and adjacent transition
checks. For each pair, the previous package's next portfolio and
coverage digests must match the next package's previous identities.
The previous retained coverage index session list and coverage
session row list must be exact prefixes of the next retained lists.
Session capacity, pending supplement counts and pending source
membership counts must agree with the reported new sessions and
membership changes. Repeated portfolio or coverage identities
are refused. A disconnected branch or two alternative append
packages from the same starting portfolio cannot be accepted
as a consecutive history.

Use `page` with `--history-sha256`, `--offset`, `--limit` and
`--show-private-json` for explicitly bounded package rows. Full
history counts remain visible on every page.

The original pre-first-package baseline is not supplied and its
session prefix cannot be independently reproduced by this route.
Later prefixes are compared between the supplied retained artifacts;
a matching digest chain is not independent verification of the
underlying source systems or authors. No original private source
path or artifact content is included in the output, and no source
path is followed. The original source-bound verification and
company-controlled review remain required where applicable.
