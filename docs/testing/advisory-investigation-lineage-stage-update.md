# Apply a retained revision to current investigation lineage

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_lineage_stage_update_operator --help

Select mixed or release source, evidence-revision or acceptance-revision,
and preview/export/verify. Supply original lineage, exact version stages,
retained progress report, original revision patch and independently
retained revision bundle. Evidence revisions also require the original
replacement index.

The original complete lineage and progress are reproduced. The revision
must independently reproduce against the latest exact plan and its
current retained stage. The previous and updated progress reports retain
the same plan lineage and every earlier version's task/proposal
occurrences. Changed evidence drops the previous current acceptance
source; a new local acceptance is a separate acceptance revision.
Acceptance-only revisions require exactly unchanged evidence.

The update bundle contains an ordinary new progress report, categorical
transition report, complete updated private stage source roster, and
receipt. The roster references retained private paths and is not portable.
The complete updated roster is independently reproduced before export.

Previous progress and source files are never overwritten. The update
does not change original plan contracts, execute a task, approve a
deployment, or establish measurement truth or business outcomes.
