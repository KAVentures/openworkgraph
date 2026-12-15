# Reconcile explicitly retained investigation transitions

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_lineage_ledger_operator --help

Create a private canonical index using index(initial_scope, initial_pin,
rows). Each revision_entry binds the exact intent path and independent
digest, its explicit evidence/acceptance kind, retained session root,
preflight digest and independent complete receipt digest. Each
extension_entry binds the new original plan and adjacent amendment
sources, retained extension root and independent complete receipt digest.

The ordered index starts from one exact retained scope. It cannot
discover sessions, accept a fork or a repeated receipt, skip an
incompatible intermediate scope, or infer missing transitions. The
operator reproduces every transition against the previous exact scope,
then independently reproduces the adopted scope and its current status.
It performs two complete passes to check changes across retained
transitions. The maximum is 64 transitions; start another explicitly
bounded ledger from a retained scope when needed.

Preview requires the index path, its independently retained byte
digest, and explicit local confirmation. Export and verify additionally
require the report path and independent logical report digest. No
original source is modified or deleted. Ledger reports omit original
private paths, raw artifact content and review notes.

The report separates acceptance gain/loss occurrences within one exact
plan from earlier-version acceptance at a plan extension. A new plan
does not withdraw historical acceptance, nor inherit it. Repeated gains
or losses are occurrences, not distinct accepted tasks. The report
does not prove chronological timestamps, historical completeness,
identity, measurement truth, execution or deployment.

An exact progress digest can recur after a legitimate withdrawal and
re-acceptance. A distinct scope and receipt linked to the immediately
preceding scope are still required. The report records the first earlier
occurrence (zero denotes the baseline) rather than rejecting recurrence
as a replay.

## Bounded retrieval

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_lineage_ledger_query_operator --help

Select compact_transition or transition, optional exact transition kinds,
current version ordinals, and acceptance-change filter. Whole rows are
returned within a configured row and byte budget. Continuation cursors
bind the exact ledger digest and exact query. The full denominator and
matching denominator remain separate. Compact rows omit the full
snapshot counts and summary/lineage digests, but retain exact scope,
progress, receipt, plan, evidence and acceptance identifiers.

Read-pinned is a fast read-only operation over the exact retained report
and an independently supplied logical digest. It does not reopen the
original source chain. The result explicitly marks this limitation.
Preview/export/verify independently reproduce the complete source chain
from the exact ledger index and retain a distinct source-reproduced
result digest. A fast-read digest cannot be used to export a
source-reproduced result. Pages remain private and do not authorize
external distribution or execution. The page byte budget applies to the
page; its small verification envelope is separately bounded.
