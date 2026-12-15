# Author a mixed context plan from explicit filters

Run:

    python -m evals.task_context_pilot_delivery_advisory_mixed_plan_author --help

Provide original descriptor, source, plan, batch, workbench, timeline
index and bundle flags with independently retained digests. Repeat
--kind for each desired view in order. Supported views are packet,
transition, round, original_item, snapshot_item, round_item,
compact_snapshot_item and compact_round_item.

Shared packet filters apply to all selected views. Item and original
exception flag filters apply to item views only. Snapshot windows do not
apply to static original_item queries. Selection applies to packet views;
outside_selection cannot be mixed with selected workbench item views.
Transition change applies only to transition. Comparison state applies
to snapshot and round item views, with not_declared only supported for
snapshot views. Irrelevant filter options are refused instead of being
silently ignored.

Use explicit per-page and aggregate budgets. Preview with --confirm-local
prints the canonical plan byte digest; --show-private-json displays the
actual projected mixed bundle receipt and exact total serialized bytes.
This is a deterministic dry run of the consuming packer, including
unemitted, partial and empty matching query populations.

Export to a new private --output file using --context-plan-sha256 from
the preview. Verify reproduces the exact plan. Supply that plan and
digest to the mixed context bundle command. Use verified resume authoring
for continuations rather than entering offsets by hand.

No pages are transmitted by plan authoring. Neither plan creation nor
the preview establishes provider token usage, receipt, semantic truth,
distribution authorization or permission to execute.
