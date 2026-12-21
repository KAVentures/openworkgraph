# Reviewed ordered mixed native skill remediation

A reviewed fleet remediation order may contain both missing-only skill
installations and individually reviewed upgrades. The existing preparation
tool creates all required original staged packages and previews, but does not
change any skill. This separate offline coordinator combines those previews
into one explicitly reviewed sequence, reusing the existing individual
install and version-transition tools.

This is an isolated local skill-file maintenance tool, **not an agent
execution or production deployment manager**. It does not launch a client,
invoke a skill, grant permissions, change client settings, inspect unrelated
project files, automatically roll back, or establish business outcomes.

## 1. Retain the exact original preparation

Follow NATIVE_SKILL_FLEET_REMEDIATION.md. Retain the original private selected
project order, independent order, coordinator plan, bundle and audit pins,
and the exact preparation directory and independent preparation receipt pin.
Do not modify, move into the project, or share its private package material
with unrelated operators.

The existing preparation tool validates the full selected project audit and
creates the exact original missing-only batch preview and one preview per
reviewed upgrade. Every missing skill directory must actually be absent.
Every upgrade must match the exact retained original predecessor bytes and
reviewed package. The prepared previews remain private.

The mixed coordinator reconstructs the exact original preparation, including
the original bundle, staged archive material, existing batch and version
previews and preparation receipt. It can reconstruct those historical
artifacts even after the project files have changed; this is not a new
current observation. Before applying, the original preparation must also
be freshly valid against the current complete selected project.

## 2. Preview the exact ordered local operation

Generate a distinct opaque operation ID:

~~~sh
python -m shared.native_skill_remediation_apply new-operation-id
~~~

Use the exact original prepared material and pins:

~~~sh
python -m shared.native_skill_remediation_apply preview \
  --order selected-remediation-order.json \
  --order-sha256 "$ORDER_SHA256" \
  --coordinator-plan-sha256 "$COORDINATOR_PLAN_SHA256" \
  --bundle-sha256 "$BUNDLE_SHA256" \
  --audit-sha256 "$AUDIT_SHA256" \
  --project ./existing-isolated-test-project \
  --directory ./private-preparation \
  --preparation-sha256 "$PREPARATION_SHA256" \
  --operation-id "$MIXED_OPERATION_ID" \
  --confirm-isolated-project > mixed-remediation-plan.json
~~~

Keep the project, original order file, private preparation directory and
new journal directory disjoint. The project already exists and must resolve
without symlinks. Stop the client and other writers before changing any files.

The plan uses the existing exact missing-only batch first (if selected).
This is required because the missing-only preview binds the full original
selected audit, which an earlier upgrade would invalidate. Each individually
reviewed upgrade follows, in deterministic native skill-name order.

Each step binds its original prepared preview pin and operation ID, exact
selected package and file pins, and expected complete selected audit before
and after the step. The expected audit is a deterministic predicted state
derived from the original audit, **not** an observed result. All selected
skills that are not in the step must retain their preceding states. The
complete frozen project denominator remains visible.

Review the whole sequence and retain its independent plan_sha256. The mixed
operation ID must differ from all original prepared preview operation IDs.
A preview does not authorize an install or upgrade.

## 3. Apply only the independently reviewed exact sequence

After independent company review, stop the client and other writers. Choose
a new private journal directory whose parent exists:

~~~sh
python -m shared.native_skill_remediation_apply apply \
  --order selected-remediation-order.json \
  --order-sha256 "$ORDER_SHA256" \
  --coordinator-plan-sha256 "$COORDINATOR_PLAN_SHA256" \
  --bundle-sha256 "$BUNDLE_SHA256" \
  --audit-sha256 "$AUDIT_SHA256" \
  --project ./existing-isolated-test-project \
  --directory ./private-preparation \
  --preparation-sha256 "$PREPARATION_SHA256" \
  --plan mixed-remediation-plan.json \
  --plan-sha256 "$MIXED_PLAN_SHA256" \
  --journal ./new-private-mixed-journal \
  --confirm-isolated-project \
  --confirm-client-stopped \
  --confirm-exact-change > mixed-remediation-receipt.json
~~~

The coordinator:

1. Reconstructs every exact original prepared package and preview, verifies
   the independent original pins, and rechecks the full initial selected
   project audit and absence of every selected missing directory.
2. Acquires a cooperative local mixed-remediation lock and creates the new
   private journal with the original exact plan.
3. Before each step, reconstructs the original prepared material again and
   checks the complete selected live file population against the expected
   preceding audit. Any discrepancy refuses further operations.
4. Writes the exact preceding audit in that step's new private journal,
   then calls only the existing missing-only batch installer or exact
   single-skill version transition. Each retains its own original journal.
5. Checks the complete selected live population after the operation and
   recomputes the original nested operation receipt. Only then retains
   the exact after-audit and outer step receipt.
6. Rechecks the complete expected final state before producing the final
   mixed receipt with the exact ordered step and nested receipt pins.

A missing-only install never overwrites an existing skill directory. An
upgrade replaces only its independently reviewed exact previous file using
the existing version tool; the private original and replacement bytes remain
in its own journal. No other selected file state may change. The tool does
not certify unrelated files were independently inventoried.

This is **not an atomic multi-step transaction**. Cooperative locks do not
prevent non-cooperating writers and do not prove the client is stopped. An
interruption may leave an installed or upgraded file, incomplete nested
or outer receipts, new directories, or a stale lock after a hard exit.
The coordinator stops rather than retrying, rolling back or hiding partial
effects. It never automatically removes files or journals.

## 4. Inspect the complete or interrupted journal

Keep the original order, prepared directory and exact mixed plan. Inspect
the new private journal read-only:

