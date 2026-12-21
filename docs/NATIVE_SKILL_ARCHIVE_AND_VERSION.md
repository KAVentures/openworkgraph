# Native shadow skill archive intake and reversible version maintenance

The commands extend the reviewed native skill workflow without starting a client,
granting tool permissions, or authorizing production execution. They apply to the
exact original OWG-produced three-member stored ZIP and to one explicitly selected
isolated Claude Code project. Retain the original reviewed artifacts and independently
record the SHA-256 pins; a pin copied only from the object being checked does not
establish independent provenance.

## Download and verify the original ZIP

Download the reviewed ZIP from the native skill dashboard. Retain the reviewed
package SHA-256, and independently record the archive-file SHA-256 at download.
Inspect the original archive without writing to disk:

```sh
python -m shared.ai_skill_archive_intake inspect \
  --archive reviewed.zip \
  --archive-sha256 "$ARCHIVE_SHA256" \
  --package-sha256 "$PACKAGE_SHA256"
```

The inspection returns the original archive size, exact member hashes and sizes,
package lineage, and an inspection pin. It refuses extra members, compressed
entries, path substitutions, symlinks, altered ZIP metadata, noncanonical
manifests and divergent manual/Claude instructions. It also checks the shadow-only
authority flags and manual-invocation header. This is not a general-purpose unzipper.

After retaining the inspection pin, extract into a **new** private directory, not
into a project:

```sh
python -m shared.ai_skill_archive_intake extract \
  --archive reviewed.zip \
  --archive-sha256 "$ARCHIVE_SHA256" \
  --package-sha256 "$PACKAGE_SHA256" \
  --inspection-sha256 "$INSPECTION_SHA256" \
  --directory ./private-packages/reviewed-v1 \
  --confirm-local-extraction > extraction-v1.json
```

The destination parent must already exist and must resolve without symlinks.
No existing destination is overwritten. The extracted bytes are checked using
both the archive intake and the existing staging and installer verifiers.
Retain the returned extraction receipt and independent extraction pin.

```sh
python -m shared.ai_skill_archive_intake verify \
  --archive reviewed.zip \
  --archive-sha256 "$ARCHIVE_SHA256" \
  --package-sha256 "$PACKAGE_SHA256" \
  --inspection-sha256 "$INSPECTION_SHA256" \
  --directory ./private-packages/reviewed-v1 \
  --receipt extraction-v1.json \
  --receipt-sha256 "$EXTRACTION_SHA256"
```

Interrupted extraction may leave incomplete files. Inspect them manually, retain
any needed evidence, and start again in a new directory. No automatic cleanup or
installation occurs.

## First installation

Use the existing project installer with the verified package directory and package
pin, in a user-controlled isolated test project:

```sh
python -m shared.ai_skill_project_install install \
  --package ./private-packages/reviewed-v1 \
  --package-sha256 "$PACKAGE_SHA256" \
  --project ./isolated-test-project \
  --confirm-isolated-project --confirm-change
```

Review the installed file with the same installer before undertaking a shadow
case. The install receipt is not evidence that Claude discovered, invoked or
safely executed a skill. Keep actual client restrictions and permissions
configured separately. Do not use an active production project.

## Preview a version upgrade

Prepare and retain a distinct reviewed replacement package with the same exact
skill name. Extract and verify it independently with the preceding workflow.
Stop the client and other writers before maintenance; the version tool does not
detect whether the client is stopped. Keep both package directories, project and
journal directories disjoint.

```sh
python -m shared.ai_skill_project_version new-operation-id
```

Set OPERATION_ID to the returned operation ID. Review the existing and new skill
files and preview the transition:

```sh
python -m shared.ai_skill_project_version preview-upgrade \
  --project ./isolated-test-project \
  --previous-package ./private-packages/reviewed-v1 \
  --previous-package-sha256 "$V1_SHA256" \
  --following-package ./private-packages/reviewed-v2 \
  --following-package-sha256 "$V2_SHA256" \
  --operation-id "$OPERATION_ID" \
  --confirm-isolated-project > upgrade-plan.json
```

The preview has both exact skill hashes, package lineage, and a bounded line-diff
summary and digest (no full private instruction text). The project binding is
derived from the selected directory identity and operation ID; the plan is not
portable to another project or moved directory. Review the two actual package files
locally before approving. Retain the plan and independently record plan_sha256.

