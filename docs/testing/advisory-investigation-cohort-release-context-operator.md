# Retain bounded release context and continuation plans

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_cohort_release_context_operator --help

The commands take the exact original release-history custody and independent
report digest, plus a canonical private context plan and its byte digest.
Preview produces the context receipt digest. Export uses a new private
directory, writes exact page files and their receipt, and verifies the
complete file inventory. Verify reproduces the original history and pages.

For an incomplete context, preview-resume, export-resume, and verify-resume
take the exact previous bundle directory and receipt digest, with explicit
new page and byte budgets. Continuation requires exact original history,
plan and all saved page bytes; a free-standing receipt is insufficient.

The continuation plan omits completed queries and retains the cursor of
each incomplete query. A zero-page bundle makes no progress; a larger
budget or a deliberately new query scope is necessary. A continuation
receipt does not verify that any external agent consumed earlier pages.

No files are sent to a provider. All context is local and private, and
outputs must remain separate from every original retained source.
