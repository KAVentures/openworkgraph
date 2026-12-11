# Verify a retained cohort release history

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_cohort_release_operator --help

Use the original investigation plan flags, the frozen cohort specification
and independent digest, an explicit retention policy, and two to twelve
--release entries. Each entry has six fields: local label, declared ISO
date, retained cohort index path and pin, and retained cohort report
path and pin.

The operator independently verifies every retained release against the
original evidence and history. Identical matched outcome source tuples
are recomputed once per pass across all releases, then recomputed again
in a fresh pass. Index and report paths are separate per release;
repeated report content is allowed and counted as one distinct digest.

Use preview, export and verify to retain an exact release-history report.
The CLI accepts one original plan; the Python API supports multiple
explicit original plan bases. The report never establishes chronological
truth, actual execution, verified business impact or authority.
