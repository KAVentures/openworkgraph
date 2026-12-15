# Whole-study delivery evidence audit (#1663)

This private workspace reconciles the complete **frozen prospective study** against retained original delivery acceptance artifacts. It does not replace the implementation delivery report, regrade attempts, authenticate a provider or reviewer, change the study, or authorize deployment. A customer can have a positive declared pilot outcome with missing or contradictory retained evidence. The audit makes this distinction visible rather than silently accepting or recalculating the declared outcome.

## Inputs and privacy

Open the prospective implementation pilot and select **Private whole-study delivery evidence auditor** in a separate authorized session. This role is not a blinded reviewer. It can contain private reference truth, operator and team identities, treatment mappings and commercial information.

The required input is the original private study checkpoint from the existing coordinator after the delivery ledger has been frozen. Enter its independently retained canonical checkpoint pin. The auditor restores and recomputes the original discovery and delivery chain using the existing checkpoint verifier. It never writes into that coordinator.

The checkpoint defines the complete declared opportunity and attempt population. A review packet covers only a subset. Missing archives, unattempted opportunities, unfinished attempts, and unresolved grades remain visible in the denominator even if they have no files in this audit.

For every delivery review history, retain the original independent reviewer packet, original private mapping, and independent grade return (or explicitly no return). The archive builder accepts these three documents and independently retained canonical pins; alternatively load a previously exported private portable archive. A portable archive contains the full private mapping and must never be given to a blinded reviewer. It is an archival convenience, not a new reviewer return. Replacing an archive requires explicitly removing the previous archive and custody from this workspace; original files on disk remain unchanged.

For each exact archived blind item, add the native observation inspection **and** its exact acceptance binding, and/or the source outcome inspection. These are the minimized previously exported custody summaries, not the original client capture or live provider receipts. The audit revalidates their canonical pins and bindings to the exact reviewer packet. It does not rerun original native/source inspection or establish that a real custodian produced the receipt.

## Exact review reconciliation

For each retained archive the auditor validates:

- Original packet, key and returned grade pins, complete blinded item population, exact private mapping and original item digests.
- The frozen plan, protocol, discovery review and declared candidate lineage.
- The exact original review-pending attempt reconstructed from the immutable fields of the current attempt.
- The independent reviewer's declared identity is not a declared operator.
- The exact reviewed artifact pins, review time, reviewer ID, review evidence digest and six existing acceptance flags match the frozen reviewed attempt.

An original reviewed grade may match the frozen reviewed attempt, differ, or still await application. An unresolved or absent return remains explicitly retained. Multiple matching histories or additional contradictory reviewed grades are not considered uniquely reconciled. A historical unresolved return does not erase a later unique matching applied grade. All historical archives remain in the private audit.

This is exact declared lineage, not proof of reviewer identity or independence. An original archive for an attempt that is absent from the frozen ledger, no longer pending/reviewed, or whose candidate/attempt scope changed is refused rather than silently associated with another attempt. The original prior checkpoint can be audited separately.

## Custody and issue classifications

The native custody summary reports observed lifecycle consistency, incomplete observations, deviations, whether all selected original artifacts matched, and whether the retained output matched the observed Stop digest. The source custody summary reports whether the expected provider operation was reported, retained reference flags, and the optional baseline comparison.

The audit identifies repeated exact source check files across distinct reviewed attempts, repeated exact source-case digests and repeated native observation plan pins. Reuse may be legitimate; it requires review rather than automatically changing a grade or asserting fraud. These checks detect exact artifact reuse, not all semantic duplication across different source exports.

A positive source-outcome grade alongside an unestablished retained provider operation, and a no-wrong-action grade alongside an observed deviation, become explicit review flags. Neither condition automatically proves that the independent grade is false. Baseline comparisons, changed local references, missing originals and open declared attempt inventories remain separately visible.

“Consistent retained dual custody” means a uniquely reconciled applied grade, both matching custody summaries, consistent retained native observations and matched original artifact/output declarations, a reported expected source operation without a retained local-reference flag, and no repeated exact custody/source artifacts in the supplied inventory. It is not a passed task, a complete audit, a validated baseline transition, or proof of execution or causality. A broader baseline receipt is optional and its absence remains an issue. The existing quality gates and declared pilot decision are unchanged.

