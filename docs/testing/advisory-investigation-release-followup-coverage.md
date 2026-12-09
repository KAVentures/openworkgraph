# Reconcile selected release facts and follow-up investigation coverage

The denominator includes every explicitly selected fact in the original
minimized request, including facts never cited by a returned proposal.
Original fact, proposal and task populations are separate. One proposal
can reference several facts, and a task may investigate several proposals.
Relationship edges are not independent cases.

The projection verifies exact request, return, human decision and follow-up
plan correspondence. The filesystem-facing caller must independently
reproduce those original artifacts and optional task evidence and acceptance.

A fact with no referenced proposal differs from a fact with only declined,
pending or context-requesting proposals. An investigate-marked proposal
without planned tasks remains unplanned. A planned task with an absent
evidence report remains unobserved, distinct from an explicitly incomplete
evidence report. Acceptance is separately tracked.

The output preserves exact original selected row references and local
categorical task state, but no raw source artifact bodies, private review
notes or returned advice prose. It is still a private local report.
Local acceptance is not action resolution, authorized execution, verified
business outcome or causal impact.

## Local operator

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_release_followup_operator --help

Select plan-, evidence-, or acceptance-preview/export/verify. Each command
requires the appropriate original follow-up stage flags and an independently
retained report for that stage. The latest retained stage reproduces its
upstream sources; the operator reuses those verified source files rather
than separately reproducing each upstream stage again. All source report
bytes and original request bytes are rechecked after projection.
