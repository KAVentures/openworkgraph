# Collate multiple private human decision worksheets

A single review population may have multiple retained, overlapping
declarations. This workflow collates them without automatically voting,
ranking, authenticating people, transferring decisions or declaring
semantic correctness. It retains differences between no supplied
decision, explicit deferral, exact occurrence agreement, same trace
across distinct package occurrences, different traces, and a mixture of
deferral and selection.

## Input index

Use the dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-collation`
with the same source-history, multi-package and independently current
portfolio bindings as the lineage review route.

Build a canonical worksheet index using
`trace_lineage_collation_operator.specification(lineage_pin, inputs)`.
Each tuple consists of the retained scope path and byte digest,
original review package path and digest, exact review maximum bytes,
human declaration path and byte digest. All inputs must bind the same
exact current lineage. A maximum of twelve distinct declarations is
accepted. The same scope or review directory may be reused only with
identical role, digest and maximum byte limit; different paths must
not overlap. Duplicate declaration digests are rejected, not counted
as independent support.

Run `status-preview` with `--worksheet-index` and
`--worksheet-index-sha256`. Use `--show-private-json` locally to
inspect exact declared alternatives. The source lineage, original
review packages, blank templates and human declarations are reproduced.
Retain the exact status using `status-export` and the recorded digest.
The report preserves the complete frozen job denominator and every
supplied decision's declaration ordinal and exact digest. Omission
from a declaration is not treated as deferral.

## Final explicit resolution

Even identical choices from every supplied declaration require a
new explicit resolution. All jobs having at least one supplied
decision must be resolved, in original job order. Jobs without
supplied decisions cannot be implicitly selected or deferred.
The final operator may defer or choose an exact currently eligible
occurrence explicitly selected in at least one supplied declaration.
A different but byte-identical trace in an undeclared package
occurrence cannot be substituted. A new alternative requires a
separate retained declaration before collation.

Prepare a canonical choices file with
`choices_value(collation_pin, choices, arrival)`.
Each tuple contains job ordinal, exact collation job-row digest,
resolution (`defer` or `select_declared_occurrence`), package ordinal
and exact occurrence digest. For deferral, both last fields must be
null. Explicitly supply the final selected arrival-order list; prior
declaration arrival orders are retained separately, never merged
automatically. Every selected job appears once, and current remaining
capacity bounds final selection.

Run `resolution-preview` with `--collation-sha256`,
`--choices`, and `--choices-sha256`. Retain the exact result with
`resolution-export` and the independently recorded digest.
No resolution is a business approval or permission to act.

## Export and verify

Run `package-preview` with the retained `--resolution`,
`--resolution-sha256` and `--max-package-bytes`. Export with
`package-export` to an exclusive private directory and the preview
digest, then reproduce all bytes using `package-verify`.
The package retains status, explicit resolution, result, byte receipt
and an ordinary lineage append selection only when at least one job
was explicitly selected. All-defer produces no append selection.
Use the separate authoritative lineage append workflow with the
ordinary selection file and digest. No append is invoked here.

The operator verifies shared source inputs and original review
packages again after collation. Reads are sequential, not a
transactional snapshot. Declarations may share an author, and their
ordering does not establish chronological priority. Agreement does
not establish independence, review legitimacy, source truth,
semantic relevance, actual latest review chronology, question
resolution, gate clearance, execution authority or external
distribution permission. Original files remain unchanged.