The dashboard shows cohort, arm and private team coverage; archived return statuses; repeated artifact groups; filtered, paginated attempt and opportunity inventories; and exact attempt/packet/custody drilldown. The full result is exported irrespective of display filters.

## Bulk artifact handoff and resumability

For larger studies, export the private retained-pin inventory from an already recomputed audit. It lists the independently retained original packet/key/return and native/source receipt pins. Retain the inventory's canonical pin independently. In another authorized private session, load the frozen study checkpoint and inventory, then select the listed JSON files. Filenames are not treated as identity. The browser checks canonical document digests against the inventory, refuses unlisted/duplicate/changed documents, and displays missing coverage. Assembly requires every listed document; a genuinely missing original can be represented by an intentionally absent return or by a separate explicitly incomplete collection, not an invented pin. The frozen study population is not reduced to the file inventory.

The alternate inventory row shape permits an independently retained portable archive pin rather than the three original document files. Its inner original packet/key/return lineage is still verified.

Export the private audit checkpoint to resume the same exact input collection. Restore requires explicit replacement confirmation and independently retained checkpoint pin. It recomputes the audit from the original frozen checkpoint, archive documents and custody summaries. It restores no approval, grade, permission or live data access. Changing any selected input invalidates derived reports. Clearing the role clears the mounted state; previous files remain on disk.

## Remediation and management handoff

The private remediation editor derives a deterministic item for each exact attempt/issue pair at the current audit pin. It groups safety, grade lineage, source, native and inventory evidence follow-up. Priority is an explicit heuristic for human review, not a clinical or business decision. Assign opaque owner IDs and declared dispositions; a completed review declaration requires the independent review-record SHA-256. Every issue remains in the audit. A disposition is not verified resolution.

A minimized management brief contains the unchanged declared gate decision, full-cohort and arm-level evidence coverage counts, archive states, repeated group counts and audit/report pins, but omits direct private case, attempt, team, operator, blind-item and source identifiers. It remains commercially sensitive and cannot be considered anonymous. All exports require an explicit local retention choice. No document confers sharing authority.

## Bounds and validation

The audit is intentionally browser-local and bounded: 100 review archives, 5,000 archived items/custody entries and 16 MiB canonical aggregate input/output; bulk selection is bounded to 1,000 files, 4 MiB per artifact and 16 MiB aggregate. The canonical JSON node/depth limit also applies. The remediation view has a 15,000-item maximum and refuses oversized inventories rather than silently dropping issues. Split genuinely separate prospective studies rather than dropping inconvenient attempts to satisfy limits. No network request, new source endpoint, external model execution or persistence is added.

Focused Node regression:

    node --test tests/js/implementation_delivery_audit.test.mjs

The suite constructs the existing frozen study and real original packet/return/ledger lineage through the production pure helpers, then exercises missing evidence, ambiguity, contradictory grades, exact source reuse, native and source custody, privacy, bulk import and remediation. External client/source observations in tests are synthetic. The existing production browser regression also checks loading a previously exported coordinator checkpoint, full-denominator audit with no reviewed attempts, private/minimized export, clearing, checkpoint restore and bulk empty inventory. Live customer/provider acceptance and the mandatory CI remain separate.

## Local CLI for existing enterprise tooling

