# Organization-wide reviewed skill fleet coordination

The reviewed native skill library supports multiple isolated existing AI
clients. The fleet workspace turns these declared project assignments into a
frozen, auditable rollout worklist without requiring a proprietary agent
runtime or transferring the entire library to every operator.

This is a local, opt-in coordination tool. File-byte comparisons from returned
operator artifacts are **not** actual verified client setup, invocation,
permission enforcement, deployment, task success or source-system outcomes.
Use the separate client invocation and independent outcome-verification paths
before considering production deployment.

## Freeze the declared project population

Open the existing **Reviewed AI skill library and isolated project selections**
and retain the exact reviewed native skill packages. Create opaque project
labels, choose the actual intended existing client, and explicitly assign
specific reviewed versions. See NATIVE_SKILL_LIBRARY_AND_PROJECT_DELIVERY.md.

Open **Coordinate selected project skill audits across the organization**.
Select the exact declared projects, enter an opaque fleet program ID, declared
UTC scope opening time, maximum audit age in minutes, and independently retained
scope-review record pin. The confirmation explicitly replaces the current
fleet workspace; retain needed checkpoints first.

The scope binds the exact original private library pin and the complete selected
project population. Projects without selected skills remain in the project
denominator, with no fabricated handoff. Each populated project has its exact
expected bundle, handoff and intake pins and desired file pin inventory. The
scope contains no original instruction text, private library notes or owner
labels, but its project IDs, assignment relationships and hashes remain
sensitive. Do not send the whole scope to an individual operator.

The workspace is historical as soon as the current private library pin changes.
This disables new request and bundle generation from the old scope. To coordinate
the new desired assignments, freeze a new scope with a fresh review record.
The old audit returns never automatically count toward the new scope.

## Send one purpose-limited operator request

Select one project with an authorized operator. Explicitly prepare and download
the selected read-only request; retain its request_sha256 independently.
The request contains only that project, exact expected bundle/handoff/intake
pins, desired package and file pins, and the declared scope opening minute.
No other project's assignment inventory or raw instructions is included.

If the operator needs the reviewed skill bytes, separately and explicitly export
the **PRIVATE selected project bundle**. It is the same exact original project
bundle used by the existing intake, audit, and missing-only installation tools.
Share both artifacts only through your authorized company workflow. OWG does
not transmit them, establish sharing permission, or install anything.

## Operator: read-only local capture

On an authorized local machine, independently retain the request, bundle,
handoff and intake pins. Use the existing exact skill setup tools separately
if the company approved that isolated test project. The fleet capture itself
never installs, modifies, or removes a skill.

For an isolated Claude Code project:

~~~sh
python -m shared.native_skill_fleet_audit \
  --request selected-audit-request.json \
  --request-sha256 "$REQUEST_SHA256" \
  --bundle selected-project-bundle.json \
  --bundle-sha256 "$BUNDLE_SHA256" \
  --handoff-sha256 "$HANDOFF_SHA256" \
  --intake-sha256 "$INTAKE_SHA256" \
  --operator-id operator_a \
  --project ./existing-isolated-test-project \
  --confirm-read-only-isolated-audit > returned-capture.json
~~~

For a manual client such as ChatGPT or Claude chat, omit the project path.
The existing file audit explicitly reports client_not_supported; it does not
guess a filesystem inventory. Use the existing manual client evaluation path.

The command validates the exact selected request against the original bundle
and reuses the read-only local file audit. It accesses only selected native
skill paths, does not enumerate unrelated skills or inspect settings,
and does not include raw installed file text or the local project path.
A fresh unique run ID is created for each capture, even if the exact observed
file hashes have not changed. The capture minute is taken from the local clock
at the start of the audit. It is **not** independently verified time, and the
file reads are not a transactional snapshot. Keep other writers stopped.
A backward clock change or clock preceding the declared scope opening refuses
the capture. Return the original capture JSON with independently retained
capture_sha256.

## Coordinator: retain original returned captures

Import the original capture against its independent pin. The workspace checks
the exact original scope, project request, selected package population,
desired file hashes, audit counts and current file-state declarations.
Enter the actual declared UTC receipt minute. The receipt may not precede
the operator's declared capture time.

