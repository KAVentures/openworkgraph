# Reconcile mixed context continuation history

A mixed context chain verifies one to twelve explicitly ordered retained
mixed bundles against the same independently pinned original timeline.
The audit reads the exact canonical page files, verifies their logical
and raw-byte digests, and reconciles each query's page ranges.

Run:

    python -m evals.task_context_pilot_delivery_advisory_mixed_chain --help

Provide original descriptor, source, plan, batch, workbench, timeline
index and bundle flags and independent pins. For each stage specify:

    --stage PLAN_PATH PLAN_BYTES_PIN BUNDLE_PATH BUNDLE_PIN

Use preview-index with --confirm-local, then export-index with a new
private --output and the independently retained --index-sha256.
Use preview, export and verify with the chain index path and pin, as
in the packet-only chain workflow. The mixed index is a distinct format.

Every continuation must include exactly the incomplete original queries
in order, preserving the original query format, filters and per-page
budgets. Aggregate budgets may change. The audit checks both pagination
units and underlying categorical observation ranges against the actual
page bytes. In particular a compact group cursor is not an ungrouped
row cursor. Previously omitted prefixes remain explicitly omitted even
if all later rows have been emitted.

A valid partial chain may have unfinished or never-emitted queries.
No stage is accepted after every original query completes, and repeated
exact stage receipts are refused. The audit measures actual serialized
page and receipt byte totals, not model tokens, provider costs, semantic
equivalence, or successful execution.

A retained context receipt is not evidence that a provider or human
read the context. No source body is transmitted, no original action
is resolved, and no authority to deploy is established.
