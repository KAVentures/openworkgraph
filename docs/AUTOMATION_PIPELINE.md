# Automation pipeline

Roadmap #326 F4: a local counterpart to UiPath Automation Hub. It is a reviewable list of
candidate automations with explicit states, an ease questionnaire, an impact estimate based
only on your own assumptions, and a recorded history. It appears as the "Automation
pipeline" card on the Activity tab.

## States

`idea → assessing → approved → implemented`, with `rejected` and `on_hold` along the way:

| From | Allowed moves |
|---|---|
| idea | assessing, rejected, on hold |
| assessing | approved (only after an assessment), rejected, on hold |
| on hold | assessing, rejected |
| approved | implemented, on hold |
| rejected | idea (reopen) |
| implemented | — |

Every move is kept in the history with its time and optional note (the last 100 entries).
Every change must send `expected_revision`. A stale edit is refused with HTTP 409 instead of
overwriting someone else's change.

Saving an assessment on an **approved** idea returns it to **assessing**. A fresh
approval must review the new assumptions before the idea can become implemented.
The state change, previous and new assessment, and revision are saved atomically
in the bounded history. New approvals also retain the assessment they reviewed;
expand **Assessment at this decision** to inspect it. This remains a local review
decision and never grants execution permission. Legacy history entries remain
readable; historical assessment snapshots that were never stored are unknown.

## Assessment and priority

- **Ease (0–100):** five questions answered from 1 to 5 (decisions follow clear rules, inputs
  are structured, the process rarely changes, inputs arrive digitally, exceptions are rare).
- **Modeled hours per month:** cases per month × minutes per case × eligible share ÷ 60, using
  only the numbers you enter.
- **Quadrant:** quick win (ease ≥ 60 and ≥ 20 h/month), major project (high impact, lower
  ease), fill-in (high ease, lower impact) or deprioritize. The thresholds are returned with
  every result.
- A compliance-review flag can be recorded.

For costs, payback and comparing implementation options, use the opportunity scenario
calculator ([PROCESS_OPPORTUNITY_REVIEW.md](PROCESS_OPPORTUNITY_REVIEW.md)).

## Boundaries

- "Approved" records a decision in this local list only. `execution_authorized` and
  `approval_authorizes_execution` are always false. Nothing is run, built, sent or published,
  and no process model changes.
- Modeled hours are not measured savings (`savings_claimed: false`).
- Data stays on this computer in `automation_pipeline.sqlite3` (owner-only permissions), with
  at most 1,000 ideas. Deleting an idea removes it.
- The CSV export prefixes cells that start with `=`, `+`, `-` or `@`, so spreadsheets do not
  run them as formulas.

## Planning and portfolio

Each idea can carry planning, saved with its revision (stale edits are refused) and
recorded in its history:

- **Owner** and **team**: labels the reviewer types. They are not verified people and grant
  no access.
- **Budget**: an amount, an ISO currency code and whether it is an *estimate* or an
  *approved budget*. Budgets are never converted between currencies.
- **Target quarter** (`YYYY-Qn`).
- **Depends on**: up to 20 other ideas in this list. Unknown ideas, an idea depending on
  itself and cycles are refused. An idea can be marked *implemented* only after every idea
  it depends on is implemented, and an idea others depend on cannot be deleted until the
  dependency is removed.

*Show portfolio by team and owner* rolls the list up per team and per owner: ideas by state,
budgets totalled per currency and basis (rejected ideas excluded), modeled hours, the open
ideas waiting on a dependency, open ideas per target quarter and how many ideas have no
planning yet. The CSV export includes the planning columns.

## Budget-constrained portfolio scenarios

The [budget scenario planner](AUTOMATION_BUDGET_SCENARIO.md) evaluates selected opportunity combinations against a single budget currency/basis, explicit reviewer priorities and prerequisite closure. It does not sum benefits or approve implementation.

## Quality, adoption and conditional value

The [quality and adoption benefit review](AUTOMATION_QUALITY_BENEFIT.md) extends existing implemented-idea measurements with explicit case denominators, review-effort accounting and conditional costs. Quality gates remain separate from financial arithmetic, and no verified savings or implementation approval is inferred.

## API (dashboard session only)

