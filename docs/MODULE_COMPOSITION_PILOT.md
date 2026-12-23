# Module composition and local usage pilot

This is an incremental migration, not a replacement dashboard or new permission
system. Preserve the existing route ordering, handler checks and all legacy MCP
clients. The current inventory owns local event-log route groups and agent
procurement routes, focus reporting, time allocation, offline declarations,
communications mining and automation monitoring. Other event-log surfaces, process intelligence, SAP, ServiceNow,
Gateway and hosted MCP still require separate inventory and migration.

## Inspect the registry

Run `python -m server.module_registry` from the repository. It generates an index
of the declared first-party router modules, associated dashboard assets, docs,
tests and any owned MCP tools. [The checked-in index](MODULE_INDEX.md) is a
navigable copy. Regenerate it with `python -m server.module_registry --write`;
`--check` and the manifest tests detect stale documentation. Existing detailed
topic paths are intentionally preserved. Ownership validation fails for duplicate or conflicting
claims within the migrated inventory. The registry returns validated routers;
only the existing secure-app composition root includes them in the application.
Existing authentication stays in the original handlers and middleware. No
third-party code is loaded from manifests. The architecture budget is unchanged.

A module disable switch is supported only after its complete exposed local REST,
dashboard, MCP and background-task surfaces have been inventoried and tested.
Hiding a tab or omitting a router is not a security boundary. Do not delete
existing functionality during migration.

## Opt-in local counters

Counters are disabled by default. A pilot operator may explicitly set
`OWG_MODULE_USAGE_DB` to an absolute path for a separate, local counter database
in an existing private directory, then restart the local server. Never point it
at the work evidence database or a shared/cloud-synced path. Unsetting it stops
collection. Delete the counter database to reset counts once collection stops.

The module metric counts only 2xx local API responses associated with the
migrated, static router templates. The persisted schema contains only fixed
module keys, allowlisted tool names and integer counts. It does not contain paths, arguments, case IDs, timestamps,
account identifiers, agent prompts, content, or user identities. No automatic
upload, telemetry SDK or remote endpoint is introduced.

To inspect the aggregate before voluntarily sharing it:

    python -m server.module_usage --db /absolute/private/path/module-usage.sqlite

This prints a small JSON report locally. It is not a measure of active users,
tab opens, individual performance, successful business tasks, or unique MCP
calls. Polling, retries and different workloads can bias the counts; failures
to write the optional database may undercount. Never use these counts to rank
employees. Optional MCP tool groups still need separate
fixed-label instrumentation; organization aggregates require a
separate reviewed privacy-floor and disclosure policy.

## Follow-on acceptance

- Inventory complete feature surfaces before adding runtime disable switches;
  test disabled routes, tabs, tools, jobs and direct access.
- Generate documentation navigation from manifests and progressively replace
  script-to-script dashboard coupling, preserving existing behavior.
- Keep the existing 22-tool compact MCP and index; expose optional modules only
  through supported client discovery without widening permissions.
- Extend the existing reviewed three-arm product-value evaluation rather than
  duplicate it; require actual model runs, frozen source state, independent
  review, paired success and safety, and explicit effort metrics.

## Counter-store hardening and MCP reports

Use a fresh filename for unmarked databases: v2/v3 refuse unrelated SQLite databases (including the
evidence database) and existing unmarked v1 pilot stores. If a v1 pilot was
already used, export its totals with the earlier reader before selecting a fresh
v2 file. On POSIX, the counter file must be owner-only; choose a private local
directory on all platforms. Do not place it in a shared or synchronized folder.

The existing authenticated local MCP audit endpoint contributes a separate
count of explicitly successful reports for the fixed 22 compact tool names.
No new MCP tool or endpoint is introduced. Tool arguments, client labels,
timestamps, response rows and byte counts never enter the persistent counter
store. An audit report is not an independently verified execution receipt;
polling, retries, incomplete instrumentation and spoofed reports from a
privileged local client can bias these totals. Do not combine tool counts and
API counts as if they were distinct user sessions. Optional module tools and hosted MCP still require separate instrumentation.

## Dashboard lifecycle and interaction measurement

The seven inventoried dashboard cards register their existing build functions
through a shared lifecycle registry, preserving their original script order,
DOM-ready behavior, standalone test fallback and existing security checks.
The manifest publishes fixed card and panel mount points. This is not yet a
fully isolated plugin loader: legacy globals and cross-card dependencies
remain. Focus Report, Time Allocation, Offline Work Declarations and Communications can be disabled at startup.

