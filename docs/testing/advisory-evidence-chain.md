# Reconcile a sequence of retained context bundles

A context chain records the cumulative categorical query coverage of
one to twelve explicitly ordered private context bundles. Each stage
is recomputed from its original independently pinned plan and the same
verified advisory timeline. No provider or external model is invoked.

Run:

    python -m evals.task_context_pilot_delivery_advisory_evidence_chain --help

Provide the original descriptor, source, plan, batch, workbench,
timeline index and timeline bundle flags with independently retained
digests. For each stage specify, in the intended order:

    --stage CONTEXT_PLAN CONTEXT_PLAN_PIN CONTEXT_BUNDLE CONTEXT_BUNDLE_PIN

Run `preview-index --confirm-local`, retain its digest, and run
`export-index` with a new `--output` file and `--index-sha256` set to the
digest. Then use `preview` with `--chain-index` and
`--chain-index-sha256`. Add `--show-private-json` to inspect coverage.
Use `export` with a new report path and the preview digest as
`--report-sha256`. Use `verify` to reproduce the exact report bytes.

After the first stage, each stage must contain exactly the incomplete
queries in original order, with the exact next cursor and unchanged
query filters and per-page budgets. Aggregate page and byte budgets
may differ. Dropped, repeated, changed, reordered or skipped query
ranges are refused, including stages after every original query has
completed. A partial chain is valid and retains explicit continuation
positions. If the first stage itself started from a cursor, the
omitted earlier rows remain excluded from cumulative coverage.

The report reconciles every page range, query coverage and exact
serialized page and receipt byte totals. It also reports the bytes of
the original verified categorical status reports. These are different
representations, not a comparison of semantically equivalent raw
evidence. The measurement does not establish model token savings,
provider costs, task success or output quality. Measure those separately
in the real matched external-AI pilot.

No prior receipt proves that an external recipient read the context.
No original action is resolved, no semantic conclusion is verified,
and no external distribution or deployment authorization is created.
