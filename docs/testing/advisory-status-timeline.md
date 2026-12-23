# Private advisory status timeline

Compare two to twelve explicitly retained, independently pinned status
bundles for one original workbench. This complements the two-snapshot
comparison: every adjacent transition remains visible, including
intermediate truncation, replacement and reappearance of earlier pins.

Use the same original descriptor, source, plan, prepared batch and
workbench flags as the status command. For each snapshot, provide:

    --snapshot ID PORTFOLIO_INDEX PORTFOLIO_PIN STATUS_INDEX STATUS_PIN BUNDLE BUNDLE_PIN

Use canonical absolute paths and retain all source artifacts. A portfolio
index can be reused across snapshots only with the same exact byte pin.
Status bundle paths and digests must be distinct. Snapshot identifiers
are local labels; they are not exported in the categorical report.

Run the module's `preview-index`, then `export-index` using the
independently retained preview digest as `--index-sha256` and an unused
`--index` path. `verify-index` independently reconstructs its exact bytes.

Run `preview` with that index and pin, then `export` with a new private
`--bundle` directory and the retained preview digest as
`--bundle-sha256`. `verify` recomputes each original status and the complete
timeline report. Every operation requires `--confirm-local`.

Reports distinguish adjacent and endpoint changes. Counts of removed,
reappearing and newly observed intake pins are observations of retained
declarations, not model invocation counts. Missing observations stay
missing. A reappearing pin does not imply a new delivery or retry.
An unchanged endpoint does not imply an uninterrupted intervening
history. The report includes all planned packets, even those outside the
workbench selection.

All artifacts are private. The HTML has no scripts or external requests.
The caller supplies ordering, which is not independently authenticated.
Independent digests are not signatures. Repeated reads are not atomic.
No provider activity, semantic truth, policy approval, historical
completeness, successful outcome or authorization is established.