For opted-in pilots only, the browser reports the first trusted click on an
interactive control inside each visible registered card per loaded page.
This counts deliberate module interactions, not tab opens, time spent, page
views, successful tasks or unique users. Programmatic events, passive card
rendering and polling do not count. The dashboard-session-only endpoint
accepts fixed module identifiers and no body or query parameters. It does
not accept AI bearer authorization. The separate v3 aggregate table holds
only module keys and counts; marked v2 stores migrate transactionally on the
next successful write, preserving previous totals. Read-only export of a
v2 store does not modify it.

After a successful interaction report, the card offers an optional **Was
this useful?** question. A trusted Yes or No click sends the fixed header
`X-OWG-Utility` with `helpful` or `unhelpful` to the same local endpoint.
This increments only that response counter. No free text, event identifier,
timestamp or link to a particular interaction is recorded. Ignoring the
question records no rating. The browser allows one response per card per
loaded page. Reloads and authenticated clients can submit more responses.

The first accepted rating adds a v4 table transactionally. The local report
then includes `reported_dashboard_utility` with helpful and unhelpful counts
for each responding module. Existing interaction, API and MCP totals remain
separate. Older readers reject the v4 database, so use the current CLI to
inspect it. Unsetting the environment variable and restarting stops collection.

Report both counts and the number of submitted responses. Silence is unknown.
These voluntary responses are self-selected and can repeat. They measure
reported usefulness, without establishing business outcomes, unique users
or a representative adoption rate. Keep these local counters separate from
company reporting and do not publish low-volume breakdowns.

To fully modularize the dashboard, inventory global dependencies, move module
layout and event handling behind explicit interfaces, and test the original
screens before moving scripts or enabling feature switches.

## Local module disable pilots

By default every existing module remains enabled. To disable the local Focus
Report feature, set `OWG_DISABLED_LOCAL_MODULES=focus-report` before starting
the secure local server. Its API and script routes are not mounted; its script
and mount point are omitted from the dashboard, and dashboard usage reports
for it are rejected. No evidence is deleted or capture behavior changed.
Restart without the setting to re-enable it.

Time Allocation and Offline Work Declarations have the same opt-out seam.
Combine supported keys with commas, e.g.
`OWG_DISABLED_LOCAL_MODULES=focus-report,time-allocation,offline-work-log`.
Static script URLs are declared in the manifest and omitted by the existing
composition root. Offline declaration retention and deletion continue even
when its UI is disabled. Time Allocation's report and CSV routes are both
removed, but retained evidence is untouched.

This setting is intentionally not a general privacy or authorization policy:
it disables specified local product surfaces, not underlying evidence or
other permitted ways to read it. Other modules are rejected rather than
partially disabled until their routes, dependencies, background work, MCP and
Gateway surfaces have been assessed. The setting is read once at startup.

## Additional route and lifecycle inventory

Automation Pipeline now participates in local router ownership, dashboard
lifecycle and the existing opt-in fixed-label counters. Its project,
portfolio and nested review endpoints retain their original ordering and
owner-session checks. It is not disableable yet: other features refer to
saved projects. The dynamically loaded investment, scheduling and source
review scripts are now included in its explicit auxiliary route inventory.

Communications' standalone response-comparison page and its two scripts are
explicitly listed as auxiliary static routes, and the registry validates
that the owning router actually provides each GET endpoint. The separately
loaded sensitivity assets are now also inventoried through the nested
communications router. All six inventoried GET assets disappear with the
primary router when the communications local surface is disabled. The existing hourly/startup
history maintenance now invokes the communications review store's own
expiry routine, independently of dashboard access. This does not change
the separately acknowledged retention period or make the store part of
ordinary recorded-history deletion.

When an explicit server module inventory is present, the dashboard lifecycle
registry refuses registrations absent from that inventory (including stale
cached scripts). The server maps companion script URL stems to enabled
manifest owners. For example, only `event-log-simulation` can register
`simulation-report-compare`. The registry snapshots this mapping at startup
and checks it before installing a callback or observer. Changing the bootstrap
object later cannot enable a disabled companion or opt into usage reporting.
Standalone test fixtures without the inventory retain their
prior fallback. This is a presentation safeguard, not an access-control
boundary; backend authorization and route omission remain necessary.

