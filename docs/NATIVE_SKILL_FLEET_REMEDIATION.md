# Reviewed fleet remediation and exact local preparation

This workflow extends the existing native skill fleet coordinator. It reduces
the work of maintaining several reviewed skills across existing AI clients:
the coordinator sees the exact declared file discrepancies, selects reviewed
next actions, and can send one authorized local operator the original
project and any uniquely matched reviewed predecessor packages needed to
prepare the existing installation/version previews.

It does **not** make a deployment decision, infer permissions from an audit,
identify the actual installed package version, or apply any project change.
The company's existing AI client and its separately approved permission
configuration remain the execution environment.

## 1. Start from the exact current frozen fleet review

Use the original reviewed skill library, frozen project scope, audit return
ledger and calculated fleet report (see NATIVE_SKILL_FLEET_COORDINATION.md).
The current library must match the exact frozen library pin. A historical
review can be inspected but cannot produce current remediation candidates.

Open **Review exact next actions for the selected fleet** under the complete
fleet review. Explicitly prepare the candidate inventory. The original full
assignment denominator is retained and filtered for display only. Each
candidate has its exact desired package, current declared file state, original
capture and audit pins, and the next actions that can be reviewed.

- A missing or stale audit can lead only to a new audit request or deferral.
- A missing file may be considered for a missing-only installation preview,
  but the absence of the entire selected directory has not yet been verified.
- A different file may be inspected manually. An exact reviewed upgrade
  preview is eligible only when its declared file bytes match **one unique**
  retained distinct package of the same native skill name and that package
  has a direct declared reviewed relationship to the desired package in the
  same skill family.
- Multiple retained packages can share identical skill bytes. If the match is
  ambiguous, or there is no direct reviewed relationship, no automatic
  predecessor is chosen. Review the current file manually.
- An unexpected or unreadable local path is not a repair candidate; inspect
  it manually before taking further action.
- A manual client without a supported file audit uses the separate manual
  evaluation workflow.
- A declared exact file match requires separate client invocation and
  independent outcome checks; it is not verified deployment.

A matching retained old file does not establish that the exact previous package
was installed. The previous package is a retained reviewed candidate for
the existing exact-byte version preview only. The actual original client
state and organizational authorization remain separate.

## 2. Retain independently reviewed next actions

Filter and paginate the candidate assignments. Select an explicit action and
independently retained decision-review pin for each assignment being considered.
Retain the opaque overall reviewer label and independent overall plan review pin.
No action is preselected. All other assignments remain in the full denominator
as not_selected. Select defer only when a human explicitly reviews that choice.

The minimized remediation plan contains no instruction text. It binds the
original library, scope, ledger, fleet report, candidate inventory, and each
explicit decision. It does not grant authorization. Changing any input
invalidates the prepared plan and its project orders.

## 3. Prepare one purpose-limited private project order

For one selected isolated Claude Code project with explicit missing-only or
upgrade-preview decisions, prepare the selected PRIVATE remediation order.
This contains:

- the exact original selected project bundle (all selected project skills);
- the exact previously returned complete project file audit;
- the explicit file preparation operations and individual review pins;
- only the exact retained predecessor package material required for reviewed
  version previews in that project.

The original full library, other projects and unrelated private review notes
are excluded. The order is nevertheless private: reviewed instructions can
contain company information. Export only to an authorized project operator.
Independently retain the order, coordinator plan, original project bundle,
and expected audit SHA-256 pins. No external sharing is performed by OWG.

The local recipient validates the exact selected order, bundle and original
predecessor archives. It checks the coordinator's independently retained plan
pin, but does not reconstruct the coordinator's full private fleet plan.
Keep the original review artifacts at the coordinator for separate audit.

## 4. Local operator: inspect and prepare original previews

Use the original order and all four independent pins:

~~~sh
python -m shared.native_skill_remediation_prepare inspect \
  --order selected-remediation-order.json \
  --order-sha256 "$ORDER_SHA256" \
  --plan-sha256 "$PLAN_SHA256" \
  --bundle-sha256 "$BUNDLE_SHA256" \
  --audit-sha256 "$EXPECTED_AUDIT_SHA256"
~~~

The inspection does not access the current project. It checks the exact
original desired bundle, retained predecessor archives and selected operations.

For the original existing, stopped, isolated Claude Code project, explicitly
prepare the previews in a new private directory whose parent exists:

