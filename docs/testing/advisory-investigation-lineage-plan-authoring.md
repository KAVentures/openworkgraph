# Author a new investigation plan from explicit task-contract edits

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_lineage_plan_author_operator --help

Use preview-base with an independently pinned private scope to obtain
the current complete task contracts, exact task digest preconditions and
previous specification digest. The output includes private task text.
It is not an external AI distribution packet.

Create a canonical intent with format
openworkgraph.delivery-advisory-investigation-plan-amendment-intent.v1,
scope_sha256, previous_plan_sha256, previous_specification_sha256,
reviewer_label, declared_amendment_date, policy, private_overall_reason
and task_edits. Every edit contains operation (add, replace, remove),
task_id, previous_task_sha256 (null for additions), task (full original
task-contract shape for addition or replacement, null for removal), and
private_reason. The strict policy allows additions only. The explicit
amendment policy permits replacements and removals. All reasons must
be nonempty and explicit; the tool never generates a task or reason.

Preview verifies the original scope and original human review, compiles
the complete prospective specification, validates the real original
planning constraints, then produces the exact ordinary plan and
amendment reports. Declared amendment dates cannot move backwards.
Repeated historical plan digests are not accepted as new versions.

Export with the independently retained preview digest to a new private
absolute directory. Verify reproduces its exact contents. Use
extension_sources(root, verified_receipt) to construct ordinary plan
and amendment source arguments for the separate scope extension
operator. Alternatively pass the four ordinary source files and their
byte or logical pins from the authoring receipt.

Authoring is distinct from adoption; it neither changes the current
scope nor carries evidence or acceptance into the proposed plan.
No reviewer is authenticated, no business task is executed, no external
distribution is authorized, and no deployment is approved.
