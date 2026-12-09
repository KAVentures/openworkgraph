# Verify a contiguous investigation plan lineage

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_plan_lineage_operator --help

Select mixed- or release-prefixed commands according to the original human
review. Supply two to twelve --lineage-plan entries, each containing the
original specification path, specification byte digest, report path and
report logical digest. Supply one --lineage-amendment entry between every
pair of adjacent versions, in the same declared order, with the original
declaration path/digest and amendment report path/digest.

The operator independently verifies the original human review once per
pass, reproduces all original plans and all adjacent amendment reports,
and repeats the full verification. Source paths and output paths must be
disjoint. The report retains every original proposal, every distinct task
ID, and the complete rectangular task-by-version occurrence population,
including absent tasks before first planning and after removal.

Task generations change on contract changes or reappearance after absence.
An unchanged task may still have changed predecessors. Every retained
version requires its own evidence declaration; no acceptance is transferred.
Repeated exact plan digests and case-only task renames are refused.
An exact byte-for-byte rollback to a prior plan is not a new version in
this contract; a distinct explicitly amended plan is required.

The report establishes only exact local declared lineage, not independent
chronology, historical completeness, approval or business outcomes.
