# Verify retained cohort release revisions

The revision operator requires a frozen cohort specification and two
explicit retained index/report tuples, each with independent digests.
It reproduces every retained source outcome from its original history,
investigation and protocol custody before comparing the releases.

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_cohort_revision_operator --help

Preview, export and verify use the original investigation history plan
flags, --cohort-spec and its digest, previous/current index and report
paths and independent pins, and an explicit --policy choice.

Use report_all_changes to preserve every replacement, loss and newly
retained outcome. Use require_exact_retention to reject replacement or
loss of any previously retained outcome report. The denominator never
changes. Missing cases remain explicit.

The CLI supports a single original plan. The Python API accepts an
explicit plan-pin-to-original-base mapping for the union of retained
release sources. Each release has its own index and report path. Shared
original source files may recur only at the same role and digest. A
cache reuses identical source tuples within a single pass; a second
verification pass begins with a fresh cache. Output paths are checked
against the source custody of both releases.

No revision comparison establishes chronology, execution, deployment
approval, causal effects or ROI.