The composition root also checks that no exact API method/template or
explicit static route claimed by a disabled module remains registered after
all secure-app route imports. Tests cover accidentally mounted routes and
combined disabling of all four supported modules. This detects duplicate
registration of known endpoints; it does not prove that unlisted aliases,
other process entrypoints or alternate data-access paths are absent.

Communications can now be disabled with
`OWG_DISABLED_LOCAL_MODULES=communications`. Its local analysis/review APIs,
primary card, response comparison page and sensitivity assets are omitted.
Previously imported intent event logs and manually recorded pipeline ideas
remain accessible through their own features. Saved taxonomy and unexpired
review data are not deleted by disabling; scheduled expiry continues. To
purge or inspect retained review data using the existing dashboard controls,
re-enable Communications first, or turn off review-example storage before
disabling it. This is a local product switch, not a global data-access policy.

Automation Monitoring's incident batch and run-concurrency scripts are now
inventoried and validated as auxiliary endpoints. Its signed producer report channel is not a dashboard-only surface.
The following split makes dashboard disabling independent of transport.

The bounded JSON reader is now a feature-neutral local HTTP adapter
(`server/route_json.py`). Automation Monitoring, nested incident/concurrency
routes and Automation Pipeline no longer import Event Log's private HTTP
parser. Event Log retains the compatibility alias for remaining callers.
Content-type and strict duplicate/nonfinite JSON checks are unchanged;
the size cap is enforced while reading the request, rather than only after
buffering the entire body. Tests cover chunked overflow, strict and legacy
parsing and previously buffered requests. Existing domain-level dependencies
on imported event logs remain intentionally intact.

## Separate monitoring and signed report transport

The optional Automation Monitoring surface now owns only its dashboard,
manual report imports, deployment analysis and incident review. A distinct
always-available module, automation-report-channels, owns signed ingestion
and owner-only channel creation, listing, rotation and revocation. Existing
URLs, API-token checks, HMAC verification, replay semantics and retained
stores are unchanged. Existing channels need no migration.

Set `OWG_DISABLED_LOCAL_MODULES=automation-monitoring` to omit the local
monitoring dashboard and its API/static routes. Existing signed producers
continue to submit reports; the channel-control API remains owner-only.
To manage channels with the normal UI, re-enable the monitoring module.
This setting is not a stop-recording or data-deletion control. Revoke
channels explicitly to stop their submissions. Historical module counters
are not rewritten; new channel API successes use the separate fixed
automation-report-channels label.

The manifest now declares required enabled local surfaces. Startup refuses
unknown/cyclic dependencies or an enabled module whose required surface
is disabled. These are explicit local HTTP dependencies, not an exhaustive
Python import graph or an authorization contract. The channel transport
itself cannot be disabled by this pilot, and no existing producer is
stopped or reconfigured automatically.

## Procurement transport and workforce boundaries

The local procurement surface is now composed from three separately owned
routers: exact-revision review/journal operations, write-only monitoring
producer intake and workforce governance. They share the original bounded
envelope reader and dashboard-session guard without importing another
feature's router. Existing URLs, operation names, authorization and data
stores are unchanged. Producer authentication still precedes body parsing
and browser-origin requests are refused. Workforce exchanges still require
an explicit dashboard operator, and existing deletion/revocation controls
remain available. The manifest declares the review surface's dependency on
producer transport. None of these three surfaces is disableable yet:
retained controls and the process catalog's shared UI require further
separation. No scheduled review, producer grant or consent is changed by
the refactor.

The Automation Pipeline inventory covers its primary dashboard script and
all five transitively imported static JavaScript endpoints (investment
stress, deadline schedule UI/calculation/windows, and project source cohort).
The actual HTTP test verifies their content type and reachability, and a
source-contract test checks that literal static/dynamic imports match the
manifest. This is a fixed first-party inventory, not a general JavaScript
dependency analyzer. Pipeline remains enabled while other product surfaces
refer to its retained projects.

### Optional procurement analysis

Set `OWG_DISABLED_PROCUREMENT_ANALYSIS=1` before restarting the local
server to disable optional exact-revision comparisons, trial designs,
selection, cost, rollout, deployment and router analysis operations.
The shared process-catalog dashboard hides those choices using the same
server-supplied fixed operation inventory. The HTTP handler rejects
disabled operations before reading documents. Every operation must be
explicitly classified; startup rejects unclassified or duplicate entries.
Retained journal list/detail/forget, scheduling, producer grant/revoke,
finance, corroboration and source-binding operations remain available with
their existing authorization. Workforce governance and the native producer
transport are unchanged. This is a granular product switch, not full
module disabling, an AI permission, or a pause to ongoing monitoring.