Every new return must explicitly identify the exact previous retained return
for that project (or be its first return). Duplicate capture artifacts or run
IDs are refused. An unchanged file state may be genuinely reobserved in a
new capture; merely reimporting an old capture cannot refresh its age.
Retained capture and receipt chronology cannot move backward. The operator
label and chronology remain declarations, not authenticated identity or time.

The return ledger retains old captures, not just the currently selected
one. It does not contain raw private instruction text. Exported ledger
artifacts still contain sensitive project labels and hashes.

## Review the complete selected population

Specify a declared UTC review time and calculate a report. A current return
must not be received after that review time. The report retains the complete
frozen assignment denominator, including missing and unsupported observations:

- No returned audit: request the original project audit.
- Stale declared capture: request a new audit. Age is measured from the
  declared capture time, not delayed coordinator receipt.
- Declared exact desired file bytes: continue separate invocation, permissions,
  and outcome checks; do not infer actual deployment.
- Missing file: inspect whether the selected directory is absent and use the
  existing reviewed missing-only installer if separately authorized.
- Different file bytes: inspect the existing version before any change.
- Unexpected selected directory contents or unsafe/unreadable path:
  inspect locally without automatically repairing or overwriting anything.
- File audit unsupported: use the existing manual-client evaluation.

Filters affect the visible worklist only, never counts or denominators.
A project with no selected skills is explicitly retained in project totals
but has no assignment result. The report includes exact original returned
artifact pins and the declared age for each selection. Missing or stale
returns never count as a current declared exact file match.

## Restore and compare historical reviews

Download the minimized fleet report or explicitly retain a complete fleet
review checkpoint. The checkpoint includes the exact scope, audit ledger
and report, but not the original private library or original instruction
text. Retain the checkpoint pin independently and protect the artifact.

Restoring an active checkpoint requires the exact original current private
library and recomputes all frozen project handoff pins. A historic checkpoint
can also be selected for comparison with a following review of the same
declared fleet program. Both reports are recomputed from their declared
scopes and exact ledgers. The historical comparison does not reconstruct the
older private library unless it is separately restored.

The comparison separates assignment additions, removals and changed versions
or assignment review records from audit-state changes and new captures with
the same state. Counts do not establish causal improvement, adoption, or ROI.
An exact byte match is not a successful skill invocation or deployment.

## Bounded inventory verification

Freezing a fleet scope validates an immutable snapshot of the exact retained
library in one pass. Each distinct package archive is independently verified;
its selected archive and skill-file facts are reused across the explicitly
selected projects. Every populated project still receives the exact original
bundle, handoff and intake pins. Empty projects remain explicit. No durable
verification cache is created, and no authority or permission is inferred.

The inventory regression compares the optimized result byte-for-byte against
independently constructed individual project bundles and intakes, tests the
50-project/300-assignment limit, and exercises tampered input and asynchronous
caller mutation. An instrumented synthetic run with 12 projects and four
retained packages counted 66 digest calls on the optimized path versus 756
for separate individual bundle builds and intakes. This is a digest-operation
count, not an actual runtime, customer performance or deployment benchmark.

~~~sh
node --test tests/js/implementation_delivery_skill_inventory.test.mjs
~~~

The optional digest-count assertion is exercised when the contract harness
supplies instrumentation; normal Node tests exercise the equivalence and
validation cases without measuring digest calls.

## Limits and regression

The first local workspace supports up to 50 projects, 300 selected assignments
and 400 returned captures, subject to an 8 MiB document budget. A populated
project must fit the existing project-bundle limit. Large scopes should be
partitioned into bounded reviewed programs; there is no central database,
authenticated organization-wide operator registry or scheduled audit runner.
Nothing is persisted unless explicitly downloaded.

~~~sh
node --test tests/js/implementation_delivery_skill_fleet.test.mjs
python -m pytest -q tests/test_native_skill_fleet_audit.py
~~~

The synthetic contract tests cover exact frozen scope, purpose-limited
operator requests, complete denominators, missing/stale/unsupported states,
duplicate and superseded captures, chronology, changed assignments, checkpoint
recomputation and historical comparison. The Python filesystem tests exercise
the real selected read-only local audit capture. Actual company acceptance,
client execution and source-verified outcome quality are separate gates.