~~~sh
python -m shared.native_skill_remediation_prepare prepare \
  --order selected-remediation-order.json \
  --order-sha256 "$ORDER_SHA256" \
  --plan-sha256 "$PLAN_SHA256" \
  --bundle-sha256 "$BUNDLE_SHA256" \
  --audit-sha256 "$EXPECTED_AUDIT_SHA256" \
  --project ./existing-isolated-test-project \
  --directory ./new-private-preparation \
  --confirm-private-preview-only > preparation-receipt.json
~~~

The preparation uses the original selected project audit to bind the exact
local directory and rechecks every selected file, even ones outside the
planned operations. A changed selected file or different directory identity
refuses preparation. An existing empty skill directory is not eligible for
missing-only preparation. No skill is installed, removed, replaced or
invoked. The tool does not verify that the client or other writers are stopped;
keep them stopped during the independent local review.

The new private directory contains:

- original-project-bundle.json, the exact original selected bundle;
- packages/<package-pin>/archive.zip, exact package extraction, and receipt
  for each selected desired or reviewed predecessor package;
- missing-batch-plan.json if missing-only operations were selected, generated
  by the existing missing-only batch preview function;
- upgrade-<skill-name>-plan.json for each explicit reviewed predecessor
  replacement, generated by the existing version preview function;
- preparation-receipt.json, exact selected staged inventory and preview pins.

The local tool verifies private staged packages and the complete selected
preflight before and after preparation. Every generated preview gets a distinct
operation ID, except the selected missing-only operations share one exact
batch preview. No project changes are performed. Partial private output may
remain on failure; inspect it manually and use a new directory instead of
overwriting an existing one.

## 5. Verify the prepared original files before any application

While the complete selected project file state remains unchanged:

~~~sh
python -m shared.native_skill_remediation_prepare verify-preparation \
  --order selected-remediation-order.json \
  --order-sha256 "$ORDER_SHA256" \
  --plan-sha256 "$PLAN_SHA256" \
  --bundle-sha256 "$BUNDLE_SHA256" \
  --audit-sha256 "$EXPECTED_AUDIT_SHA256" \
  --project ./existing-isolated-test-project \
  --directory ./new-private-preparation \
  --preparation-sha256 "$PREPARATION_SHA256" \
  --confirm-private-preview-only
~~~

This rechecks the original order, exact private staged package inventory,
existing preview files, operation IDs and original preparation receipt. It
independently recomputes the original previews against the unchanged current
project. Once an actual operation changes any selected file, the complete
preparation verification is historical and will refuse a stale preflight.
Retain the original receipt separately.

Return the original preparation receipt and its independent pin to the
coordinator. The browser checks the exact selected order, package staging
inventory, expected safe relative paths, operation IDs and retained preview
pins. It does **not** independently recompute the original local preview files
or read the project. This is an operator-declared preparation report, not proof
of actual installation, client execution or deployment.

## 6. Separately approve and use existing local tools

Only after a distinct company review and authorization for the isolated
project should an operator use the existing exact installer/version tools:

- For missing-only operations, use the existing original selected bundle and
  missing-batch-plan.json with the existing explicit batch apply command and
  a new private batch journal. See NATIVE_SKILL_BATCH_INSTALL.md.
- For a version replacement, use the exact previous and following private
  package directories identified in the preparation receipt, independent
  original package pins, the original upgrade preview pin and a fresh private
  version journal. See NATIVE_SKILL_ARCHIVE_AND_VERSION.md.

There is deliberately no combined apply command. If the same preparation
includes missing and upgrade previews and the company separately authorizes
both, the missing-only batch plan depends on the full original selected
preflight. Applying an upgrade first makes that batch plan stale. Recheck
the current state and obtain a fresh preview whenever required. Each existing
apply tool performs its own exact checks and confirmations. Do not silently
reuse a stale preview. A rollback of a local file does not reverse external
business effects.

After any separately approved change, capture a new selected project fleet
audit with the original request when the frozen scope is still current, or
freeze the revised library scope when desired assignments changed.
Use the separate actual invocation and independent outcome review workflow.
A correct file inventory is only one part of implementation acceptance.

## Regression scope

~~~sh
node --test tests/js/implementation_delivery_skill_remediation.test.mjs
python -m pytest -q tests/test_native_skill_remediation_prepare.py
~~~

The local preparation tests use actual temporary project files, original
deterministic package fixtures and existing preview functions; they cover
mixed missing/upgrade preparation, changed or unsafe local states,
exact staged archive and preview checks, interruption and preservation
of all existing project files. The browser contracts cover ambiguous
predecessor matches, absent reviewed relationships, stale and unknown
audits, complete denominators, explicit decisions, private order scope,
and exact receipt structure. These are not real model or customer acceptance
tests.
