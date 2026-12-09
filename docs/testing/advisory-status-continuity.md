# Compare private advisory workbench snapshots

Use the status command to retain two independently pinned snapshots of
the **same original workbench**. Retain the original portfolio indexes,
status declarations, exact round artifacts, original evidence and bundle
digests separately. Do not edit the earlier indexes in place.

Run:

    python -m evals.task_context_pilot_delivery_advisory_status_continuity --help

Supply the same descriptor, source, plan, batch and workbench flags as the
status command. Supply separate `--before-portfolio-index`,
`--before-status-index`, `--before-bundle` and corresponding SHA-256
flags, plus the analogous `--after-*` flags. Add `--confirm-local`.
By default only the comparison digest is printed. The explicit
`--show-private-json` flag prints the full categorical comparison;
do not send it to an external provider.

Both snapshots are recomputed from original retained evidence, their
report bytes checked against verified receipts, and both recomputed
again before returning. Different original scope is refused. No
artifacts are written or modified by the comparison itself.

The result distinguishes unchanged, appended, truncated, replaced and
not-selected round declarations. It reports the retained common prefix,
round pins present only in one snapshot, signed changes in categorical
counts, changes in portfolio and chain states, and suggested local
operation categories. Missing member observations stay null rather than
being treated as zero. Reordered or replaced rounds are not considered
append-only, even if the same pins remain present.

The caller supplies the order. The result is not proof of chronology,
historical completeness, identity, policy compliance, failure, actual
delivery, approved advice or successful execution. A digest is not a
signature and these repeated reads do not constitute an atomic filesystem
snapshot. No original actions are closed by this report.
