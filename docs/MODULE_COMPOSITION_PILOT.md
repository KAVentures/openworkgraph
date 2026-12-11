# Module composition and local usage pilot

This is an incremental migration, not a replacement dashboard or new permission
system. Preserve the existing route ordering, handler checks and all legacy MCP
clients. The first inventory owns local event-log route groups and agent
procurement routes. Other event-log surfaces, process intelligence, SAP,
ServiceNow, Gateway and hosted MCP still require separate inventory and migration.

## Inspect the registry

Run `python -m server.module_registry` from the repository. It generates an index
of the declared first-party router modules, associated dashboard assets, docs,
tests and any owned MCP tools. Registration fails for duplicate or conflicting
ownership within the migrated inventory. Existing authentication stays in the
original handlers and middleware. No third-party code is loaded from manifests.

A module disable switch must not be added until its complete REST, dashboard,
MCP, background-task and data-access surfaces have been inventoried and tested.
Hiding a tab or omitting a router is not a security boundary. Do not delete
existing functionality during migration.

## Opt-in local counters

Counters are disabled by default. A pilot operator may explicitly set
`OWG_MODULE_USAGE_DB` to an absolute path for a separate, local counter database
in an existing private directory, then restart the local server. Never point it
at the work evidence database or a shared/cloud-synced path. Unsetting it stops
collection. Delete the counter database to reset counts once collection stops.

Only 2xx local API responses associated with the migrated, static router
templates are counted. The persisted schema contains only fixed module keys and
integer counts. It does not contain paths, arguments, case IDs, timestamps,
account identifiers, agent prompts, content, or user identities. No automatic
upload, telemetry SDK or remote endpoint is introduced.

To inspect the aggregate before voluntarily sharing it:

    python -m server.module_usage --db /absolute/private/path/module-usage.sqlite

This prints a small JSON report locally. It is not a measure of active users,
tab opens, individual performance, successful business tasks, or unique MCP
calls. Polling, retries and different workloads can bias the counts; failures
to write the optional database may undercount. Never use these counts to rank
employees. Dashboard-open and MCP-call counters need separate fixed-label
instrumentation and explicit pilot consent; organization aggregates require a
separate reviewed privacy-floor and disclosure policy.

## Follow-on acceptance

- Inventory complete feature surfaces before adding runtime disable switches;
  test disabled routes, tabs, tools, jobs and direct access.
- Generate documentation navigation from manifests and progressively replace
  script-to-script dashboard coupling, preserving existing behavior.
- Keep the existing 18-tool compact MCP and index; expose optional modules only
  through supported client discovery without widening permissions.
- Extend the existing reviewed three-arm product-value evaluation rather than
  duplicate it; require actual model runs, frozen source state, independent
  review, paired success and safety, and explicit effort metrics.