## Optional pipeline analysis module

The retained Automation Pipeline remains available to other features.
Its read-only budget and resource scheduling, benefit overlap/readiness,
dependency risk, quality/adoption and investment scenarios now belong to
a separate `pipeline-analysis` router. Set
`OWG_DISABLED_LOCAL_MODULES=pipeline-analysis` before restarting to omit
these HTTP endpoints and hide their controls in the shared pipeline card.
The mandatory retained opportunity, measurement, project/source links,
CSV export and deletion surfaces are unchanged. Static helpers remain
servable with the shared card (they do not independently execute analysis).
This is a narrower feature switch, not deletion, source permission or
a general disable of the retained pipeline. The manifest declares its
dependency on the retained pipeline; the secure composition root mounts
the fixed analysis routes before the retained idea-ID catch-all.

## Event-log process model review boundary

Eleven stateless PNML verification, acceptance, mutation, release,
language-comparison, test-generation and model-conversion endpoints now
belong to the separate `event-log-model-review` manifest and router.
The secure app mounts their original fixed URLs before the retained
event-log router. The existing dashboard-session check, streaming input
bounds, framing, status codes, and no-store responses are preserved.
The module has no new retained store, background task or MCP grant.
The shared event-log workspace still provides its controls; therefore
the new surface is not yet a startup-disable target. Tests assert exact
route ownership and owner-session refusal across every extracted endpoint.

## Event-log file preparation boundary

Six explicit file preparation endpoints (XLSX, SQLite, OCEL SQLite, JSONL,
Parquet and timestamp preview) now belong to the separate
`event-log-file-preparation` manifest. The existing URLs and conversion
limits remain unchanged. The retained import, sample storage, mapping
reuse, expiry and deletion endpoints remain in the workspace.
Temporary spooled inputs are closed as before; no retained log is created
by the converter. All six endpoints now recheck the owner session before
returning conversion results, including when a long conversion overlaps
session revocation. Timestamp preview enforces its existing 256 KiB cap
during streaming. The shared import UI remains enabled, so this is not
yet a startup-disable target. Tests exercise exact ownership, unauthorized
requests, successful responses, session revocation and preview size limits.

All eleven stateless process-model review endpoints also revalidate the
owner session immediately before returning a successful result. Regression
tests use synthetic framed input and stubbed computations that revoke the
session while running. They verify the result is withheld, not that running
computation is interrupted or that transport is transactionally synchronized
with revocation. No domain calculation or storage policy changes.

## Event-log scenario simulation

Six existing calibration, what-if, portfolio, capacity-grid, temporal
sensitivity and validation endpoints now belong to
`event-log-simulation`. The manifest declares its dependency on the
retained event-log surface. Existing paths, parameter constraints, body
limits, domain calculations and error mapping remain intact. All six
handlers recheck the owner session before returning a successful result.
This withholds a result after detected session revocation; it does not
cancel running calculations or make authorization transactional with
HTTP transport. The shared dashboard remains enabled, and this surface
is not yet independently disableable. Tests cover exact ownership, strict
JSON validation and authorization before and after synthetic computations.

## Object-centric review boundary

Ten review and evidence-export API endpoints and two standalone replay
assets now belong to `event-log-object-review`. Retained rule-set
management remains in the event-log workspace. All JSON results recheck
the dashboard session before release; the existing temporary CSV cleanup
on successful transmission or failed session checks is preserved.
The registry now validates auxiliary-only standalone assets without
requiring an invented dashboard card. The replay page's security headers
are unchanged. Tests cover ownership, authorization, session revocation
and temporary export cleanup. This module depends on retained event logs
and is not independently disableable until shared UI isolation is ready.

The retained workspace and four extracted event-log adapters now delegate
the same dashboard-session scheme/token check to `server/event_log_http.py`.
Each adapter still passes the existing live validator; it does not cache
authorization or introduce a new grant. The helper is independent of
feature routers, and tests preserve the previous error and token parsing
contract.

## Cost-model management and analysis

