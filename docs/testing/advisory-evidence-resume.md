# Resume incomplete context queries without hand-editing a plan

After retaining a bounded context bundle, use this command to derive
a new private plan containing only queries that did not complete from
their declared starting positions.

Run:

    python -m evals.task_context_pilot_delivery_advisory_evidence_resume --help

Supply the original source, plan, batch, workbench, timeline index,
timeline bundle and context plan flags and independently retained pins.
Also supply the previously exported `--context-bundle` and its
`--context-bundle-sha256`, plus explicit new `--max-pages` and
`--max-total-bytes` limits.

The command recomputes the original context bundle against its original
verified timeline and exact plan; it refuses changed, missing or extra
files. For each incomplete query it derives the exact next cursor,
preserving the original filters and per-page budget. An unemitted query
starts at its original cursor (including null); a partial query starts
after the last emitted row. Completed queries are not silently repeated.
If all queries were complete from their declared starts, there is no
continuation plan to author and the operation refuses.

Run `preview --confirm-local` and retain the resume digest. Optionally
use `--show-private-json` for the query-number mapping and coverage.
Use `export` with a new `--output` path and the preview digest as
`--resume-sha256`. The output is the exact new plan byte digest; give
the new plan and that pin to the original context bundle command.
Use `verify` to reproduce the new plan without changing either plan or
the earlier bundle.

No context receipt proves a recipient read or used it, and query
completion is not historical completeness. No provider is contacted,
no evidence is transmitted, and no deployment authority is created.
