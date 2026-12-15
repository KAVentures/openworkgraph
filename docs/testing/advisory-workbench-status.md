# Resume a local advisory operator workbench

The status command joins the exact original prepared batch, workbench
selection and fixed rosters with the independently pinned current
portfolio index and explicitly retained local intake declarations. It
provides a private categorical HTML and JSON view of every planned packet,
including packets outside the selected workbench.

Use the original descriptor/source/plan flags and pins plus --batch,
--batch-sha256, --workbench and --workbench-sha256. Run prepare-index
with --output NEW_STATUS_INDEX and --confirm-local. Each selected packet
has an explicit empty rounds array; this means no retained local intake
was declared, not that any provider failed. Add retained round entries
with round_id, declaration_path, declaration_sha256, intake_bundle and
intake_bundle_sha256 from the index-authoring workflow.

Keep the byte digest of the complete status index separately. Run preview
with the same original flags plus --portfolio-index, --portfolio-index-sha256,
--status-index and --status-index-sha256. Retain the printed digest and
export with --bundle NEW_STATUS_BUNDLE --bundle-sha256 PREVIEW_PIN.
Verify reproduces the exact status bundle.

The status view reports current original portfolio states, local retained
rounds, current declared returned/missing/failed counts and deterministic
next local operation categories. A packet already registered in the current
portfolio remains registered even if no workbench-specific round is
declared. Historical completeness is not inferred, and next operations
are not priorities, policy, approvals or automatic execution.

No provider is contacted or verified, no semantic conclusion is made,
and no original action is resolved. All status artifacts remain private.