~~~sh
python -m shared.native_skill_remediation_apply inspect-journal \
  --order selected-remediation-order.json \
  --order-sha256 "$ORDER_SHA256" \
  --coordinator-plan-sha256 "$COORDINATOR_PLAN_SHA256" \
  --bundle-sha256 "$BUNDLE_SHA256" \
  --audit-sha256 "$AUDIT_SHA256" \
  --project ./existing-isolated-test-project \
  --directory ./private-preparation \
  --preparation-sha256 "$PREPARATION_SHA256" \
  --plan mixed-remediation-plan.json \
  --plan-sha256 "$MIXED_PLAN_SHA256" \
  --journal ./new-private-mixed-journal \
  --receipt-sha256 "$MIXED_RECEIPT_SHA256" \
  --confirm-isolated-project > mixed-journal-inspection.json
~~~

Omit the independent final receipt pin if it was unavailable or the sequence
was interrupted. Inspection preserves every original planned step and
distinguishes missing/invalid before and after audits, original nested
receipt status, original outer step receipt status, and final completion
receipt status. It also reads the current complete selected audit separately.
A historically complete journal can remain exact even if a selected file was
later edited. Conversely, an exact current file with a missing receipt does
not establish that the reviewed operation completed.

The journal contains plan.json, steps/, and final-audit.json and receipt.json
if the complete sequence finished. Each step directory may contain its
before-audit.json, original nested operation-journal/, after-audit.json and
step-receipt.json. Treat all private journals as sensitive, especially the
retained original and replacement skill bytes. Do not copy entire journals
to a coordinator without separate authorization.

After an interruption, inspect both the mixed and existing individual
journals with all writers stopped. Use the existing independently reviewed
version rollback operation only where appropriate. A rollback of a skill
file is not undoing external actions. Request a fresh project audit and
new reviewed remediation order before preparing any remaining changes.
Never automatically resume or reapply an earlier partially executed plan.

## 5. Regression and remaining evidence

~~~sh
python -m pytest -q tests/test_native_skill_remediation_apply.py \
  tests/test_native_skill_remediation_prepare.py \
  tests/test_native_skill_batch_install.py \
  tests/test_native_skill_project_bundle.py
~~~

The filesystem regression suite exercises real temporary projects and
original deterministic packages, exact mixed preview ordering, preservation
of other files, independent pins, stale preflight and tampered artifacts,
interrupted staging/application/receipt paths and historical completion
versus later drift. It is not evidence that an actual company AI client
invoked a skill, enforced permissions, or achieved a business outcome.

## 6. Return only the minimized original artifacts

The private journal can contain original and replacement instructions. Keep
it on the operator's machine. After confirming that the selected project
and journal are stable, export a bounded JSON document instead:

~~~sh
python -m shared.native_skill_remediation_review \
  --order selected-remediation-order.json \
  --order-sha256 "$ORDER_SHA256" \
  --coordinator-plan-sha256 "$COORDINATOR_PLAN_SHA256" \
  --bundle-sha256 "$BUNDLE_SHA256" \
  --audit-sha256 "$AUDIT_SHA256" \
  --project ./existing-isolated-test-project \
  --directory ./private-preparation \
  --preparation-sha256 "$PREPARATION_SHA256" \
  --plan mixed-remediation-plan.json \
  --plan-sha256 "$MIXED_PLAN_SHA256" \
  --journal ./new-private-mixed-journal \
  --receipt-sha256 "$MIXED_RECEIPT_SHA256" \
  --confirm-sensitive-review-export > mixed-review-bundle.json
~~~

Omit the final receipt pin for incomplete work or when that independent pin
was not retained. The export independently repeats journal inspection and
checks the collected original documents for changes. It never writes to the
project or journal. A non-cooperating concurrent writer is outside these
snapshot checks; stop all writers before exporting.

The minimized bundle contains the original preparation receipt, exact plan,
journal inspection, and one entry for every planned step. A step retains its
original preview even if not attempted. Its before/after audits, nested
receipt artifacts and outer step receipt are included only when exact;
missing or invalid artifacts remain explicit nulls. The final audit and
completion receipt are similarly conditional. There are no raw instruction
files, private journal backups or original private project orders in the
bundle. The JSON still includes sensitive package identifiers, audit
observations and receipt hashes: review it before authorized transfer.

### Coordinator verification

In the fleet remediation or historical follow-up view, retain the original
project order and import its exact preparation receipt first. The ordered
mixed remediation review then accepts the original local plan and its
independently retained hash. It reconstructs the missing-first sequence
and complete expected selected audit chain. Import the minimized review
bundle with its separately retained hash, optionally supply the independent
final receipt hash, and explicitly request review.

The verifier checks every original nested batch staging/installation receipt,
original version preview metadata and version receipt, outer step receipt,
and final receipt against the frozen order. It retains partial work rather
than manufacturing a complete receipt. Historical receipt completeness and
the returned current selected file observation are separate results. If a
later edit changes the current audit, the earlier exact receipt can remain
valid as an artifact without establishing a current desired file state.

The browser does not independently read the project files or backup bytes,
recompute the Python version diff, prove when any change took place, enforce
client permissions or certify actual remediation execution. Recomputing a
receipt and matching an independently supplied receipt hash are distinct
claims. Review and retain the generated minimized review hash separately.

### Additional contract regression

~~~sh
python -m pytest -q tests/test_native_skill_remediation_review.py
node --test tests/js/implementation_delivery_skill_mixed_review.test.mjs
~~~

These cases cover complete returns, interruption, a nested completion without
its outer receipt, subsequent drift, mismatched independent pins, reordered
documents, missing individual receipts, altered previews, forbidden extra
material, forged authority and resealed incorrect counts.