`GET /v1/automation-pipeline[?state=]`, `POST /v1/automation-pipeline`,
`GET /v1/automation-pipeline/{id}`, `POST …/{id}/assess`, `POST …/{id}/transition`,
`POST …/{id}/planning`, `POST …/{id}/delete`, `GET /v1/automation-pipeline/portfolio`,
`GET /v1/automation-pipeline/export.csv`.

## Exact saved-process links

Open a saved local process and choose **Add saved revision to automation pipeline**.
The server resolves that immutable revision and checks its content hash before
creating an idea. It records only the local workflow ID, revision and content
hash alongside the idea; source observations, case identifiers and process rules
are not copied. Unsaved editor changes are excluded. Manually entered source
references remain descriptive strings and cannot assert a resolved link.

The idea shows whether the pinned process still exists and is current, and can
reopen the exact linked revision. Refreshing status is read-only. Approval and
moving to implemented recheck linked revisions on the server; a changed, deleted,
replaced or uncheckable process refuses the decision. To use a different revision,
open it and create a new idea. Existing ideas and assessment history are not
silently rebound or rewritten. Approval history retains the selected reference.

Checks are point-in-time local catalog reads, not an atomic transaction spanning
both stores or continuous monitoring. Source changes can occur after a check;
later decisions check again. They do not verify independent review, business
outcomes, policy, tool grants or deployment readiness. Legacy ideas keep their
existing behavior. This is the process-to-opportunity part of #370 M0/R5, not yet
full log/cohort → project → execution → independently verified receipt lineage.

Dashboard-session-only APIs: `POST /v1/automation-pipeline/from-process` with
`workflow_id`, `revision` and `content_sha256`, and
`GET /v1/automation-pipeline/{id}/process-status`. Both are no-store.

## Tracked agent project exports

An approved or implemented idea with an exact current local process link can
**Download tracked agent project**. The server checks the idea revision and
linked process before generating, and checks the process again afterward. A
stale edit, changed/deleted/replaced process, failed source check, unapproved
idea or descriptive-only reference refuses a new export.

The download uses the existing SDK generator. Its specification, executable
files, disabled mappings and separate customer-intent/permission requirements
are unchanged. The additional `opportunity.lineage.json` names the idea and its
revision, exact process reference, specification digest, generator archive
digest and project ID. It grants no execution or design-review authority.

Only references, digests and the first export time are retained in the existing
local pipeline database, at most 50 distinct artifacts per idea. Identical
exports reuse the same record; a generator change produces a different artifact
identity even if the specification is unchanged. The archive itself is not
stored. Deleting the idea deletes these records; downloaded copies remain
outside OWG. A failed generation records nothing. Historical artifact metadata
remains after reassessment or source deletion, with current-revision/source
status reported separately. Exporting never changes the idea's revision/state.

This proves which bytes were generated for a selected local decision. It does
not prove deployment, customer execution, testing, causal benefit or business
outcomes. Checks are point-in-time, not a transaction across both source stores.
Run reports, per-run specification attribution and run-bound source checks are described below.

Dashboard-session-only APIs:
`POST /v1/automation-pipeline/{id}/agent-project` with `expected_revision` returns
the ZIP and `X-OWG-Project-ID` / `X-OWG-Archive-SHA256` headers;
`GET /v1/automation-pipeline/{id}/projects` lists bounded metadata. Both are
no-store. The server serializes local idea edits while exporting and rechecks
source identity; a later source change cannot revoke copies already downloaded.

## Project to imported-report links

**Review imported run reports** explicitly links a recorded project to a
selected local monitoring deployment. Both the attached design's hash and the
retained report specification hash must match the project's exact specification.
An unhashed report, unattached design, different specification or unavailable
monitoring store refuses the association. Matching names, times or activity
sequences are never substituted for these hashes.

The pipeline stores only project/deployment identifiers and the first link time,
at most ten links per project. Repeating a link preserves that time. Reading
links rechecks current monitoring metadata in one bounded query; deletion or
mismatch becomes unavailable/mismatched, never a silent replacement. An explicit
remove action deletes only the link. Deleting an idea deletes its projects and
links, while monitoring reports and downloaded archives remain separate.
Historical projects can be associated with their historical reports after idea
or process changes; this records historical evidence and grants no current
approval or execution authority. Optimistic idea revision checks still apply.

