# Explicit coordinator selection for further review

The candidate intake directory is not automatically adopted. It contains a
new candidate review and references the original verified local note files.
The coordinator decision command requires the retained candidate directory,
independent package digest, original follow-up and base review, original
selection and return index. Every source is reproduced before use.

```sh
python -m evals.advisory_investigation customer-pilot-followup-intake-decision --help
```

Use context with the original coordinator arguments, return index and
candidate inspection date, candidate root and candidate package digest.
The optional intake history requires all three arguments: history-index,
history-index-sha256 and intake-history-sha256. The chosen candidate must
be the exact final checkpoint of that independently reproduced history.
Without a history, the context explicitly declares that absence.

The private JSON context shows every applicable concern that must be
acknowledged by the coordinator. These include missing selected returns,
pending items, disputes, information requests, overdue reviews, retained
historical adverse/withdrawn declarations, declared date reversals and
original criterion failures or unresolved criteria. Acknowledgment is not
clearance and does not change any original criterion.

Use declaration-preview and declaration-export with the original context
arguments, explicit decision ID, coordinator label, date, one action,
private reason path and its byte digest, and one --acknowledge for every
applicable concern. No default acknowledgment is inferred. The private
reason must be nonempty UTF-8 bytes and is not included in the exported
report. Retain the canonical declaration digest independently.

Available actions:

- select_candidate_for_further_review
- retain_original_for_further_review
- defer_selection

These select an existing review artifact for further local inspection,
not deployment, original gate resolution or an authorization to act.
Even a selected incomplete candidate must retain all missing and adverse
declarations and exact original inventory. No source file is modified.

Preview, export or verify the decision with the original context arguments,
the exact decision declaration and reason path. The output directory has a
decision report and exact receipt; when a review source is selected it also
has a private selected-review-source descriptor. The descriptor contains
absolute local paths to the already retained declaration and note index,
their independent byte digests, original review digest and declared
inspection date. It is not a portable sharing packet or an access token.

The original review operator can reproduce that selected source using
the same frozen follow-up, explicit descriptor fields and independent
review digest. Nothing automatically changes the active review or invokes
a subsequent operation. No reviewer or coordinator identity, reason truth,
authenticated chronology, complete history, original gate clearance,
business outcome, execution authority or external distribution is established.
