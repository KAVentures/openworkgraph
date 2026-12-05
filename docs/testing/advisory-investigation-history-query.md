# Bounded investigation history queries

Use five explicit views: aggregate snapshot transitions, task snapshots,
task transitions, artifact transitions, and criterion transitions.
Queries may select original task IDs, proposal ordinals and slot IDs
where applicable, and separate evidence, acceptance and slot changes.
A transition window refers to the after snapshot; a task-snapshot window
refers to the snapshot itself. Unknown selectors and irrelevant filters
are refused.

Every page preserves the original population denominator, matching
population, returned rows and remaining rows. The cursor binds the
exact retained history digest, query digest and next matching offset.
Rows are never truncated to fit byte budgets. Aggregate/task views
do not expand nested slot bodies; artifact/criterion views preserve
exact categorical before/after values and retained references.

The projection is not a chronology or execution claim. A missing report
remains unobserved, and a declaration of acceptance is not approval.

Run the verified file-facing command:

    python -m evals.task_context_pilot_delivery_advisory_investigation_history_inspect --help

Provide original plan custody, history index and retained history report
paths and their independent pins. Preview with --confirm-local, optionally
--show-private-json. Export to a new private file using --expected-sha256
from the preview; verify recomputes the original history and page bytes.
Supply the exact next_cursor with unchanged query flags to continue.
