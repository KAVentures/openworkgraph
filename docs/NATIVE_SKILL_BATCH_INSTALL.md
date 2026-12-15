# Missing-only native skill batch installation

A selected project bundle can now be installed into a separately authorized,
stopped, isolated Claude Code project in one reviewed missing-only batch.
This extends the individual exact package installer. The company's existing
client remains the execution environment; OWG does not start it, change
permissions, or establish that a skill was discovered or invoked.

This command is not a production deployment manager. It does not update or
remove existing skills. Use the existing explicit version transition tool
for an independently reviewed replacement; never force an overwrite.

## 1. Prepare and independently verify the project bundle

Use the reviewed skill library to select the exact packages for one declared
isolated Claude Code project. Retain the original private project bundle,
its independent bundle and handoff pins, and the original intake pin. See
NATIVE_SKILL_LIBRARY_AND_PROJECT_DELIVERY.md for the receiving CLI and
browser workflow.

Keep the selected project, original bundle file, and new private journal
directories separate. The project must already exist and resolve without
symlinks. No active production client or other writer should be running.
Client isolation and stopped status are operator confirmations, not
independently verified by these tools.

## 2. Preview the exact missing-only selection

Generate a fresh opaque operation ID:

~~~sh
python -m shared.native_skill_batch_install new-operation-id
~~~

Preview the exact currently absent skill directories:

~~~sh
python -m shared.native_skill_batch_install preview \
  --bundle selected-project.json \
  --bundle-sha256 "$BUNDLE_SHA256" \
  --handoff-sha256 "$HANDOFF_SHA256" \
  --intake-sha256 "$INTAKE_SHA256" \
  --project ./existing-isolated-test-project \
  --operation-id "$OPERATION_ID" \
  --all-missing \
  --confirm-isolated-project > missing-install-plan.json
~~~

Alternatively, replace --all-missing with one or more explicit
--package-sha256 arguments containing the desired exact selected package
pins. A candidate is eligible only when its selected skill is reported
missing **and its skill directory is absent**. An existing empty directory
is not eligible. Changed, exact, unreadable, or unsafe existing skills are
not eligible. The tool refuses an empty or ambiguous requested selection.

The plan retains the full original selected project file preflight, exact
candidate and requested populations, each desired skill hash, target path,
and a project-directory binding. No project skill is written during preview.
The binding is local to the directory identity and original bundle; it is
not proof of the declared project's organizational identity.

Open the received project bundle in the dashboard and use **Review
missing-only batch installation plan and returned journal** to import the
exact original preview with its independently retained plan_sha256. Check
every planned install and every excluded selected skill. A preview is not
permission to install.

## 3. Apply the exact reviewed plan

After independent approval for this isolated test project, stop the client
and any other writers. Choose a new private journal path whose parent
exists. Retain its complete contents securely; staged material contains
original reviewed private company instructions.

~~~sh
python -m shared.native_skill_batch_install apply \
  --bundle selected-project.json \
  --bundle-sha256 "$BUNDLE_SHA256" \
  --handoff-sha256 "$HANDOFF_SHA256" \
  --intake-sha256 "$INTAKE_SHA256" \
  --project ./existing-isolated-test-project \
  --plan missing-install-plan.json \
  --plan-sha256 "$PLAN_SHA256" \
  --journal ./new-private-batch-journal \
  --confirm-isolated-project \
  --confirm-client-stopped \
  --confirm-exact-install > batch-receipt.json
~~~

The apply command:

1. Revalidates the original bundle, independently retained pins and exact
   original plan, then recomputes the complete selected file preflight and
   absent directory candidates. Any changed selected preflight refuses
   the plan before skill writes.
2. Acquires a cooperative local batch lock and creates the new private
   journal. Stages every requested exact original archive and extracts it
   through the existing archive intake, retaining extraction receipts.
   No project skill directory is written until all stages are checked.
3. Rechecks the exact plan after staging and before installing. Creates
   missing .claude/skills parent directories if necessary. Acquires the
   existing cooperative native version lock. Never reuses an existing
   selected target directory.