These are **reported specification associations**. A retained hash claim does
not establish per-run attribution: monitoring deployments may also contain
unhashed legacy runs. Neither successful runs nor reported `verified` outcomes
become independently verified execution, business outcomes, deployment or savings.
Those claims remain false in every link response. Independent source receipts
and real customer acceptance remain open in #370.

### Per-run specification attribution

Each imported run keeps the specification hash its own report declared. A
deployment can therefore hold runs that reported the project's exact specification
alongside legacy or unhashed runs, and link and journey responses count them
separately (`runs_reporting_specification_count`, `unhashed_run_count`). Runs
imported before this was recorded stay unhashed; nothing is inferred from names,
times or activity sequences. `per_run_attribution_verified` stays false: this is
what each report declared, not verified execution of those bytes.

Dashboard-session-only, no-store routes:
`GET /v1/automation-pipeline/{id}/project-reports`,
`POST` to the same path to link, and `POST …/project-reports/unlink` to remove.
Mutations require `project_id`, `deployment_id` and `expected_revision`.

## Explicit source-state check downloads

**Check selected source state** selects a recorded project, one source-state
expectation confirmed in its exact saved process, and an already-observed
normalized `owg:r:` reference. A separate checkbox confirms this exact source
read and receipt download; changing the record/expectation/project clears it.
No source read occurs when opening the controls or listing export metadata.
Existing provider opt-ins, authorized source access, retained observation,
identity completeness and receipt freshness remain enforced by the existing
`source_operation_receipt` adapter. Confirmation does not enable any source
setting or recording. Unknown/refused source data remains unknown.

