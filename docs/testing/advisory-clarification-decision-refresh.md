# Explicit refresh of a retained human decision against changed lineage

An existing decision package binds one exact lineage report. New review
observations, a different trace-package roster, or independently changed
portfolio state may invalidate the ordinary selection, even when the
underlying trace bytes have not changed. This workflow compares two
explicit source-reproduced lineage observations and requires a fresh
human decision for every previously resolved job.

## Previous and current bindings

Use the dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-decision-refresh`.
Use the usual lineage review flags to bind the previous lineage.
The original prepared review package and preparation-time source
arguments are shared. Specify a separate next observation index and
digest, its independently reproduced history digest, next trace package
index and digest, independently current next portfolio digest, and
optional complete next coverage bindings using the `--next-*` flags.
The two lineages must describe the same frozen prepared job population.

Supply the original retained single-declaration or collation decision
package through the canonical decision-source descriptor supported by
the decision append custody route. Unlike append, a valid previous
all-defer decision may be refreshed.

The operator independently reproduces both lineages and the original
decision package. Identical immutable source paths may legitimately
appear in both observations; each reproduction validates its own
pins and path separation. The new portfolio is explicitly supplied,
not proven to be the latest or a descendant merely by this comparison.
A previously retained prepared job cannot silently disappear or change
its retained session identity.

## Inspect changes

Run `status-preview` with `--decision-source` and its byte digest.
Inspect the report privately using `--show-private-json`. The report
distinguishes previously deferred and omitted jobs, a previous selection
now retained exactly or differently, missing or different last review,
an exact prior package occurrence still eligible, a missing prior package
with an identical trace in another eligible package, and a missing prior
package without an identical eligible alternative.

All current occurrences are visible for each prepared job. An exact
trace identity is not semantic equivalence, and a matching alternative
does not transfer a prior decision. A missing review is not revocation.
A previously retained exact session cannot be appended again.

## Explicit fresh decisions

Retain the preview status via `status-export` and independent digest.
Use `choices_value(refresh_pin, choices, arrival)` to create a separate
canonical human choices file. Each tuple contains job ordinal, exact
refresh job-row digest, `defer` or `select_current_occurrence`,
package ordinal and occurrence row digest. Deferral requires null for
the last two fields. Every previously resolved job must have an explicit
new decision, in original job order. Jobs outside the prior decision
scope cannot be implicitly added; author a new scoped review separately.

The final explicit arrival list contains each newly selected job
exactly once and excludes deferred jobs. All selections must bind the
current occurrence digest, not a previous digest, and must fit current
remaining capacity. Selecting an alternative or reaffirming the same
exact prior occurrence is a distinct new decision.

Use `selection-preview` with `--refresh-sha256`, `--choices`,
`--choices-sha256` and retain the selection via `selection-export`.
The original human declaration is unchanged.

## Package

Use `package-preview` with `--refresh-selection`, its byte digest
and `--max-package-bytes`. Export to an exclusive private directory,
then verify via `package-verify`. The package preserves status, new
decisions, result and exact receipt. A nonempty new selection produces
an ordinary lineage append selection for the separate existing append
workflow. All-defer produces none. This route does not itself append
coverage or execute source actions.

Source reads are sequential, not transactional. The report does not
prove chronological priority, review revocation, actual source truth,
semantic relevance, reviewer identity, approval or authority to act.
