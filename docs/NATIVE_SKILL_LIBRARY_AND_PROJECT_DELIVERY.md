# Reviewed native skill library and selected project delivery

The native skill dashboard now has a private browser-local library and a
separate receiving workspace. This closes a recurring implementation gap:
a department can retain multiple exact reviewed skills and revisions, select
the ones a specific isolated existing AI client should receive, and hand off
only that population to its operator. It does not create another agent runtime.

A selected skill, declared version relationship or assignment is not an
installation, authorization, policy decision, actual client discovery or
evidence of task success. The human reviewer and existing client controls
remain responsible for interpretation, permission and approval.

## 1. Retain the exact reviewed archive

In **Prepare reviewed native AI shadow skills**, inspect and download the
original reviewed skill ZIP. Independently retain the package SHA-256 from the
review and the archive SHA-256 at download. Use **Inspect downloaded package
in private skill library** to transfer the exact latest downloaded bytes into
the library inspection view without repeating the original proposal process.

Alternatively, open **Reviewed AI skill library and isolated project
selections**, select the original ZIP and enter the two independent pins.
The browser validates the actual exact three-member stored ZIP against the
current OWG deterministic producer:

- Stored local and central records, CRC32, original member paths, offsets,
  versions, file modes, dates, and exact end record are reconstructed.
- Unknown or duplicate names, arbitrary paths, extra bytes, compression,
  changed metadata or CRC, and unsupported archive representations are refused.
- The canonical original package manifest, both exact UTF-8 reviewed instruction
  files and original archive byte hash are independently rechecked.
- The manual instruction body must match the Claude skill body, with the
  reviewed manual-invocation header and no dynamic shell insertion.
- The generated inspection receipt has the same canonical format and hash as
  the existing offline Python archive intake.

This is deliberately not a generic unzipper. It accepts the exact current OWG
format, not a third-party or re-compressed skill ZIP. Hash checks establish
exact retained identity, not source authenticity or semantic correctness.
Inspect the two original files before explicitly retaining their private bytes.

Enter an opaque family ID, declared version label, opaque owner label and
optional private local review note. A family must retain the same native skill
name and unique version labels. The labels are human declarations, not
SemVer ordering. Distinct exact package pins are retained separately.

## 2. Compare and manage reviewed versions

Select a retained version to inspect the two original files and provenance.
Export the exact original ZIP, exact original manifest, individual instruction
files or original archive inspection receipt. The ZIP is reconstructed to the
same byte hash, not regenerated from a new proposal. A selected version can
also be transferred to the existing manual client shadow exercise workspace.

Compare two distinct versions within one declared family. The browser reports
changed manifest fields, exact line additions/removals, and changed private text
hunks. It preserves trailing newline differences. If the bounded exact diff
budget is exceeded, edit counts are unknown rather than approximated. The
exported comparison contains hashes and counts, not private changed text.

Explicitly retain a previous-to-following version relationship only after
reviewing both original versions, with the opaque reviewer and independently
retained review-record pin. Branches are allowed; cycles and duplicates are
not. There is no inferred latest version or automatic successor selection.
The relationship does not authorize an update or establish policy preservation.
Remove relationships and project selections explicitly before deleting a
retained version. Removing an entry does not delete any installed file.

## 3. Select reviewed skills for a declared isolated project

Create an opaque project ID and owner, choose its existing client (Claude Code,
ChatGPT, Claude chat or another manual interface), and add an optional private
scope note. Select exact package versions with an independent assignment-review
record pin. Only one exact version of a native skill name may be selected in a
project, including across declared families. Replacement requires identifying
the exact previous selection; no successor is silently promoted. All actual
installed versions remain unknown until inspected separately.

The handoff inventory contains only the selected project's opaque ID, client,
exact package and archive pins, declared version labels, assignment-review
pins and predetermined archive filenames. It does not contain original
instructions, other projects, private owner labels or local notes.

For an authorized operator who needs the actual reviewed packages, explicitly
prepare and download the **PRIVATE selected project skill bundle**. It contains
the exact original material of the selected packages only, and the original
handoff inventory. It omits unrelated library versions, projects, review notes,
private assigning-reviewer labels and the full library. It is still sensitive:
the original instructions may contain private company information. Retain
both the bundle and handoff pins independently and share only with an operator
authorized for that project. No sharing authorization is transferred.

## 4. Receive the selected project bundle

Open **Receive and verify a selected project skill bundle** in a separate
authorized session. Import the original bundle with its two independently
retained pins. The browser recomputes each original ZIP and validates the
complete selected population without needing the coordinator's full library.
Inspect or export one exact original ZIP, or transfer an exact selected package
to the existing manual-client exercise workspace. The minimized intake receipt
is compatible with the offline CLI.

