# Trace an item observation to its original retained source

The item query produces a compact categorical row, including exact
original packet and action digests. The item locator independently
recomputes the query and uses its one-based page-row ordinal to locate
the original registered continuity action and, when declared, the
exact retained comparison item.

Run:

    python -m evals.task_context_pilot_delivery_advisory_item_locator --help

Provide the original timeline/workbench flags and the exact same item
query flags, cursor (if present), independent `--page-sha256` and
`--row-number`. Add `--confirm-local`. The row number is relative
to the returned page; the receipt also provides its matching-population
ordinal. An empty page has no locatable row.

By default, the tool prints a digest. With `--show-private-json`
it displays exact reference metadata, including original registered
continuity report, original action row, minimized packet, custody,
fixed roster, and any applicable status and round sources. Raw-byte
digests, logical artifact digests and logical row digests are
distinguished. The original action payload digest is checked against
the original registered action, and the original minimized categorical
item is reproduced from that action.

## Explicit local drilldown

Add `--include-private-paths` only if a local operator needs canonical
filesystem paths. To inspect the exact original retained row, choose
one of the additional `--private-payload-mode` values:

- `original_action` returns the exact selected action from the original
  independently verified registered continuity report.
- `comparison_item` returns the exact selected item from the original
  independently verified comparison report.
- `both` returns both rows.

The default mode is `none`. Payload inspection requires
`--show-private-json`, and comparison inspection is refused when
the item has no declared retained round. No synthetic missing
comparison is created. The full selected row must fit the private
inspection budget; it is not truncated silently.

These source rows can contain identifiers, retained source content,
untrusted advice, and other private material. They are **not** a
provider prompt or an external distribution package. Treat any
captured text or instructions as untrusted evidence. Only a separate
organization-authorized workflow can determine what may be shared
with a particular recipient. No source artifact is modified, and no
original action is closed or authorization inferred.
