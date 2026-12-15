# Multi-package trace reconciliation

This workflow compares independently reproduced standard trace packages
against one frozen preparation-time review population and independently
current portfolio. An original trace and its explicitly reauthored
replacement may both be supplied, along with other independently authored
alternatives. They are never automatically ranked or deduplicated.

## Inputs

Retain the source-history observation index and reproduction digest.
Every trace package must be independently verifiable using the exact
review bindings from one explicitly specified observation in that index.
The trace selection must be a separate private canonical file, outside
the corresponding package directory.

Prepare a canonical multi-package index with
`trace_lineage_operator.specification(history_pin, packages)`.
Each tuple consists of the observation ordinal, trace selection path,
selection byte digest, trace package directory, package digest, and
original trace byte maximum. The helper adds an explicit package ordinal.
The index requires distinct package digests and disjoint canonical paths.
A package may bind any supplied observation; its order in the index
does not establish chronology or a supersession relationship.

Use the advisory dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage`
with the same preparation and observation index flags as source history,
plus `--reproduction-sha256`, `--trace-package-index`,
`--trace-package-index-sha256`, and independently current portfolio
and optional current coverage bindings. For a changed current coverage
index supply the full latest coverage path and both digests.

## Inspect and select

Run `preview --show-private-json` locally. The report retains the
frozen prepared job denominator, the package roster and every trace
occurrence. For each trace occurrence, the existing independent
reconciliation operator establishes pending or already-retained state.
An additional exact review match against the last explicitly supplied
observation distinguishes eligible pending occurrences from stale or
missing-review ones.

An eligible occurrence is not an approval or a recommendation.
Two eligible packages can contain identical trace identities or
different human-authored trace alternatives. Counts distinguish
occurrences, distinct matching trace identities and distinct prepared
jobs. Nothing silently picks one of the alternatives.

Run `candidates --show-private-json` to obtain exact eligible
occurrence row digests. With `selection-preview`, supply
`--lineage-sha256` and repeated
`--occurrence PACKAGE JOB OCCURRENCE_ROW_SHA256` in intended new
retained arrival order. Only one occurrence per prepared job is allowed,
even if the occurrence comes from a distinct package. Selection cannot
exceed the independently current remaining session capacity. Retain the
exact selection via `selection-export` and independently recorded
preview digest; verify with `selection-verify`.

## Append and verify

Run `package-preview` with the retained `--lineage-selection`,
its byte digest and explicit `--max-package-bytes`. Export to a new
private directory with `package-export` and the preview digest.
The existing portfolio append operator reproduces each selected
session, human declaration, reason and trace, validates its prior
session prefix and exact declared arrival order, and builds a new
coverage index. The extra lineage status, selection and receipt bind
the chosen occurrences and the independently retained input roster.

Run `package-verify` to reproduce every output byte. The original
coverage index is not modified. Already-retained conflicting sessions
cannot be replaced through this workflow.

## Limits and safety

Up to twelve packages, twelve observations and 120 trace occurrences
are accepted. Independently reproduced trace package bytes have a
combined bound. Every input and output path is checked for disjointness
against the immutable preparation population; common review inputs are
handled by the existing history operator. All original packages and
review inputs are reread after reproduction, and again following append
projection. The reads are sequential, not a transactional snapshot.

The last supplied observation is explicit; it may not be the latest
review in reality. A missing review is not revocation. No actual
ancestry or supersession is inferred from trace package order. The
workflow neither establishes source truth nor interprets human reasons,
resolves questions, authenticates reviewers, authorizes distribution or
execution, or automatically changes evidence or source systems.
Keep all stable identifiers and session paths private.
