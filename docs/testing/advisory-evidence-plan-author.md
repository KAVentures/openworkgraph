# Author a first-page context plan without editing JSON

Run:

    python -m evals.task_context_pilot_delivery_advisory_evidence_plan_author --help

Provide the original descriptor, source, plan, batch, workbench,
timeline index and timeline bundle flags with their independent pins.
Repeat `--kind packet|transition|round` in the desired order. Shared
filters and per-page budgets are the same as the evidence query
command. The optional `--transition-change` filter only applies to
transition queries. Set the aggregate `--max-pages` and
`--max-total-bytes` limits explicitly as needed.

Run `preview --confirm-local` for the canonical plan byte digest.
Add `--show-private-json` to see the projected bundle receipt and
coverage under the chosen limits, including any query that cannot
be emitted. Use `export` with a new private `--output` file and
the preview digest as `--context-plan-sha256`. Use `verify` to
reproduce the exact same plan bytes.

Give that file and byte digest to the evidence bundle command.
The plan author does not emit pages or start provider requests.
To derive a continuation from previously retained pages, use the
separate verified resume command rather than entering a cursor by hand.
No local plan establishes historical completeness or authorization.
