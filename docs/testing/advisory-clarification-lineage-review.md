# Private offline review of multi-package trace alternatives

This workflow produces a private, deterministic static review from
independently reproduced trace lineage. It is not approval, a semantic
review, source truth verification, or a recommendation about which
trace to retain. The existing reconciliation and append operators
remain authoritative.

## Scope

Use the dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-review`
with the same source-history, multi-package index, current portfolio
and optional latest coverage flags as the lineage operator.

Run `scope-preview` with `--lineage-sha256`, repeated `--job`
ordinals in original prepared-job order, and `--mode`. Retain the
canonical scope with `scope-export` and independently recorded
`--expected-sha256`. Scope binds the entire exact lineage report
and each selected job row. A changed lineage invalidates the scope.

Modes:

- `counts_only`: ordinals, state counts, source membership counts,
  and artifact-level digests only. Stable source identities are not
  exported, and a decision worksheet is unavailable. This is still
  private operational data, not a guarantee of anonymity.
- `exact_identity`: all alternatives for each selected job, exact
  trace/review/package and occurrence digests, and a blank private
  decision template. Use only with explicitly authorized local
  access to those identifiers.

The projection independently checks the exact package/job/occurrence
joins and counts before rendering. Omitted jobs retain their state
denominators; no omitted alternative is silently counted as reviewed.
Selected and omitted jobs share remaining capacity. Their hypothetical
maximum selectable counts are not additive.

## Offline review

Run `review-preview` with `--scope`, `--scope-sha256` and
`--max-review-bytes`. Export with `review-export` to an exclusive
private directory and the preview digest. Verify with `review-verify`.

The fixed outputs are a canonical scoped JSON view, static escaped
HTML, job/occurrence/package CSV tables and exact byte receipt.
Exact-identity exports also contain `private-blank-decisions.json`.
The HTML has restrictive content security policy, no scripts,
external resources, form submission, or live source-system access.
CSV cells contain only bounded counts, enumerated states and digests.
No proposal text, reason text, reason digests or original source
paths are included.

## Explicit human declaration

Do not edit any retained review-package file. Author a separate
canonical human decision JSON file using
`trace_lineage_decision.declaration(report, lineage_pin, scope,
scope_pin, template_pin, choices, arrival)`. The original exact
blank template is independently reproduced and verified at import.

The declaration format is
`openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-human-decision.v1`.
It binds lineage, scope and blank-template digests. Each job requires
`job_ordinal`, `lineage_job_row_sha256`, `decision`,
`package_ordinal` and `occurrence_row_sha256`. Preserve the exact
scope job order, and explicitly choose:

- `defer`: package ordinal and occurrence digest must be null.
  Deferral does not reject or retain any trace.
- `select_occurrence`: bind the exact current eligible occurrence
  using its package ordinal and occurrence row digest. Multiple
  eligible alternatives never receive an automatic default.

Specify `declared_arrival_job_ordinals` as a complete distinct
list of selected jobs in intended retained arrival order, omitting
every deferred job. The declaration must keep all nonauthorizing
flags false and explicitly identify its arrival-order meaning.
All-defer is valid; it produces no append selection.

## Import and verify

Run `decision-preview` with the original scope and review package
bindings (`--review-package`, `--review-package-sha256`,
`--max-review-bytes`), independent `--declaration`,
`--declaration-sha256` and `--max-decision-bytes`.
Export and verify via `decision-export` and `decision-verify`.

Import independently reproduces the source-bound lineage, scope,
review files, blank template and every explicit decision. The
result records selected, deferred and omitted job counts separately.
A changed portfolio, trace package, review history, scope or template
invalidates previously retained decisions rather than silently
reapplying them. The original review and coverage files are unchanged.

If at least one job is selected, the private decision package contains
`private-lineage-append-selection.json`, identical to the existing
ordinary lineage selector output. Use that exact file and digest with
the lineage operator's separate package-preview/export/verify steps.
If all jobs are deferred, no append selection is generated. Nothing
in the review or decision package automatically invokes append.

The result does not authenticate the reviewer or establish review
legitimacy, actual latest chronology, semantic relevance, question
resolution, gate clearance, execution authority or external
distribution permission. All source reads are sequential, not a
transactional snapshot. Keep the entire workflow private.
