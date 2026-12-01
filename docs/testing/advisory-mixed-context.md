# Bounded mixed packet and item context

Use the mixed context bundle when an operator needs original packet
status, detailed exception items, and deduplicated retained item
comparisons together. This keeps the original query/page formats,
exact source pins and explicit coverage in a single private operation.

Prepare a canonical plan using the helpers:

    from evals import task_context_pilot_delivery_advisory_evidence_projection as packet
    from evals import task_context_pilot_delivery_advisory_item_projection as item
    from evals import task_context_pilot_delivery_advisory_item_compact_projection as compact
    from evals import task_context_pilot_delivery_advisory_mixed_context_projection as mixed
    from evals import task_context_collector as collector

    value = mixed.plan([
        mixed.entry(packet.query('transition', change='changed', max_rows=5)),
        mixed.entry(item.query('original_item', max_rows=5)),
        mixed.entry(compact.query(item.query('round_item', max_rows=5))),
    ], max_pages=12, max_total_bytes=65536)
    raw = packet.canonical(value)
    collector.save('/private/mixed-plan.json', raw)
    print(collector.sha(raw))

Retain the printed byte digest separately. Run:

    python -m evals.task_context_pilot_delivery_advisory_mixed_context --help

Provide original descriptor, source, plan, batch, workbench, timeline
index and timeline bundle flags with independently retained pins, plus
`--context-plan` and `--context-plan-sha256`. Use `preview --confirm-local`
for the bundle digest. Add `--show-private-json` for the receipt.
Use `export` with a new private `--output` directory and the preview digest
as `--expected-sha256`. Use `verify` to reproduce every retained file.

A mixed plan can contain packet/transition/round queries, original-item
and snapshot/round-item queries, and compact snapshot/round-item queries.
Every page keeps its own original schema and digest. Whole pages are
packed in round-robin order under the aggregate page and byte limits.
The byte budget includes the full mixed receipt. A query that receives
no page remains explicitly visible.

The receipt distinguishes pagination units and underlying categorical
rows. For compact item queries, a unit is a group and its underlying
rows are the original matching occurrences. For noncompact queries,
a unit is one row. Earlier omitted prefixes, excluded populations,
emitted and remaining counts are separate for each query. Do not sum
these across queries as distinct events or provider attempts.

To continue, supply the original flags plus `--previous-bundle` and
`--previous-bundle-sha256`, and explicit new `--max-pages` and
`--max-total-bytes`. Use `preview-resume` for the independent resume
digest, then `export-resume` with a new plan path and that digest as
`--expected-sha256`. The output is the new plan byte digest; use the
new plan with the normal mixed bundle command. `verify-resume`
reproduces the plan. Completed queries are not repeated. The previous
bundle and every original page must independently verify.

The mixed format is intentionally separate from the earlier
packet-only context-chain format. Its receipt does not prove that
a model received, read or used any page. No semantic correctness,
historical completeness, real provider activity, distribution
authority, or permission to execute is established.
