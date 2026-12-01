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
