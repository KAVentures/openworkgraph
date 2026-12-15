# Follow-up planning from verified cross-plan coverage

A campaign identifies exact coverage gaps across multiple distinct retained
portfolios. The follow-up command uses explicit categorical filters or
explicit original ordinals to prepare another standard packet plan. It
recomputes the campaign from its original sources and verifies all retained
campaign bytes before selecting anything.

Use the original registered continuity source descriptor paths and pins,
source bundle and pin, campaign index and byte digest, and campaign bundle
and independent digest. Choose --all-matches with at least one explicit
filter, or repeat --ordinal in the desired original selection order.

```sh
python -m evals.task_context_pilot_delivery_advisory_followup preview \
  --descriptor FIRST --descriptor-sha256 FIRST_PIN \
  --descriptor SECOND --descriptor-sha256 SECOND_PIN \
  --source REGISTERED_BUNDLE --source-sha256 SOURCE_PIN \
  --campaign-index CAMPAIGN_INDEX --campaign-index-sha256 INDEX_PIN \
  --campaign CAMPAIGN_BUNDLE --campaign-sha256 CAMPAIGN_PIN \
  --all-matches --coverage registered_pending_only \
  --coverage outside_all_plans --confirm-local
```

Repeated coverage, disposition and history filters match alternatives
within a category; different categories combine with AND. Repeated
--require-flags must all be known true. Unknown historical flags do not
match. Explicit ordinals must satisfy every declared filter. Without a
filter, explicitly supplied ordinals are the only selection constraint;
all other original actions are matching but deferred. No priority is
inferred. The --max-items, --max-packet-bytes and --max-packets limits use
the standard packet planner and refuse an over-capacity selection rather
than truncating it.

Retain the preview digest; replace preview with export or verify and add
--bundle NEW_PRIVATE_DIRECTORY --bundle-sha256 PREVIEW_PIN. The result
contains selection.json, followup.json, followup-receipt.json and, if
the selection is nonempty, packet-plan.json. Use the standard packet plan
and its structured digest in the existing advisory batch or individual
packet export command. An empty matching population creates no packet plan.

The report reconciles complete original, matching, selected, deferred and
nonmatching populations. It explicitly reports any new packet whose exact
custody or minimized bytes already appeared in the campaign. An identical
plan is reported rather than silently presented as new independent work.
A reused exact packet or previous categorical suggestion does not authorize
copying or transferring a previous model response. No original action is
resolved, no external provider is contacted, no external sharing or
execution is authorized.

All declarations, receipts, campaign data and plans are private. This
workflow is deterministic evidence selection, not semantic interpretation,
priority ranking, independent corroboration or representative sampling.
