# Operator advisory portfolio

Use the portfolio after preparing an independently pinned packet plan.
It accounts for every original continuity action, including those outside
the plan, and distinguishes explicitly unexported packets, exported-only
packets, pending human reviews and declared human reviews.

Run the new module's prepare-index command with the original descriptor
paths and pins, registered continuity source and pin, and packet plan and
pin. Supply --output NEW_INDEX_JSON and --confirm-local. The initial
declaration marks every planned packet not_exported_declared. This is a
declaration, not an automatic check for missing packets.

For an exported packet, set state to exported and give the private packet_dir.
For a registered review, set state to review_registered and supply packet_dir,
review_descriptor and review_descriptor_sha256. Each must match the exact
planned packet, not just its minimized bytes. Optionally add revision_chain
with initial_declaration, initial_declaration_sha256, index, index_sha256,
bundle and bundle_sha256. The chain must end at the exact current declaration
used for the registered review. Missing chain information is unknown, not
zero withdrawals.

Retain the canonical index byte SHA-256 independently. Use:

```sh
python -m evals.task_context_pilot_delivery_advisory_portfolio preview \
  --descriptor FIRST --descriptor-sha256 FIRST_PIN \
  --descriptor SECOND --descriptor-sha256 SECOND_PIN \
  --source REGISTERED_BUNDLE --source-sha256 SOURCE_PIN \
  --plan PLAN --plan-sha256 PLAN_PIN \
  --index INDEX --index-sha256 INDEX_PIN --confirm-local
```

Replace preview with export or verify and add --bundle NEW_PRIVATE_DIRECTORY
and --bundle-sha256 PREVIEW_PIN. The private HTML includes every original
action and retained withdrawal count where independently verified. It
does not include identities, source text, notes or local paths.

The report establishes only consistency of retained declared artifacts.
It is not proof of actual provider delivery, representative selection,
historical completeness, semantic quality or authority. No original action
is closed, no provider is contacted, and no deployment is authorized.