Six existing saved pricing-model and process-cost endpoints now belong to
`event-log-cost-review`, with an explicit retained-log dependency. The
existing save and deletion controls are preserved and remain enabled.
Every successful result rechecks the owner session before release; saving
also rechecks after reading the submitted document and before calling the
write service. A session revoked during an already-started write can still
leave the write committed; the response fence is not a transactional rollback.
The existing no-store response and domain error mapping are now shared by
the retained workspace, simulation, object review and cost review adapters,
with no feature-router imports or change to conflict precedence.
Tests cover exact ownership, authorization, pre-write revocation and
response withholding. The module remains enabled pending separation of
management controls and the shared dashboard.

## Manifest-driven dashboard script composition

The root dashboard now has explicit named module slots. The served page
derives each enabled script tag from its manifest, rejects unknown,
duplicate, absent or mismatched slots and preserves existing script order.
Direct-file fixtures retain the original script tags inside the slot
markers. An HTML-aware inventory also rejects duplicate module scripts using
alternate quoting, relative or encoded paths, and query strings, even when
the module is disabled. Comments do not count as executable tags. This is
source consistency validation, not a browser security boundary.
Legacy shell scripts are intentionally unchanged; this is a
progressive migration rather than a new dynamic third-party loader.

The local process-document package is now a registered and independently
disableable module. With `OWG_DISABLED_LOCAL_MODULES=process-pdd`, the
package route, static script and card are omitted; the saved catalog
no longer offers its screenshot-package action. Standard saved process
exports and deletion are retained. The export route rechecks the owner
session before returning a generated archive.

## Shared-card feature switches

The server now supplies a fixed boolean inventory for all declared
features, independently of dashboard-card mounts. The dashboard registry
exposes `featureEnabled(key)` for shared-card sections. The local
Event Log simulation workbench and its six analysis routes can be
disabled using `OWG_DISABLED_LOCAL_MODULES=event-log-simulation`.
Retained log management, model review and other analysis remain enabled.
This does not disable every simulation-like operation elsewhere in OWG,
nor is feature availability an evidence-access grant. The existing
report comparison script has no simulation anchor when the section is
not mounted. Direct-file fixtures retain default enabled behavior.

## SAP local source boundary

The manual order-to-cash source now has separate local management and
optional configuration/read manifests. Disabling `sap-o2c` removes
PUT configuration and POST manual-read routes and hides the associated
controls. The existing card remains in a management-only state: status
and owner-only disconnect remain reachable, and retained event logs
are not deleted. The optional module depends on `sap-o2c-management`.
This is not a switch for the separate enterprise SAP procurement profiles,
their worker, or any ServiceNow feed. Those shared profile/worker boundaries
still need provider lifecycle inventory. Configuration uses bounded stream
reading and rechecks authorization before mutation; manual reads recheck
before releasing the receipt (not rollback of completed retained writes).

## Central local router composition

The secure app uses one manifest-driven composition loop for the inventoried
local router group. All routers in that group now have manifests, including
process intelligence and Microsoft 365 operator audit. The legacy exception
set is empty; this is not a claim that every route in the secure app is
part of this composition group.
The static first-party import sequence is defined in
`server/module_composition.py`; each import is yielded at its former mount
position, retaining route precedence and package-build visibility.
The registry resolves ownership from manifests and applies the startup
disable policy centrally, refusing unknown, duplicate or omitted routers.
After all imports, startup verifies both absence of disabled templates
and presence of enabled API templates and inventoried static assets.
No arbitrary plugin import paths, new permissions or third-party code
loading are accepted. This covers the migrated local group, not every
legacy registrar, hosted Gateway or MCP server. Disabled module Python
code is still imported for route inventory; full import isolation is
a separate remaining boundary.


Process intelligence retains its existing dashboard and scoped agent
sharing checks, including the stop-sharing endpoint. Its manifest depends
on the retained event-log module. Microsoft 365 operator audit retains its
existing local authorization, reviewed checkpoints and recovery controls.
Neither is independently disableable. Successful inventoried API calls
may contribute to the existing opt-in local aggregate counters; no new
capture, permissions or remote telemetry are introduced.

## Separately loaded shared-card simulation module

