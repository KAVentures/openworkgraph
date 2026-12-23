# Explicit replacement of stale human question traces

This workflow complements the exact last-supplied-review guard. It
creates a fresh, standard trace package from explicit human decisions
against a different retained review. It does not update an original
trace, append coverage, automatically preserve old associations or
infer semantic relevance.

## Inputs and inspection

Retain the original preparation-time package, trace selection, and
trace package. Prepare the source-history observation index so the
first observation exactly reproduces the original trace preparation
and the last observation is the later retained review to inspect.
Retain the independently reproduced source-history digest.

Use the advisory dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-reauthor`
with the same original preparation and observation index arguments as
the source-history command plus:

- `--reproduction-sha256` for the independently reproduced history;
- `--original-trace-selection`, its byte SHA-256, the original trace
  package directory and package digest;
- `--original-trace-max-bytes` for the original package's exact bound.

Run `preview --show-private-json` locally. The report lists each
original traced job, its exact previous and last review identities,
and every old explicit association. Prior links are distinguished as
still eligible with the same reviewed claim row, still eligible with
a changed reviewed claim row, no longer eligible, or unknown because
a review binding is missing.

Only jobs with a different supplied review may be selected for
replacement. Missing review binding is not evidence that the prior
review was revoked. An unchanged review does not need replacement.

## Explicit human choices

For every selected stale job, prepare a canonical JSON choices file
using the helper `choices_value(status_pin, choices)`, or author its
equivalent object with format
`openworkgraph.delivery-advisory-customer-pilot-clarification-trace-reauthor-choices.v1`,
the exact `reauthor_status_sha256`, and `jobs`.

Each job contains `job_ordinal`, `status_row_sha256`,
`prior_decisions` and `new_associations`. Hash the entire original
status row for the job binding. Every prior decision contains the exact
`prior_association_row_sha256` of the displayed prior row, a
`decision`, `candidate_row_sha256`, and
`declared_association_state`. The decisions are:

- `drop`: explicitly omit the prior link; the last two fields must
  be null.
- `retain_declared_state`: explicitly reaffirm the prior declared
  association state using the exact current eligible candidate row.
- `replace_declared_state`: explicitly choose a different supported
  declared state against the exact currently eligible candidate row.

Prior decisions must include every original link, in original order.
An ineligible old candidate may only be dropped. A changed candidate
cannot inherit an old digest. Every new link requires the exact
current candidate row digest, question and claim digests and explicit
declared state. New links cannot duplicate prior pairs, even dropped
ones. Preserve current candidate order. Empty lists are explicit,
not permission to choose automatically.

Run `selection-preview` with `--status-sha256`, `--choices`,
`--choices-sha256`. Retain the resulting selection with
`selection-export` and the independently recorded preview digest.

## Export and verify

Run `package-preview` and `package-export` using the retained
`--reauthor-selection`, its SHA-256, a new private `--output`
directory, `--max-package-bytes` and `--replacement-trace-max-bytes`.
Export requires the exact preview digest. Preview is location-bound
because the standard trace package contains private session paths.

The outer package retains status, explicit selection, result and
receipt. The fixed `replacement-trace/` child is an ordinary trace
package, with its own standard selection, batch, individual traces,
private session bindings and receipt. To use the standard trace
verification/reconciliation route, retain a separate canonical copy
of its standard selection outside that child directory and supply the
exact last review bindings and standard replacement package digest.

No package is automatically appended to the portfolio. Current
portfolio reconciliation remains independently authoritative,
including pending versus already retained conflicting sessions.
Use a fresh history beginning with the replacement trace's review
observation for a subsequent guarded append.

## Boundaries

All source reads are sequential, not a transactional snapshot.
The last supplied observation is not proof of the actual latest review
or absence of other observations. No reviewer identity, source truth,
approval, semantic relevance, question resolution, gate clearance,
execution or external distribution is established. The new products
contain private stable identifiers and session paths. Keep them local.
