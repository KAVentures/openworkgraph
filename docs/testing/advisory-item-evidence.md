# Bounded original-item and comparison evidence

The packet and round summary views report categorical populations.
They cannot show which original action has retained failure flags or
disagreement between returned categorical suggestions. The item query
adds a bounded view derived from the exact original minimized packets,
private custody mappings and verified retained comparison reports.

Use the original timeline and workbench flags:

    python -m evals.task_context_pilot_delivery_advisory_item_query --help

Select one of three query kinds.

- `original_item`: one row per selected original action, including
  original categorical observations, exception flags, allowed review
  steps and an exact packet/action provenance reference. No intake
  or snapshot filters are applied to this kind.
- `snapshot_item`: one row per selected original action per retained
  snapshot, using only the latest explicitly declared round in that
  snapshot. If there is no declared round, the comparison, member
  counts and round references are null, not zero returns.
- `round_item`: one row per selected original action per explicitly
  retained round observation per snapshot. Repeated observations of
  a single pinned intake bundle remain visible; they are not distinct
  model invocations. The normalized underlying comparison is reused
  by digest after verifying the original timeline.

Use repeated `--packet-number` or `--item PACKET:ITEM` selectors
to restrict the original selected workbench. A selector outside the
original workbench is refused, rather than silently treated as
missing evidence. `--require-flag` accepts exact original exception
flags; `--flag-match all|any` controls multiple flags. Snapshot and
round kinds support `--first-snapshot` and `--last-snapshot`.
Use `--comparison-state` to select an exact original categorical
comparison state, or `not_declared` for snapshot-item missingness.

Page budgets count exact canonical serialized JSON bytes. The entire
declared matching population is counted, but only the requested
bounded row window is materialized for pagination. The coverage
reports original action count, planned actions, selected workbench
actions, outside-workbench planned actions, and outside-plan actions
separately. These denominators concern original scope, not customer
representativeness or complete real-world history.

Preview with `--confirm-local`; add `--show-private-json` to inspect
the rows and continuation. Continue with the exact `next_cursor`
and unchanged source pins and query filters. Export with a new
private `--output` path and the independent preview digest as
`--page-sha256`. Verify reproduces the exact page bytes.

Original packet and custody digests, original action payload digests,
status bundle/report digests and comparison bundle/report digests
provide exact references for local investigation. The item output
does not include response rationale, uncertainty prose, reviewer
identities, notes, original raw action payloads or local paths.

A retained failure flag is a categorical source observation, not a
risk score or execution instruction. Advice disagreement and agreement
are not truth judgments. A missing declaration is not a provider
failure. Exact hashes do not anonymize the data or authorize external
distribution. The original verified custody remains private.
