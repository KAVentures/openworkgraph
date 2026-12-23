# Append with retained refreshed decision provenance

A decision refresh produces a new ordinary selection against a changed
lineage. This route binds the complete original decision and retained
refresh package to the authoritative append, rather than accepting a
detached ordinary selection as proof of the decision's provenance.

Use the dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-decision-refresh-append`
with all previous/current lineage and decision-source flags from the
decision refresh route. Supply:

- `--refresh-package` and independently recorded
  `--refresh-package-sha256`, the retained output of refresh.
- `--refresh-selection` and `--refresh-selection-sha256`, the
  separately retained fresh human decision specification, not the
  ordinary selection emitted by the refresh package.
- `--max-refresh-package-bytes`, the exact original refresh limit.
- `--max-append-bytes`, the ordinary lineage append package bound.
- `--max-package-bytes`, the whole custody package bound.

Run `preview`, retain its digest, then use `export` with
`--output` and `--expected-sha256` for a new exclusive private
directory. Use `verify` to reproduce its bytes. The local confirmation
flag is mandatory; JSON output requires the explicit private output flag.

The operator reproduces both original source-bound lineage observations,
the prior single or collated human decision package, the fresh human
decision specification and the complete original refresh package.
All-defer decisions remain valid refresh outcomes but cannot append.

It independently reproduces the current authoritative lineage again and
uses the existing portfolio append with the exact selected session
bindings. The output preserves standard append files and adds
`private-lineage-refresh-append-audit.json` and its package receipt.
The audit binds the original decision and fresh decision, both lineage
digests, selected occurrence and package identities, arrival order,
previous and next portfolio/coverage and the exact transition.

The audit retains all frozen jobs: selected exact sessions, explicitly
deferred jobs and jobs outside the previous decision scope. Previously
retained sessions cannot be reappended, and nonselected job retention
must not change. It distinguishes explicit reaffirmation of the exact
prior package occurrence, the same exact trace in a different package,
a different trace, and selection following previous deferral. No
automatically inherited decision or silent scope expansion is permitted.

All original paths remain unchanged. The ordinary next coverage index
is compatible with the existing portfolio workflow. Original retained
files and source bindings are rechecked after the append projection.
Sequential reproduction is not a transactional snapshot.

This is evidence custody, not reviewer authentication, a decision
about source truth, an inference of chronological priority, semantic
relevance, or company authorization to act. It does not execute
source-system actions or authorize external distribution.