## Apply an explicitly confirmed upgrade

Use a fresh private journal path whose parent already exists. The journal includes
both exact instruction versions, so retain it under access controls.

```sh
python -m shared.ai_skill_project_version apply-upgrade \
  --project ./isolated-test-project \
  --previous-package ./private-packages/reviewed-v1 \
  --previous-package-sha256 "$V1_SHA256" \
  --following-package ./private-packages/reviewed-v2 \
  --following-package-sha256 "$V2_SHA256" \
  --plan upgrade-plan.json \
  --plan-sha256 "$UPGRADE_PLAN_SHA256" \
  --journal ./private-journals/upgrade-v2 \
  --confirm-isolated-project \
  --confirm-client-stopped \
  --confirm-exact-change > upgrade-receipt.json
```

The tool rechecks the exact plan, old and new packages, and currently installed
bytes under a cooperative project lock. It writes the private journal before
replacing only the selected SKILL.md, then verifies the resulting bytes and writes
the receipt. It refuses an extra file in the skill directory or changed installed
version. Other project files and settings are not intentionally modified. Retain
the receipt pin independently.

The filesystem replacement is atomic on the supported local filesystem, but the
complete journal plus file operation is **not** an atomic multi-file transaction.
No crash-durability guarantee is made. Do not run non-cooperating writers
concurrently. Directory synchronization is best effort. A failure can leave a
journal or temporary file; do not assume the installed file is unchanged.

## Inspect a transaction or interruption

```sh
python -m shared.ai_skill_project_version inspect-journal \
  --project ./isolated-test-project \
  --journal ./private-journals/upgrade-v2 \
  --plan-sha256 "$UPGRADE_PLAN_SHA256" \
  --receipt-sha256 "$UPGRADE_RECEIPT_SHA256" \
  --confirm-isolated-project
```

Omit the receipt pin only when investigating an interruption or when the independent
receipt pin is unavailable. The read-only inspection distinguishes missing,
invalid, present-but-unpinned and exact independently pinned receipts. It reports
whether installed bytes match the previous, following or neither version. Missing
journal components and unexpected entries are refused for manual review. A leftover
lock or temporary file requires manual investigation with all writers stopped.
No recovery action is automatically performed.

## Roll back the exact upgrade

Rollback is another explicit version transition, not deletion or reversal of an
external effect. It requires the exact original upgrade plan and receipt pins,
intact journal, and currently installed following-version bytes. Generate a
different operation ID and preview:

```sh
python -m shared.ai_skill_project_version preview-rollback \
  --project ./isolated-test-project \
  --original-journal ./private-journals/upgrade-v2 \
  --original-plan-sha256 "$UPGRADE_PLAN_SHA256" \
  --original-receipt-sha256 "$UPGRADE_RECEIPT_SHA256" \
  --operation-id "$ROLLBACK_OPERATION_ID" \
  --confirm-isolated-project > rollback-plan.json
```

Review the reverse transition and retain its independent plan pin. Apply with
a different new journal directory:

```sh
python -m shared.ai_skill_project_version apply-rollback \
  --project ./isolated-test-project \
  --original-journal ./private-journals/upgrade-v2 \
  --original-plan-sha256 "$UPGRADE_PLAN_SHA256" \
  --original-receipt-sha256 "$UPGRADE_RECEIPT_SHA256" \
  --plan rollback-plan.json \
  --plan-sha256 "$ROLLBACK_PLAN_SHA256" \
  --journal ./private-journals/rollback-v1 \
  --confirm-isolated-project \
  --confirm-client-stopped \
  --confirm-exact-change > rollback-receipt.json
```

Reinspect the resulting journal and use the original installer review to verify
the restored version. Do not use an unreceipted interrupted upgrade as an automatic
rollback source. Independently check any business-system changes, permissions and
client state: restoring a local Markdown file cannot undo external side effects.

## Verification scope

```sh
python -m pytest -q tests/test_native_skill_archive_and_version.py
```

The suite covers exact ZIP round trips, rejected archive representations and
tampering, installation compatibility, upgrade/rollback, interrupted journals,
path isolation and stale plan refusal. It uses synthetic reviewed proposals,
temporary local files and no external model or provider. Production customer
acceptance, actual client isolation, permission enforcement and outcome
verification remain separate requirements.
