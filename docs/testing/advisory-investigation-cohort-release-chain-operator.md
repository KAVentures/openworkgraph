# Verify a retained release context chain

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_cohort_release_chain_operator --help

The commands use the original release history source flags and one
to twelve repeated --stage entries with four fields: retained plan path,
plan byte digest, bundle directory, and bundle receipt digest.

Each stage is independently rebuilt from the same reproduced original
release history. The exact retained directory inventory and page bytes
must match. The chain report tracks cumulative coverage and preserves
original query ordinals. Completed queries cannot appear in subsequent
stages. The complete output is private and no source can be overwritten.

The audit establishes exact local custody and declared continuation only,
not external agent consumption, actual task execution, or permission.
