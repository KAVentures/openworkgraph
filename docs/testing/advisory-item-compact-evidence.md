# Compact exact item evidence without erasing occurrences

A retained intake bundle may appear in several status snapshots.
Sending the same categorical comparison and original item identity
for every occurrence can repeat substantial context. The compact item
query groups only **the same original item and exact intake digest**,
not semantically similar advice or different provider returns.

Run:

    python -m evals.task_context_pilot_delivery_advisory_item_compact_query --help

Use the original item query flags for either `snapshot_item` or
`round_item`. The latter groups all explicitly retained rounds; the
former includes a distinct null group for snapshots with no declared
round and groups the latest declared comparison in other snapshots.
Original-item queries already emit each original item once and do
not require this compact format.

A group retains original action and packet digests, original flags,
the categorical comparison and every matching occurrence reference.
An occurrence contains its original snapshot and round ordinal,
status bundle/report pins, portfolio state, and retained round
count. Identical comparison counts with different intake pins are
never merged. A round can be removed and reappear or change its
ordinal without losing that observation.

The same original filters apply to each occurrence before it is
included. Each group reports its total original occurrence count
before filters; the page reports complete group and occurrence
denominators separately, including excluded, returned and remaining
populations. Group pagination uses a distinct cursor format and a
digest of the exact compact query. A group is emitted whole or not
at all; if the next group cannot fit, narrow the snapshot window or
increase the explicit byte budget.

Preview, export and verify use independent pins and explicit local
confirmation, just like original item pages. The compact format
has its own digest and cannot be passed as an original-item page.
The Python `expand` helper reconstructs the exact original categorical
row shape for each returned occurrence. Sort by snapshot, packet,
round ordinal and item to reproduce the ungrouped query order.

For source drilldown, use the original item query with the group's
exact packet/item selector and chosen occurrence snapshot. Inspect
the matching round ordinal and use the original item's page digest
and row number with the item locator. Do not treat a group as one
provider attempt or a shared review outcome.

The page measures serialized compact and expanded **row-array bytes**
for the emitted groups. It does not measure total prompt tokens,
provider cost, quality, latency or real customer ROI. Singleton groups
may be larger than their ungrouped rows. Keep original artifacts
available for independent drilldown. No provider is contacted, no
private source body is distributed, and no execution is authorized.