The same audit contract can be used without opening the dashboard. Use Node.js 22 (the version used by OWG's JavaScript CI) and an authorized local checkout or packaged source distribution containing these modules. The CLI has no network access path or agent runtime. It reads only explicitly selected local files and writes a new output file. Use a canonical private directory (no symlink ancestors), retain independent pins separately, and keep original artifacts out of shared workspaces. Directory mode accepts a dedicated directory containing only listed JSON files; it rejects subdirectories, symlinks, extra files and duplicate file identities. For other layouts pass repeated --artifact options instead.

Create a private review archive from original artifacts:

    node scripts/owg_implementation_delivery_audit.mjs archive \
      --packet original-packet.json --packet-pin PACKET_PIN \
      --key original-private-key.json --key-pin KEY_PIN \
      --returned original-return.json --return-pin RETURN_PIN \
      --output private-archive.json --confirm-private-retention

If the original grade return is unavailable, omit its two options and explicitly add --confirm-no-return. The archive is private. The returned status prints the canonical archive pin and exact output file-byte pin, which are different.

Prepare the original retained-pin inventory using the existing dashboard export, or use a private JSON specification with archives and custody arrays. The inventory specification's rows have the exact shapes:

    {"archives":[{"packet_pin":"PACKET_PIN","key_pin":"KEY_PIN",
      "return_pin":"RETURN_PIN","archive_pin":null}],"custody":[]}

For a portable archive, set key_pin and return_pin to null, and use its independently retained archive_pin. Each optional custody row includes packet_pin, blind_id, native_receipt_pin, native_binding_pin and source_receipt_pin, with absent pairs null. The native receipt and binding must be supplied together. Hash the exact inventory specification bytes independently and create the pinned document:

    node scripts/owg_implementation_delivery_audit.mjs inventory \
      --spec private-inventory-spec.json --spec-file-pin SPEC_BYTES_PIN \
      --output private-inventory.json --confirm-private-retention

Check file coverage and assemble the private audit checkpoint:

    node scripts/owg_implementation_delivery_audit.mjs coverage \
      --inventory private-inventory.json --inventory-pin INVENTORY_PIN \
      --artifact-dir /private/originals --confirm-local-review

    node scripts/owg_implementation_delivery_audit.mjs assemble \
      --study private-study-checkpoint.json --study-pin STUDY_PIN \
      --inventory private-inventory.json --inventory-pin INVENTORY_PIN \
      --artifact-dir /private/originals --output private-audit-checkpoint.json \
      --confirm-private-retention

The coverage command may report missing listed files without writing anything. Assembly refuses a missing or unlisted document. An explicitly empty archive collection remains allowed and exposes the frozen ledger's missing coverage. The complete declared study population is always derived from the exact frozen study checkpoint.

Produce a private report, management brief or remediation handoff:

    node scripts/owg_implementation_delivery_audit.mjs report \
      --checkpoint private-audit-checkpoint.json --checkpoint-pin AUDIT_CHECKPOINT_PIN \
      --output private-audit.json --confirm-private-retention

    node scripts/owg_implementation_delivery_audit.mjs brief \
      --checkpoint private-audit-checkpoint.json --checkpoint-pin AUDIT_CHECKPOINT_PIN \
      --output management-brief.json --confirm-minimized-retention

    node scripts/owg_implementation_delivery_audit.mjs remediation \
      --checkpoint private-audit-checkpoint.json --checkpoint-pin AUDIT_CHECKPOINT_PIN \
      --output private-remediation.json --confirm-unassigned-dispositions \
      --confirm-private-retention

To retain existing declared follow-up dispositions, supply --dispositions original-dispositions.json and --dispositions-file-pin DISPOSITIONS_BYTES_PIN instead of --confirm-unassigned-dispositions. The file is a JSON object with the complete dispositions array from the current audit. A declared review disposition does not verify resolution.

Recompute a previously retained report, brief or remediation handoff:

    node scripts/owg_implementation_delivery_audit.mjs verify \
      --checkpoint private-audit-checkpoint.json --checkpoint-pin AUDIT_CHECKPOINT_PIN \
      --document private-audit.json --document-pin AUDIT_PIN --confirm-local-review

The CLI prints minimized status and hashes, not original contents or paths. It refuses to overwrite an existing output, rejects ambiguous JSON, and publishes completed output through an exclusive same-directory private temporary file and non-replacing hard link. The local filesystem must support hard links; there is no weaker fallback or guarantee of crash durability. Private directory access control remains the user's responsibility.

CLI and IO regression:

    node --test tests/js/implementation_delivery_audit_cli.test.mjs

This suite exercises actual local filesystem and subprocess paths. It does not execute a real provider, agent or customer workflow.