The optional Event Log simulation workbench now owns a separate
`dashboard/event_log_simulation.js` entrypoint and its static route.
The manifest explicitly declares it as an extension of the retained
Event Log card, with an enabled-parent dependency, rather than inventing
a second card. The server omits its script and API routes together when
disabled. The workspace passes a fixed host interface (selection getters,
existing request/DOM helpers and compatible pure calculation helpers);
the extension performs no requests or mounts at script load. The
existing scenario UI and pure helper test exports are preserved. Legacy
comparison/report helpers remain separate and available; there is no
claim that the entire shared Event Log script is decomposed.


## Dashboard companion lifecycle

Six event-log companion scripts now register once through the dashboard
lifecycle registry under an existing feature. The simulation comparison
companion does not start when the simulation feature is disabled. Four
body-observing companions share a single MutationObserver, retaining their
individual render functions and initial DOM-ready order. The other two
retain their more specific observer scopes. Standalone fixtures keep the
previous startup fallback. An exception in one shared observer callback
is reported without preventing the remaining callbacks from running.
This is lifecycle coordination, not independent static route ownership,
a new permission boundary, or a full removal of DOM coupling.


## Required dashboard-only ownership

The process catalog, reviewed workflow groupings, agent preflight and
reviewed open work dependencies cards now have explicit dashboard-only
manifests. Their scripts are emitted from named root-page slots, registered
once through the central lifecycle registry, and checked for presence at
startup. These manifests cannot declare routers, MCP tools or independent
disable support. Existing API registrars, owner checks, saved review
recovery and cross-card exports remain unchanged. The optional aggregate
card interaction counter uses the fixed manifest keys; no additional work
content is collected. This is deliberately separate from full backend
module ownership. Helper globals and the remaining cross-card contracts
still need explicit dependency migration.

## Cost review dashboard extension and optional calculations

The retained pricing-model editor and cost review UI now load from
`dashboard/event_log_cost_review.js`, an explicitly declared extension
of the Event Log card. The workspace supplies a fixed host interface;
the script does not read or mount at load time. Cost calculations and
case-cost queries have their own route manifest, `event-log-cost-analysis`.
Disabling that module omits those two endpoints and the Calculate cost
control, while keeping saved model load, save, preview and forget controls.
Existing saved-price sections in HTML reports are unaffected. The editor
pins its log identifier and refuses stale selection actions rather than
writing prices into a newly selected log. This is not a permission grant,
a change to retention, or a switch for all financial analytics in OWG.


## Process workbench contracts

The process mining card now has a required dashboard-only manifest and
root script slot. The dashboard lifecycle registry also exposes six
versioned, function-only first-party interfaces: process designer, design
validation, decision ledger, agent starter, process mining and process
catalog. A fixed contract table checks the owning feature and required
methods, refuses duplicate publication, and returns a frozen function
surface rather than mutable provider state. The principal process mining,
designer, decision ledger and catalog consumers resolve these interfaces
at the point of use; legacy globals remain for unmigrated consumers and
standalone fixtures. The versioned interface is authoritative when the new
registry is available, so a missing contract is not silently replaced by
a global. This preserves current reviewed-save and authorization paths;
it is not a security sandbox, a dynamic third-party plugin API, or full
removal of cross-card DOM dependencies.


## Complete root-page feature script inventory

All fifteen remaining external feature scripts in the checked-in root
dashboard template now have named companion slots, assigned to the event
log, simulation, process mining or process catalog manifests. Shared
Gateway graph and editor source files are inventoried at their real paths.
The original default script ordering is unchanged. The root template
rejects unowned or duplicate external scripts; the lifecycle registry
bootstrap is the only non-feature external script allowed there.
The optional simulation comparison script is omitted from the page when
simulation is disabled. Its legacy static HTTP handler stays available;
its runtime lifecycle check and the independent API authorization checks
remain in force. Enabled companion HTTP paths are checked at application
startup. This is root-template composition ownership, not a transfer of
all legacy HTTP handlers or a claim about dynamically inserted scripts,
inline shell code, Gateway pages, or standalone report pages.


## Shared process helper interfaces

CSV mapping, shared-case joining, process graph rendering, rule editing,
decision editing and opportunity review now publish explicit versioned
function-only contracts. The local process mining, catalog and shared-case
join consumers resolve them at use time, with legacy globals only for
fixtures or pages without the new registry. The three shared Gateway
scripts still expose their previous globals for Gateway consumers. The
registry does not grant API authority or expose provider state; these
interfaces coordinate first-party code, not third-party sandboxing.