The offline receiver can export all exact original archives into a new private
directory, without installing them. Use the same original bundle and pins:

~~~sh
python -m shared.native_skill_project_bundle inspect \
  --bundle selected-project.json \
  --bundle-sha256 "$BUNDLE_SHA256" \
  --handoff-sha256 "$HANDOFF_SHA256"
~~~

Retain the returned intake_sha256 independently. Then:

~~~sh
python -m shared.native_skill_project_bundle export \
  --bundle selected-project.json \
  --bundle-sha256 "$BUNDLE_SHA256" \
  --handoff-sha256 "$HANDOFF_SHA256" \
  --intake-sha256 "$INTAKE_SHA256" \
  --directory ./new-private-selected-archives \
  --confirm-private-export
~~~

The parent directory must exist and resolve without symlinks. No existing
directory is overwritten. The export directory contains only the selected
original archives, exact handoff, intake and export receipt. Preserve original
pins separately. A failure may leave partial output, so inspect it manually
and use a new directory rather than assuming successful completion.

To recheck the complete original exported population:

~~~sh
python -m shared.native_skill_project_bundle verify-export \
  --bundle selected-project.json \
  --bundle-sha256 "$BUNDLE_SHA256" \
  --handoff-sha256 "$HANDOFF_SHA256" \
  --intake-sha256 "$INTAKE_SHA256" \
  --directory ./new-private-selected-archives \
  --export-sha256 "$EXPORT_SHA256"
~~~

Use the existing independently pinned archive intake, project installer and
explicit version-upgrade or rollback workflows for any individual isolated
Claude Code skill. See NATIVE_SKILL_ARCHIVE_AND_VERSION.md. Manual clients
can instead use the existing exact instruction exercise and independently
configured restrictions. See NATIVE_MANUAL_CLIENT_EXERCISE.md.

## 5. Inspect current selected local skill files

After the company's approved isolated setup, the operator can check the
selected file inventory without writing to the project:

~~~sh
python -m shared.native_skill_project_bundle audit-project \
  --bundle selected-project.json \
  --bundle-sha256 "$BUNDLE_SHA256" \
  --handoff-sha256 "$HANDOFF_SHA256" \
  --intake-sha256 "$INTAKE_SHA256" \
  --project ./existing-isolated-test-project \
  --confirm-read-only-isolated-audit > selected-file-audit.json
~~~

For Claude Code, the audit reads only the selected fixed native skill paths:
.claude/skills/<selected-name>/SKILL.md. It does not enumerate unrelated skill
directories or inspect settings, credentials or other project data. It reports
each exact desired file pin and one of the following states:

- exact desired skill bytes present;
- missing skill;
- different skill bytes (with current file hash, never its raw text);
- unexpected selected skill directory contents;
- unsafe or unreadable selected skill path.

The audit is a point-in-time byte comparison, not proof of actual installed
package metadata, client discovery, permissions, invocation, project isolation
or business outcome. Keep other writers stopped while inspecting. A manual
client has no supported filesystem inventory: omit the project path and the
CLI reports client_not_supported for all selected skills.

Return the original audit with its independently retained audit_sha256. In
the receiving workspace, import and reconcile it against the exact original
project bundle. It preserves the full selected denominator, flags mismatches
and unknowns, and validates every declared current/desired pin and count.
The browser does not independently read the installed files; it must not
present the operator's report as actual verified deployment.

## Privacy and bounds

The complete library is in memory only, with explicit PRIVATE checkpoint
download and restore. The library stores original reviewed instruction bytes,
version-review references and project notes; do not share the full checkpoint
with an unrelated operator. Restoring it recomputes all original archives
and the exact declared graph and selections, and restores no permission.
A local browser role or selected project label is not access control.

The library allows at most 40 packages, 50 declared isolated projects and 300
selections, subject to aggregate document byte bounds. The portable selected
bundle is bounded to under 8 MiB of canonical JSON for the offline reader.
Over-budget artifacts are refused, not silently truncated. These modules
introduce only static browser module routes and local file I/O in the explicit
offline command. No external model request, storage service, production
deployment, or business-system write is added.

## Regression commands

~~~sh
node --test tests/js/implementation_delivery_skill_library.test.mjs \
  tests/js/implementation_delivery_skill_bundle.test.mjs
python -m pytest -q tests/test_native_skill_project_bundle.py
~~~

The production dashboard browser study also exercises archive import, exact
revision comparison, explicit project selection, private checkpoint restore,
selected bundle receipt, original ZIP export and operator-declared audit
reconciliation. Tests use synthetic instructions and independent Python ZIP
and canonical-hash fixture vectors. They do not prove real customer adoption
or actual client execution.
