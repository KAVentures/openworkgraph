# Explicitly review and compare retained worklist advice

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_worklist_advice_review_operator --help

The original scope, exchange root, exact raw response and retained return
report must all be available with independent digests. The review
command reproduces them rather than accepting a report digest alone.

Preview-template creates one pending row per original advisory disposition,
bound to the exact task digest, opaque reference, and returned advice
digest. Export-template writes the canonical declaration to an exclusive
private file. Edit a separate copy to declare inspect_locally,
seek_additional_context, dismiss, or leave pending. A nonpending
declaration requires an ISO calendar date and explicit private note.
Keep all rows in their original order. This is human triage of untrusted
advice, not acceptance of evidence or a task execution instruction.

Preview, export and verify reproduce the original exchange and declared
review. The report retains exact correspondence and categorical review
states without duplicating private notes or untrusted advice prose.

The freshness commands also require an independently retained human
review report, and a separately supplied comparison scope and digest.
They distinguish the exact original scope, the same worklist with
distinct scope custody, a changed current worklist, an unchanged task
contract in another plan, changed task contracts, and removed tasks.
Every distinct scope requires fresh human review; no prior decision
transfers. The operator does not infer that the supplied comparison
scope is chronologically newer or that its history is complete.

All operations are private and nonauthorizing. No original file is
modified, no AI suggestion is executed, no evidence is declared true,
and no deployment or distribution is approved.
