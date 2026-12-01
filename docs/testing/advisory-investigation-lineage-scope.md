# Reuse one private source manifest for investigation operations

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_lineage_scope_operator --help

The scope is a canonical private JSON file with an independent logical
digest. It contains only the original source-only argument vector,
lineage/progress report paths and independent pins, and the explicit
version-stage roster. It is not a shell command or executable workflow.

Create the initial scope with preview-create and export-create. Supply a
canonical JSON array containing the original lineage source-only flags
accepted by the lineage operator (not output or operation flags), an
exact stage roster and its byte digest, and original lineage and progress
reports with independent logical digests. The stage roster format is:

    {
      "format": "openworkgraph.delivery-advisory-investigation-lineage-stage-sources.v1",
      "plan_lineage_sha256": "...",
      "lineage_progress_sha256": "...",
      "stages": [ ... ]
    }

Every version must have an explicit entry using stage_source from the
version progress operator. Unobserved evidence/acceptance is null. Use
canonical absolute paths. The original source-arguments JSON array and
stage-roster JSON require independent byte digests.

After creation, supply only --scope and --scope-sha256 plus the explicit
local confirmation and operation-specific arguments. Inspect summarizes
the current version. Worklist and query use the existing deterministic
projections. Revision-base supplies current evidence or acceptance edit
preconditions. Preview/export/verify-revision retain ordinary revised
evidence/acceptance bundles. Preview/export/verify-update apply the
retained revision to the latest version. Preview-adopt and export-adopt
verify the complete retained update and create a new distinct source
manifest for the updated progress.

All operations independently reproduce exact source custody. The source
parser cannot invoke arbitrary commands or accept output options inside
the manifest. The old manifest and old progress remain unchanged. No
external provider is called and no business action is executed.