4. Uses the existing individual reviewed skill installer for each requested
   missing directory. Rechecks its exact resulting bytes and writes each
   individual receipt immediately to the journal. Stops on a failure.
5. Rechecks the complete selected file population, including nonselected
   entries. Produces a final receipt only when all requested individual
   installs match and all other selected file states are unchanged.

The lock does not prevent non-cooperating writers and no atomic multi-file
transaction or crash-durability guarantee is made. Directory synchronization
is best effort. A failure can leave partial staged files, new parent
directories, an installed skill with no receipt, or a stale lock after a
hard exit. The tool never recursively removes or automatically rolls back
any project contents.

## 4. Inspect a completed or interrupted batch

Retain the original exact plan externally and inspect the journal read-only:

~~~sh
python -m shared.native_skill_batch_install inspect-journal \
  --bundle selected-project.json \
  --bundle-sha256 "$BUNDLE_SHA256" \
  --handoff-sha256 "$HANDOFF_SHA256" \
  --intake-sha256 "$INTAKE_SHA256" \
  --project ./existing-isolated-test-project \
  --plan missing-install-plan.json \
  --plan-sha256 "$PLAN_SHA256" \
  --journal ./new-private-batch-journal \
  --batch-receipt-sha256 "$BATCH_RECEIPT_SHA256" \
  --confirm-isolated-project > journal-inspection.json
~~~

Omit --batch-receipt-sha256 if the batch was interrupted or the independent
receipt pin is unavailable. The inspection reports every original planned
skill, retained stage and individual receipt status, and current selected
file state. It distinguishes missing/invalid final receipts, present
unpinned receipts and exact independently pinned receipts. It does not
infer completion from current desired bytes alone, or infer current
desired bytes from a historical completion receipt.

Inspect incomplete private stages and stale locks manually with all
writers stopped. Do not retry an original partially applied plan
automatically. If remaining directories are genuinely absent, prepare a
fresh exact missing-only preview with a new operation ID and new journal,
after examining the original interruption. No automatic recovery is
performed. An existing partially created skill folder is not eligible
for the missing-only installer; review it separately.

The journal contains plan.json, staged/, receipts/, staged-inventory.json
when all private stages have been checked, post-audit.json and
batch-receipt.json when the final checks complete. Per-package staging
directories contain the original ZIP, exact extracted package and
extraction receipt. This is private operational material, not a general
support attachment.

## 5. Reconcile returned artifacts in the browser

Load the original returned journal inspection and its independently
retained inspection_sha256 in the original batch preview workspace.
The browser validates the exact selected population and expected
individual receipt pins, keeping partial or missing receipts explicit.

Optionally match the separately returned current project file audit
from the project-bundle audit CLI. The exact audit pin and selected
row state must match the journal's current audit reference.

If a complete historical batch receipt exists, optionally supply:

- original staged-inventory.json and its independent staged_sha256;
- all original individual receipt JSON files from receipts/;
- original post-audit.json and its independent audit_sha256;
- original batch-receipt.json and its independent batch_receipt_sha256.

The browser independently recomputes the expected staged inventory,
individual receipts, exact post-install population and final receipt
against the original bundle and retained plan. The historical completion
artifact set is kept separate from later operator-declared current file
states. It never reads the original installed project files itself.
Actual invocation, permission enforcement, project identity, deployment,
client discovery and business outcomes remain unverified.

## Regression scope

~~~sh
python -m pytest -q tests/test_native_skill_batch_install.py \
  tests/test_native_skill_project_bundle.py \
  tests/test_native_skill_archive_and_version.py
node --test tests/js/implementation_delivery_skill_batch.test.mjs
~~~

Tests cover exact missing-only selection, existing skill preservation,
stale plan refusal, isolated empty-project setup, interrupted private
staging, interrupted individual writes and receipts, exact historical
completion versus current drift, malformed journal and original cross-
language canonical pin fixtures. The browser review contracts and
production dashboard regression are separate from real client invocation
and customer acceptance.
