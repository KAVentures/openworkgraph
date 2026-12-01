# Bounded multi-query private context bundles

A context bundle packs complete categorical evidence pages from one
independently verified timeline. It does not start a provider request,
create an agent runtime, publish evidence or authorize deployment.

Prepare a canonical JSON plan using the Python helpers:

    from evals import task_context_pilot_delivery_advisory_evidence_projection as query
    from evals import task_context_pilot_delivery_advisory_evidence_bundle_projection as pack
    from evals import task_context_collector as collector

    value = pack.plan([
        pack.entry(query.query('packet', max_rows=5)),
        pack.entry(query.query('transition', change='changed', max_rows=5)),
        pack.entry(query.query('round', max_rows=5)),
    ], max_pages=12, max_total_bytes=65536)
    raw = query.canonical(value)
    # Choose a new file under an existing private local directory.
    collector.save('/private/context-plan.json', raw)
    print(collector.sha(raw))

Retain the printed plan byte digest separately. The plan supports one
to eight distinct queries, up to 48 pages and 8192–524288 aggregate bytes.
The aggregate budget counts all page files and the complete receipt.
The deterministic packer attempts whole pages in round-robin query order.
A query can remain unemitted or partially covered if the budget is small;
the receipt never silently removes it. No partial observation is emitted.

Run:

    python -m evals.task_context_pilot_delivery_advisory_evidence_bundle --help

Provide the original source, plan, batch, workbench, timeline index and
timeline bundle flags and independent pins, plus the private
`--context-plan` and `--context-plan-sha256`. Use `preview --confirm-local`
to obtain the bundle digest. An explicit `--show-private-json` displays
the full coverage receipt. Use `export` with a new `--output` directory and
the preview digest as `--bundle-sha256`. Use `verify` to reproduce every
byte, including all page digests and query coverage.

Each query entry explicitly reports matching, excluded, returned,
remaining and earlier rows omitted by a declared start cursor. To
resume, author a new plan with the exact same query and the
`resume_cursor` in the previous receipt. A null cursor paired with
`not_emitted` means repeat the original start, not that the query was
completed. A completed-from-cursor query is not represented as full
population coverage. Query populations can overlap; do not aggregate
them as distinct events or provider attempts.

All page and receipt files remain private. Canonical page and bundle
digests establish reproducibility from retained source data, not
identity, completeness of real-world history, external distribution
permission or execution authority.
