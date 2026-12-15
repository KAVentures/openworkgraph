# Incremental item evidence after a verified timeline extension

The incremental item query compares the exact old and new timeline
indexes and independently recomputes both original corpora. It requires
the entire original snapshot prefix to be retained unchanged. It then
emits item transitions only for the newly appended snapshots.

Run:

    python -m evals.task_context_pilot_delivery_advisory_item_incremental_query --help

Supply original descriptor, source, plan, batch and workbench flags
and their pins, plus --original-index, --original-bundle,
--extended-index, --extended-bundle and their independent SHA-256 pins.
The two timeline artifacts must be distinct and belong to the same
original workbench.

Use packet/item selectors and original exception flags as in the
original item query. The change filter may select all, changed,
unchanged, first_observed, reappeared, removed, moved, retained or
missing_both. Exact original round intake digests determine changes.
A repeated intake pin is not a new provider attempt. A reappearance
was declared earlier in the old or newly appended prefix, but absent
from the immediately preceding snapshot. A moved pin changes its
declared ordinal. A null latest comparison remains missingness.

Every row preserves both original snapshot references, categorical
comparison state and member counts for each relevant round, and
original action identity. Counts concern item-round observations, not
distinct provider requests. The page preserves denominators and
explicit continuation. Filters do not remove other change categories
from a matching row.

Preview with --confirm-local, optionally --show-private-json.
Continue with the exact next_cursor and unchanged filters and both
timeline pins. Export to a new private file using --page-sha256;
verify reproduces exact canonical bytes.

No historical completeness, real chronology, provider activity,
authorization or successful execution is inferred. This is a local
incremental categorical view, not a new external AI prompt or proof
of reduced model cost.
