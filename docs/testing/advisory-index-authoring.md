# Author retained advisory indices without hand-copying JSON

The index-authoring module supports four modes: rounds, revisions, updates
and campaign. Each verifies the original linked artifacts before emitting
the canonical index accepted by its existing downstream module. Each
--entry must contain an explicit identifier, artifact paths and independent
digests. The order of entries is the declared history or portfolio order.

For rounds, provide the original packet and roster flags, then repeat
--entry ROUND_ID DECLARATION DECLARATION_BYTES_PIN INTAKE_BUNDLE INTAKE_PIN.
The result is the history intake specification, compatible with the
existing preview-history/export-history commands.

For revisions, provide the packet, history index, history source, template
and initial base declaration flags and pins. Repeat
--entry REVISION_ID PATCH PATCH_BYTES_PIN REVISION_BUNDLE REVISION_PIN.
Each retained revision must reproduce the preceding declaration.

For updates, provide the original continuity descriptor/source flags,
plan and initial-index flags and pins. Repeat
--entry UPDATE_ID PATCH PATCH_BYTES_PIN PROGRESS_BUNDLE PROGRESS_PIN.
The result is a portfolio timeline declaration.

For campaign, provide the original continuity descriptor and source flags,
then repeat --entry PORTFOLIO_ID PLAN PLAN_PIN INDEX INDEX_BYTES_PIN
PORTFOLIO_BUNDLE PORTFOLIO_PIN. Distinct plans are required.

For every mode, run MODE preview with --confirm-local, retain the printed
byte digest, then MODE export with --output NEW_INDEX --output-sha256 PIN.
MODE verify reproduces the saved bytes. All paths and digests must refer
to retained local artifacts. No directory scanning or automatic inference
of chronology occurs. Nothing is sent to a provider, no approval or
execution is authorized, and no original action is resolved.
