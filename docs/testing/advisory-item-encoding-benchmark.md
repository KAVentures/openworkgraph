# Compare flat and compact categorical item serialization

This local deterministic experiment uses the same verified timeline,
exact item filters and per-page budgets for flat and compact item
retrieval. It measures serialized bytes, not actual external model
tokens, latency, quality, cost or customer ROI.

Run:

    python -m evals.task_context_pilot_delivery_advisory_item_encoding_audit --help

Provide original source, plan, batch, workbench, timeline index and
timeline bundle flags with independently retained pins. Select
snapshot_item or round_item. The original filter flags are shared.
Both arms start at their original first page; a starting cursor is
refused. Choose max-pages-per-arm and max-total-bytes-per-arm as
explicit matched aggregate limits in addition to the page budgets.

Each arm enumerates complete pages until it completes or reaches a
page or aggregate byte limit. Compact pages are expanded back into
the original normalized occurrence rows. The comparison uses exact
occurrence identity and canonical row digests, independently of
pagination order. Duplicate identities are rejected.

The report distinguishes exact overlap and row digest mismatches from
rows emitted only by one partial scan. A complete categorical equality
claim requires both arms to complete and reproduce the same normalized
rows. A complete-population byte difference is null if either arm
is incomplete. Singleton groups and receipt overhead can make a
compact representation larger; the experiment retains that result.

Preview with --confirm-local, optionally --show-private-json.
Export a new private report with --report-sha256 set to the independent
preview digest. Verify reproduces the exact report bytes.

Only the already retained categorical projection is compared.
This does not establish semantic equivalence to unrestricted raw
evidence or successful external AI outcomes. Actual model tokens,
cost, quality, human intervention and safety must be measured in
a separately controlled real pilot.
