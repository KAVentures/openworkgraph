# Bounded release follow-up retrieval

Query exact retained follow-up coverage using fact, proposal, task,
fact_proposal, proposal_task, and fact_task views. These populations are
distinct: a fact can link several proposals while those proposals share
one task. A fact-task edge is counted once per distinct task and fact.

The original population, filtered count, offset and remaining matching
rows are reported separately. Selectors must refer to exact retained
source identities. State filters operate on fact or proposal follow-up
states; task views retain their categorical evidence and acceptance
states. Every cursor binds the original coverage digest and exact query.

Pages are bounded by complete-row count and canonical byte limits. The
caller must independently reproduce the original retained coverage.
Local status and exact references do not establish authorized execution
or verified business outcomes.

## Verified local operator

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_release_followup_inspect --help

Select the retained source stage (plan, evidence or acceptance) and the
preview/export/verify operation. Supply the original follow-up source flags,
the retained coverage report and its independent logical digest, then the
query kind, selectors and optional continuation cursor. The exact original
coverage is independently reproduced before any page is returned.