The retained event-log workspace now resolves graph and catalog contracts
rather than calling their globals directly. Source-level regression guards
cross-check all twelve versioned contract publications against manifest
asset ownership and ensure that the migrated consumers use old globals
only in their explicit standalone compatibility fallbacks. These checks
cover the current literal registration/call conventions, not arbitrary
JavaScript expressions or all cross-module DOM interactions.


## Gateway additive router composition

The enterprise and human-enterprise application factories now share a
Gateway-specific manifest registry for nine additive router groups:
connector jobs/events, process sign-in/collaboration, analysis sign-in,
publications, revision comparison, case data and case queries. The
inventory declares 121 exact method/path pairs, source files and
installation dependencies. Registration rejects missing/extra routes,
duplicate ownership, duplicate inclusion and existing exact-path
shadowing. The existing factory order, endpoint implementations,
lifespan hooks, permission checks and remote MCP mount are retained.
The core and direct-install admin/identity/human-access handlers and
intentional health/enrollment replacements are outside this first
inventory. No Gateway disable switches are introduced; exact templates
are not a complete audit of semantic route overlap or authorization.


## Gateway direct-route and layer ownership

Eight additional direct-install/route groups cover core, declared policy,
organization administration, SCIM, identity, enterprise runtime, human
access and human runtime. The static inventory resolves explicit route
ownership transfers for enrollment, join preview, health, capabilities
and runtime. Each of the three application factories validates its final
exact HTTP method/template multiset against the expected ownership map
and a pre-registration snapshot of framework routes. Counts are
30 core, 181 enterprise and 250 human-enterprise product method/template pairs,
including additive modules. The existing handlers and middleware are
unchanged; no routes are moved or disabled. Remote MCP mounts, middleware,
semantic path overlap and actual authorization are outside this inventory.


## First independently disableable Gateway feature

The human-enterprise application accepts a startup-only allowlist setting
`OWG_GATEWAY_DISABLED_HUMAN_MODULES=analysis-revision-comparison`.
The default is empty (all existing features enabled). The factory can
also receive an explicit frozen disabled-module set for embedding/tests.
Unknown keys and mandatory features are rejected, and an enabled module
cannot depend on a disabled module. The revision/portfolio/history
comparison router is omitted (four method/template pairs); capability
metadata and the shared analyses portal hide and guard the matching
controls. Publication access, export, deletion, retention, identity,
case data and saved-query recovery are unchanged. Comparison operations
are read-only apart from their existing audit records; no separate saved
comparison state needs recovery. No database rows are removed by this
setting. Restart/reload to apply it. This is a startup composition
control, not an additional user permission mechanism. Other Gateway
modules remain mandatory until their complete surfaces are isolated.


### Case query authoring versus saved-query recovery

A second optional human Gateway module, `analysis-case-query-authoring`,
can be listed in `OWG_GATEWAY_DISABLED_HUMAN_MODULES` alone or alongside
revision comparison. It owns ad-hoc evaluation, creation and update of
saved definitions (three POST routes). The mandatory saved-query module
retains inventory, detail, export, owner deletion and its browser client.
The shared analyses portal exposes a read/recovery-only form when disabled;
new authoring controls are disabled/hidden and their callbacks guarded.
Existing case permissions, integrity checks, audit records, deletion and
retention are preserved. No schema or data changes are made. Default-on
behavior remains; the older complete router builder is retained for
standalone integrations and tests.


### Transitive process collaboration registrars

The initial direct decorator inventory missed nine registrar functions
called by the process collaboration router. These are now independent
mandatory router groups with exact route manifests: hierarchy, benefit,
value measurement, opportunity, dependency, implementation, opportunity
projects, lineage and procurement. Together they add 63 previously
uninventoried HTTP method/template pairs (human-enterprise total 313).
The production factory mounts them in their original order, and the
compatibility builder retains the full combined router for existing
callers. Regression tests compare the old and decomposed route sequences,
including the browser client endpoints. No new disable switches are
introduced for these stateful groups; stored record access and recovery
must remain intact.


### Optional process portfolio reports

The human Gateway can also disable `process-portfolio-reporting`, the two
read-only organization reports for design readiness and improvement
scenarios. This module has its own source file, router and manifest;
its two existing handlers still use the same permission-checked store
methods. The process portal renders the matching sections only when the
module is enabled and guards their fetch/export callbacks. All process
records, review, archive, forget, export, hierarchy, benefit and other
stateful recovery surfaces remain mounted. This is a startup-only switch,
not a user authorization control. The original combined router builder
continues to include both reports by default.

