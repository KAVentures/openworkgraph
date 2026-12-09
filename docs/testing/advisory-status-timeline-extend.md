# Extend an existing private status timeline

Use this operation to retain additional snapshots without editing an
earlier timeline index or directory. The old timeline bundle and every
underlying status snapshot must still be independently reproducible.

Provide the original descriptor, source, plan, batch and workbench flags.
Add `--timeline-index` and `--timeline-bundle`, each with the independently
retained SHA-256 pin. Each additional snapshot is specified explicitly:

    --append-snapshot ID PORTFOLIO_INDEX PORTFOLIO_PIN STATUS_INDEX STATUS_PIN BUNDLE BUNDLE_PIN

Repeat the flag in the intended order. The total population remains
bounded by the original timeline limit. No implicit discovery or
timestamp ordering is performed.

Select one local declaration gate explicitly:

- `--policy report_all_changes` permits extensions with retained-round
  truncations and replacements, and reports them without hiding them.
- `--policy require_round_prefix` refuses any new adjacent transition
  that truncates or replaces a previously retained round declaration.
  This gate covers only new transitions; old discontinuities remain
  visible and are not retroactively cleared.

Run `preview` with `--confirm-local`. Retain the printed extension
digest, then run `export` with a new `--output` path and
`--extension-sha256` set to that digest. The returned byte pin belongs
to the new index; use it with the original timeline command to produce
and verify a new timeline bundle. Run `verify` to reproduce the exact
authored index from the original verified timeline and new snapshots.

Snapshot headers, transition headers and per-packet observations from
the original timeline must match the prefix of the extended report.
The extension receipt separately reports newly observed, removed and
reappearing round pins, rather than treating those counts as provider
activity. The gate and all added artifacts are bound to the preview
digest; a stricter or looser gate cannot silently reuse the same pin.

This is local declaration custody, not an enterprise policy engine.
No independent chronology, historical completeness, provider delivery,
review identity, semantic approval, outcome success or execution
authorization is asserted. Keep all original artifacts and pins.
