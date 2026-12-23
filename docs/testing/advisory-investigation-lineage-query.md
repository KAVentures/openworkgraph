# Bounded version-progress queries

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_lineage_query_operator --help

Provide exact retained lineage and version-specific evidence sources,
the retained lineage progress report and independent logical digest.
The operator independently reproduces all original sources.

Select version, task_occurrence, proposal_occurrence or task_summary.
Version and occurrence views can select explicit versions or only the
latest version. The task occurrence view additionally supports
--lineage-query-earlier-acceptance-uninherited-only, which identifies
currently planned tasks that were accepted in an earlier version but
have no current-version acceptance. Removed tasks are not treated as
pending current tasks.

Every page binds the original progress digest and exact query. The cursor
cannot be reused with changed filters, byte budgets or source reports.
Full population, matching population and remaining rows are separate.
No partial row is emitted. Results remain local and do not authorize
execution, external distribution or deployment.