The case-query authoring handlers now also live in their own source module.
The production composition root imports and constructs that router only
when enabled. The retained inventory API reports `can_write: false`
when authoring is disabled, without changing its existing deletion or
read permission calculations. The compatibility complete-router builder
continues to expose both groups for older callers.


## Optional companion asset ownership

Simulation's comparison-script endpoint now belongs to the simulation
router, rather than the mandatory core application. Optional modules
with a single router must register every declared companion script in
that router. The final disabled-route guard checks companion URLs as
well as root and auxiliary URLs, so a direct core registration cannot
silently leave an optional asset exposed. Existing required modules can
retain their split static registrars during migration. The production
secure application retains the same enabled script URL and no-store
response; the disabled variant omits both simulation scripts.


## Explicit dashboard contract consumers

The six migrated consumer scripts now resolve versioned interfaces through
an asset-specific declaration. The registry checks both the consumer's
feature availability and its declared interface list before returning the
provider's frozen API. The declaration is late-bound, so historical script
order and intentional mutual runtime references are preserved. Static tests
join consumer declarations to manifest-owned source assets, reject direct
unscoped resolutions from those assets and require exact coverage. The
older resolveContract method remains for fixture/diagnostic compatibility;
this is an architectural boundary, not a browser security sandbox.


## Connector route deduplication

The mandatory enterprise connector registrar contained a trailing block of
19 duplicate decorators and handler definitions. Each repeated body was
identical to its earlier definition; the first registration already won
HTTP route selection. The duplicate suffix is removed, preserving the
67 distinct method/path pairs and their order. The JSON reader now comes
from its neutral shared HTTP helper instead of importing the event-log
feature's private alias. Source and runtime regression tests prevent a
return of the duplicate registrations.


## Mandatory agent route composition

The production secure application now composes ten mandatory agent and
context routers independently instead of mounting the aggregate agent
router as an opaque block. The core inventory declares 26 exact
method/path pairs and rejects route drift, conflicting claims and
out-of-order composition before registration. The legacy aggregate is
retained for standalone callers. This does not alter authorization,
startup disable switches or opt-in usage counter labels; mandatory
recovery and policy handlers cannot be disabled through the optional
module settings.


### Mandatory source and declaration composition

Seven further mandatory route groups cover local sources, retained Jira,
scheduling, Open Work handoff, connector OAuth, enterprise connectors and
reviewed Open Work declarations. They add 176 distinct method/path
pairs to the mandatory inventory (202 across 17 core groups).
Production mounts these explicit slices; standalone source-router callers
retain the historical combined surface. The prefixed Jira router retains
its router-level authorization dependency. Disconnect, deletion, grant
revocation and OAuth callback routes remain mandatory. No usage counters
or optional disable labels are added for these groups.


### Explicit workflow evidence and Discovery Mode routers

Workflow evidence no longer registers against an imported secure application.
Its original direct handlers are exposed as two ordered router slices around
the existing policy-window router. A compatibility aggregate preserves the
old sequence for standalone callers. Discovery Mode similarly exposes an
explicit router and an idempotent cleanup-lifecycle installer. The secure
composition root mounts those groups at their historical positions and
still installs AI-context redaction last. These four mandatory groups add
103 exact route pairs, for 305 across 21 mandatory groups.
An explicit legacy app attribute is lazy for compatibility; normal module
imports no longer mutate the application or its startup lifecycle.


### Final mandatory boundary and validation

AI-context settings and redaction middleware now have an explicit idempotent
installer that takes the existing secure application's authentication guard.
The composition root still installs this middleware last. The two settings
routes join the mandatory inventory (307 method/path pairs across 22 groups).
After all optional and mandatory routes are included, the secure application
checks that each mandatory template occurs exactly once. This detects a
later registrar that accidentally shadows a previously checked core route.
No authorization, redaction level, sharing setting, retention or counter
policy is widened. The inventory still does not cover every direct core
handler or semantic overlap of different path templates.


The mandatory inventory has its own generated [core module index](CORE_MODULE_INDEX.md),
including exact route templates and source links. The optional module registry
now rejects repeated exact templates within a router, across routers of the
same module, and in the final enabled application. These checks complement
rather than replace the separate security and permission tests.
