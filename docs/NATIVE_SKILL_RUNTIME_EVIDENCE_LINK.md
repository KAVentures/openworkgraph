# Join selected company targets to the existing runtime evidence store

OWG's company implementation portfolio now connects the original
reviewed skill and selected target inventory to the existing local
automation-monitoring database. This is a read-only evidence join;
it does not create another agent runtime, monitoring store, reporting
channel or approval system.

## Explicit mapping

After freezing or restoring the selected target fleet, recompute its
report. Open **Connect selected targets to retained automation run
evidence**. Optionally read the existing local deployment inventory
with explicit confirmation. This calls the existing authenticated
local deployment portfolio endpoint and displays its retained names,
runtime labels and specification digests. Nothing is sent to a
runtime or source provider.

For every selected target request, explicitly choose either one
retained deployment ID and reviewed expected reported-spec digest
or an unmapped reason. Enter the independent mapping review digest.
You can select the deployment's current reported spec as a proposed
digest, but it is a declaration requiring independent review, not
an assertion that the spec equals the skill bytes. The exact package,
skill, company decision, target request and private binding digest
remain associated in the mapping.

A single retained deployment cannot be assigned to multiple selected
targets in this scope. If it aggregates multiple projects or skills
and the actual run scope cannot be independently disaggregated, use
the reviewed shared-runtime-cannot-disaggregate reason instead.
Mapping does not prove that the local deployment ID refers to the
actual target or that its reports accurately identify an executed
skill version.

Set a half-open reported-start UTC minute window. The start must be
at or after the issued minute of every mapped target request; the
end is exclusive and no later than the declared mapping review.
The mapping review cannot be later than the current company release
review. The window can include periods after the original declared
release expires for explicit historical investigation. This is not
a retrospective claim about actual authority during that period.
The selected window is bounded to one year.

Freeze the complete mapping and retain its exact independent digest.
Every selected target assignment has an explicit mapping disposition.
Unselected target population remains unknown.

## Read the complete local retained run population

Select one mapped target, explicitly consent to the read, and click
**Read complete selected local run evidence**. The client calls the
existing authenticated run-evidence search endpoint. The POST
request is a read-only query; it does not import a report or create
a task. It selects the complete half-open start window with no
status, step, run-ID or attribution filter.

The first page pins the retained run population digest. Subsequent
pages use that exact population pin. The client validates page
offsets, expected page lengths, matching run and step counts,
status partitions, reported specification attribution, exact
microsecond ordering, run references, and the complete row
denominator. A changed population, inconsistent page or over-budget
result rejects the entire collection without retaining a partial
snapshot. A collected zero-run window remains distinct from an
uncollected mapped target.

The local evidence budget is 2,000 runs per selected mapped target,
100 runs per page, and 10,000 retained runs across selected snapshots.
The existing monitoring store may retain more. Narrow the declared
window and freeze a separate reviewed mapping rather than silently
truncate the denominator.

Download each original private snapshot and retain its independent
digest. The snapshot retains original run identifiers, reported
times, spec digests, status, reported outcome flag, step count and
the exact retained run digest. It does not retain deployment names,
activity labels, source contents or raw step contents. Run IDs and
the associated project/target mappings are sensitive company data.
Keep these files local or use authorized company channels.

A snapshot may be imported into the same exact mapping using its
independent digest. The imported artifact is revalidated against
the full retained row population; local reconstruction is not an
independent attestation of the source server. To collect an updated
population, first retain the old original separately, explicitly
remove it from the draft, and repeat the complete read.

## Drill down into exact retained reports

Select a private retained snapshot and inspect its run references.
Filter by reported status and use the exact run digest to read an
individual retained run from the existing local monitoring store.
The endpoint checks the expected run digest. The client also checks
that the selected reported metadata and step count match its original
snapshot. If the run changed or was removed, the read refuses;
recollect the original complete window. Reported activity and step
labels are displayed as text only and not included in the exported
minimized coverage report.

## Reconcile runtime and target evidence separately

Recompute the original target fleet report, then explicitly compute
the complete runtime coverage report. Each row preserves the
original target/release lineage, current selected-file observation
state, mapping disposition and retained run snapshot coverage.
Reported specification counts distinguish reviewed expected spec,
other spec and unknown spec. Status partitions and outcome flag
counts are separate. A reported start at or after the original
declared release expiration is visible without implying that an
unauthorized action occurred.

The report includes the original complete assignment count and
separate selected/mapped/collected target counts. Known retained
run counts are only for successfully collected snapshots; other
populations are unknown, not zero. Run reports are not unique
business cases, actual skill invocations or verified successful
business outcomes. Different deployment reads are not one atomic
cross-deployment database snapshot.

A matching selected local file and matching reported specification
digest still do not establish which executable or instructions
actually ran, whether all runtime reports are retained, whether an
external decision was enforceable, or whether the reported business
outcome is true. Use existing R18 analytics and independent
source-based outcome verification for those distinct questions.

The panel never launches a client, contacts a provider, changes
configuration, imports reports or grants execution permission.
All reads are user-triggered, through the existing authenticated
same-origin monitoring API, and local review files are exported
only on explicit request.

## Regression

~~~sh
node --test tests/js/implementation_delivery_skill_runtime_link.test.mjs \
  tests/js/implementation_delivery_skill_target_fleet.test.mjs
python -m pytest -q tests/test_implementation_delivery_routes.py
~~~

The synthetic contract tests cover complete multi-page retrieval,
population change, invalid filters, row and count mismatches,
duplicate references, exact time boundaries, explicit unmapped and
missing observations, and original fleet lineage. The production
browser exercise additionally creates a temporary synthetic
101-run report in the isolated local monitoring store, uses the
actual dashboard and authenticated search endpoint to collect two
pinned pages, checks exact run detail and coverage, and removes the
fixture. No real deployment or business outcome is claimed.