Optionally choose one **reported run**. Only runs from report links of this
project whose deployment still matches its specification, and whose own report
declared that exact specification hash, are offered (the 50 most recent). The
server checks this again before and after the source read. The document then
carries a `run_reference` (deployment, run ID, reported status and times, and the
run's declared hash) with `association_basis`
`user_selected_project_run_expectation_and_exact_observed_record`. Run steps and
reported outcomes are not included. The run–record relationship is still chosen by
you, and `reported_run_case_identity_verified` stays false.

The JSON download binds that source check to the selected idea/project/process
and specification hash. Its receipt verifies at most a provider-defined
operational state at the indicated time. The relationship to a reported run or
business case is user-selected, and is not verified. Agent causality, artifact
execution, business objectives, customer outcomes and execution authorization
are not established. Historical saved goals can be checked; source state may
change immediately afterward. The existing catalog check-outcome API is unchanged.

Only the export ID, project ID, idea revision, time and document SHA-256 are kept
in the existing pipeline database (at most 50 records per project). Receipt
bodies, observed-record references, selected operations and verified-state values
are not stored. Export history never rereads a provider. Deleting the idea clears
this metadata; downloaded files are separate user-controlled copies. An exact
same document reuses metadata. The cap is checked before any source read.

Database locks are released across the external read. The idea revision, project
and pinned model are checked again before an export record is committed. A stale
or deleted context discards the new export; it cannot undo an already authorized
in-flight read. The checksum records bytes generated for a requested check, not
successful file delivery, current provider truth or proof of execution.

All APIs require the local dashboard session and use no-store responses:
`GET …/{idea}/projects/{project}/source-check-options` and `source-check-exports`,
and `POST …/source-check-export` with `expected_revision`, `terminal_activity_id`,
`expected_operation`, `resource_ref`, `source_read_and_export_confirmed:true` and,
optionally, `run_reference: {deployment_id, run_id}`. The options response lists
`attributable_runs`.
The POST returns the JSON document with `X-OWG-Source-Export-ID` and
`X-OWG-Document-SHA256`. These digests are local provenance, not public signatures.

## Read-only evidence journey

**View evidence journey** shows the exact saved-process reference and its current
availability, the opportunity revision, recorded project specification/ZIP hashes,
explicitly linked reported specifications and source-check export metadata in one
place. Choose a project to inspect its branch of the journey. Report availability
and specification matches are checked afresh; historical idea revisions remain
labelled historical. Refresh after a source or link changes.

`GET /v1/automation-pipeline/{idea}/journey` requires the local dashboard session
and returns a no-store projection of the existing bounded registries. The idea
store is read in one snapshot; process and monitoring stores are checked
separately, so the response is not an atomic cross-store snapshot and cannot
authorize a decision. It neither creates associations nor reads a provider.
An idempotent project index upgrades existing source-export metadata so one
idea's lookup does not scan unrelated export history.
Unrelated reports, report steps/outcomes, source-record references and receipt
results are excluded. Source-check counts, last export time and document digest
record that a document was produced, not that its contents verified an outcome.

Legacy processes without a recorded discovery reference show dataset/cohort
origin as unlinked. Processes saved with a [local discovery snapshot](PROCESS_DISCOVERY_PROVENANCE.md)
show its source/selection digests, coverage and current/advanced/unavailable
status; actual filter values remain excluded from the journey. An opaque
reference is a user-selected association, never independently verified derivation.
A reported specification match
does not prove artifact execution, individual run/case attribution, agent
causality or business outcomes. This view connects the existing local segments;
it does not fill those evidence gaps or create a second evidence store.

## Realized value

Approved and implemented ideas have a *Realized value* section. Record measurement periods:
a **baseline** that ends before the idea was implemented, and **after** periods that start on
or after the implementation date (an idea must be implemented first). Each period gives its
dates (at most 366 days, never in the future), the cases handled and either minutes per case
or total hours, plus where the numbers came from (entered, time tracking, a system report or
an event log, with an optional reference). At most 48 measurements per idea; deleting the idea
deletes them.

The report normalizes each period to a 30.44-day month and compares baseline with after:

- **minutes per case** before and after, and what that difference is worth in hours a month
  at the after volume, next to the hours the assessment modeled (with their ratio);
- **total hours a month** and **case volume** before and after, with a range when there are
  several periods.

Per-case effort separates an effort change from a volume change: total hours can rise because
more cases arrived even when each case got quicker. An observed difference between periods is
not proof that the automation caused it (`causal_effect_claimed: false`); volume, staffing and
seasonality can contribute. No money is estimated and ideas are never added together.

`GET …/{id}/realized-value`, `POST …/{id}/measurements`,
`POST …/{id}/measurements/{measurement_id}/delete` (dashboard session only).


### Reconcile an original source-check download

Open the same idea and exported project, select **Check selected source state**,
then **Review a previous download**. Select the unchanged original JSON file
(up to 64 KiB). OWG compares its exact byte digest with the retained export
metadata before parsing the receipt. Reformatting or altering even whitespace
will fail the comparison; a file from another project is also refused.

The dashboard distinguishes the historical reported operation result from the
current idea revision, the retained process expectation and, if selected during
export, the locally retained run snapshot. Changed or unavailable associations
are explicitly reported. A matching checksum proves consistency with the
locally retained export, not independently authenticated provenance, current
provider state, run/case identity, agent causality or business success.

The dashboard-session-only POST
`/v1/automation-pipeline/{idea_id}/projects/{project_id}/source-check-review`
accepts the original JSON bytes. It returns minimized historical status and
local association checks, without returning the receipt or record identifier.
No provider read, execution, persistence of the supplied document, or durable
review occurs. Use a separately consented fresh check for current source state.

The source-check review also distinguishes a matching historical expectation from the latest saved process status. An old pinned expectation may still exist even after a newer revision removes it; that does not make the old design current. Current design and run status are local snapshots, not a cross-store transaction.

## Derive effort from retained event logs

[Retained-log effort measurements](AUTOMATION_RETAINED_EFFORT.md) preview an exact case-start cohort using a reviewed additive event attribute, refuse incomplete or shared effort evidence and record a pinned measurement in the existing benefit store. Elapsed case time is never treated as labor effort.

### Optional scenario analysis

The startup setting `OWG_DISABLED_LOCAL_MODULES=pipeline-analysis` removes
the optional portfolio budget/resource planning, overlap/readiness and
dependency reviews, quality/adoption scenarios and investment analysis
endpoints, including investment stress review. Their dashboard controls
are hidden. The opportunity register, portfolio summary, export, retained
measurements, project/source review and deletion remain available. No
retained object or authorization is changed. The shared dashboard scripts
remain available; they are not a substitute for the server route boundary.
