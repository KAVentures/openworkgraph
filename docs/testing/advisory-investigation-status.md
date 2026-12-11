# Bounded private investigation coordination status

The status projection accepts exact independently recomputed investigation
plan, optional evidence report and optional acceptance report. It provides
proposal, task and criterion views with exact filter and pagination counts.

A missing report is not an explicit empty evidence declaration. The task
view retains null evidence counts in the former case and explicit missing
observations in the latter. Local operation categories distinguish missing
evidence, unmet thresholds, predecessor blocks, pending acceptance, declined
evidence and retained local acceptance.

Queries use explicit original proposal/task selectors and a local operation
filter. Cursor digests bind the exact query and every retained source pin.
No private notes, original proposal prose, owner/reviewer labels or raw
artifact bytes are included. Local suggested operations are coordination
categories, not inferred permissions or automatically executable actions.
