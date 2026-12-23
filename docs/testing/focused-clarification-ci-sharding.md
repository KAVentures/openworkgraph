# Focused clarification CI sharding

The growing clarification suite hit its 60-minute runner timeout
without reporting a test failure. The focused draft job now runs
four deterministic partitions with fail-fast disabled, rather than
dropping tests or increasing the single-runner timeout.

The opt-in pytest plugin in `scripts/pytest_shard.py` partitions the
complete collected node ID set by sorted SHA-256 rank and round-robin
assignment. The same collection and shard count yield disjoint balanced
sets independent of discovery order. Tests keep their original order
within each shard. Every shard logs the complete collection digest;
compare those digests if collection differs between runners.
This does not guarantee equal wall-clock durations, and a single
very slow test can still exceed the job timeout. It assumes identical
collection inputs and pytest selection across the matrix.

Reproduce shard 0 locally:

```sh
python -m pytest -q -p scripts.pytest_shard \
  --owg-shard-count=4 --owg-shard-index=0 \
  tests/test_advisory_append_handoff_comparison.py \
  tests/test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_review_operator.py \
  tests/test_focused_test_sharding.py
```

Use indices 0 through 3 to cover the full suite. Without the opt-in
flags the plugin does not change collection. Partial configuration,
duplicate collected node IDs and empty partitions fail closed.
Full ready-for-review workflows remain independently required.
