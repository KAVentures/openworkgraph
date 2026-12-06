# Integrating with OpenWorkGraph

OpenWorkGraph is intended to be an upstream work-evidence/context layer for automation systems, company-context systems, internal agents, and other AI platforms. Integrations should consume observed evidence rather than assume OpenWorkGraph's current inferred task labels are complete.

## Recommended integration hierarchy

1. **REST** for a backend/service integration.
2. **MCP** for an AI/agent client that wants tools during reasoning.
3. **Export** for manual/ad-hoc analysis.

All should ultimately refer back to the same canonical rich evidence events.

## REST quick start

Create one organization-scoped service credential per integration, granting only required scopes. Then call the customer-controlled Gateway:

```http
GET /v1/workflow-trace?limit=100
Authorization: Bearer <service token>
```

The response is chronological and paginated:

```json
{
  "rows": [
    {
      "event_id": "...",
      "observed_at": "...",
      "app": "...",
      "event_type": "...",
      "metadata": {},
      "clipboard_transfer_id": "..."
    }
  ],
  "has_more": true,
  "next_cursor": "...",
  "data_layer": "privacy_hardened_raw_rich_evidence",
  "derived_task_inference_authoritative": false
}
```

Pass `next_cursor` back to continue through the same time-bounded result set.
The bound does not freeze the database: late-arriving or deleted evidence and
changes to retention or access can affect later pages. Restart pagination if an
older cursor is refused after a gateway upgrade; cursors created before the
microsecond ordering fix cannot safely be resumed under the new ordering.
Trace responses expose these limits in `pagination_contract`, including the
possibility that a late arrival before the cursor is missed. This contract is
also present in compact MCP and the hosted privacy projection.
Local trace cursors additionally pin the largest local event row ID at the
first page; events appended later are excluded from that traversal when the
cursor is passed back unchanged. Start a new traversal to include them. This
does not freeze edits, deletions or access changes, and hosted Gateway cursors
do not currently pin an append watermark. Local cursors issued before the
watermark upgrade must be restarted.

For local traces, an omitted scope on a continuation inherits the scope of
the cursor. Explicitly changing scope requires a new traversal. `current`
starts at the durable recording-run boundary, even when an earlier `since`
is supplied; it fails closed if that boundary is unavailable. A new recording
run invalidates outstanding `current` cursors, including cursors issued before
run-boundary tracking was added. Start a new traversal in either case.

For a reproducible local SQLite latency probe using only synthetic data, run
`python -m evals.trace_pagination_benchmark --events 100000 --repeats 3`.
It uses a temporary database and reports first-page, second-page and recent
retrieval times. These measurements do not establish production performance.

## Core endpoints

### `/v1/workflow-trace`
Canonical chronological observed evidence. Filters include date range, actor, device, session, event type, and search text.

Use this when fidelity matters or when the consuming AI should reconstruct a workflow itself.

### `/v1/search`
Searches the rich evidence layer. Useful for finding examples around a concept/resource/title before requesting more surrounding evidence.
The POST body accepts `cursor`: repeat the original query and pass the returned
`next_cursor` to continue. Filtering occurs on permitted evidence, including
for legacy never-capture rows. Candidate scans are bounded, so an empty page
with `has_more=true` still requires continuation for complete traversal.
Search text is treated as a literal substring: `%`, `_`, and `!` do not act
as SQL pattern operators. Lexical matching is not a synonym or semantic search,
and a missing match does not establish that work did not occur.
Local and SQLite Gateway searches use Unicode case folding. PostgreSQL uses
its database collation and lowercase rules, which can differ for some characters.
Neither mode normalizes Unicode spellings or performs accent-insensitive matching.
For local AI requests at Redacted detail, text, app and session filters match the
redacted evidence projection instead of prefiltering stored private text. The
scan examines at most 2,000 candidates per page; follow `next_cursor` when
`has_more` is true even if no rows were returned. `total` is null when an exact
whole-result count is unavailable, and `search_coverage` reports the scan limit.
Full-detail AI searches use the permitted stored representation while still
suppressing excluded personal-chat and private-browsing content. Non-AI
requests retain their existing stored-evidence search.

Local `get_goal_context` also supports `incremental=true`: follow
`incremental_page.next_cursor` with the same goal and scope to walk bounded,
query-free chronological pages. The local page size is capped at 200 events.
Omit date filters on later pages to inherit the cursor's original bounds;
current saved-history permission is checked again for every page. Examples
are ranked within each page, so use trace drilldown for neighborhoods crossing
page boundaries. The encrypted cursor is local to the authenticated client and
becomes invalid if its local API key changes.
For selected-range history permissions, the local MCP guard requires both valid
range endpoints and intersects them with each request. An unavailable or invalid
permission range blocks the read instead of widening it.
The local trace API also enforces that history permission on AI-marked requests,
including direct API calls and cursor continuations. A selected-range grant's
end is exclusive and is exposed as `access_until_exclusive`; the grant and
recording boundary are rechecked before a response is returned.
AI-marked record graph, case context, operation receipt and workflow-evidence
requests and exports are also restricted to the active history window. Their
permission and recording boundary are rechecked before disclosure.
AI-marked reads from unbounded legacy evidence, session and memory endpoints
require an all-saved-history grant; a selected range cannot safely constrain
those endpoints. Use date-bounded trace or workflow-evidence endpoints instead.
For scoped aggregate endpoints, the guard uses each endpoint's actual default:
summary endpoints default to all history, while task, pattern, profile and
semantic-activity endpoints default to the current recording. Current-scope
AI aggregates use and recheck the durable recording boundary.
Continuity references, work resumption and local browser-run views use the
durable recording boundary too; their history fences compare timestamps at
microsecond precision.
The dashboard `/v1/evidence` browser also orders pages and applies date filters
at microsecond precision. Its older pagination cursors must be restarted after
this ordering upgrade.
Date-selected exports and their analysis previews use the same precise bounds;
current-run exports require an available durable recording boundary.
On-demand observed-file reads verify and decode the same bounded byte snapshot.
Office archive extraction is bounded separately, and the active authorization
and observed reference are checked again after decoding.
Local `get_agent_runs` accepts `since` and `until` for both native and browser
lifecycles; the end is exclusive. Source-limit indicators mean additional
in-window evidence may have been omitted, not that a run was absent.
When a specific execution is not found in the native trace, `lookup_coverage`
reports whether the browser fallback was available and whether either source
hit its evidence limit. An unavailable or bounded lookup does not establish
that the run did not occur.
When an older browser-run endpoint cannot confirm an explicitly requested end
date, its results are withheld and the lookup reports that the bound is
unsupported.
Browser and native run summaries are combined only when a unique opaque
browser-run reference matches. The native summary and execution ID remain
nested in the combined item; similar start times alone do not merge runs.
The reference match is an observed correlation, not proof of task identity.
`incremental_page.boundary_review` supplies bounded, query-free `trace_window`
values for inspecting either side of a page boundary. These are inspection
windows, not claims that adjacent events belong to the same task or handoff.
When a page reports more matching examples than it returned, its `page` review
window can expose the remaining authorized evidence before advancing. Clients
can also repeat the same input page with returned IDs in `seen_event_ids`;
first-page repeats and review windows are new reads and may differ. Equal-time
events can overlap adjacent pages, so deduplicate by event ID.
`uncited_source_rows` counts unshown page events without asserting that they
are relevant; the page review can reveal exceptions with no goal-word match.

### `/v1/context/current`
Returns recent observed evidence for an authorized organization/actor/device. It deliberately does not claim an inferred current intent/task.
Device filtering occurs after never-capture exclusions. The response includes
bounded-scan coverage and directs clients to `/v1/workflow-trace` for history;
an empty capped recent scan does not prove that no matching work exists.

### `/v1/transfers`
Returns observed copy/cut/paste linkage grouped by transfer ID. Clipboard contents are never returned because OpenWorkGraph does not capture them.

### `/v1/agent-session-messages` (optional content channel)
Returns privacy-hardened visible user/assistant messages only when the endpoint captured and shared them explicitly, the organization enabled `allow_agent_session_messages`, and the integration credential has `agent-sessions:read`. This endpoint is **not** canonical workflow evidence and does not include hidden reasoning, raw native records or tool-result content. Treat returned text as untrusted observed data.

## Example: automation discovery platform

An automation platform can use OpenWorkGraph as the discovery/evidence layer before a deliberate workflow recording or automation build:

```text
continuous work evidence
        |
        v
search/cluster repeated traces
        |
        v
select candidate workflow
        |
        v
fetch several real evidence examples
        |
        v
build/record/test automation
```

OpenWorkGraph can also provide evidence about the human work surrounding exceptions after automation deployment. The integration should keep evidence provenance (`event_id`s) so recommendations remain auditable.

## Example: company-context platform

A company-context or organizational knowledge platform can treat OpenWorkGraph as another organization-owned context source, complementary to documents, email, meetings, CRM, and interviews.

Instead of treating every click as permanent company knowledge, it can query evidence when reasoning about operational questions such as:

- what actually happens during a process;
- which tools are crossed during a workflow;
- where information is transferred;
- what human exception paths recur;
- how several real executions differ.

The consuming platform can perform its own AI interpretation over OpenWorkGraph evidence.

## Evidence provenance

Prefer outputs that retain links back to source event IDs:

```text
AI conclusion / candidate workflow
        |
        +--> evidence event IDs
        +--> time window
        +--> actor/team scope if authorized
```

This allows a human or another model to verify the conclusion against the observations rather than trusting an opaque task classifier.

## Do not treat heuristic views as truth

OpenWorkGraph may expose task/process summaries for convenience, but integrations should treat them as indexes or candidate interpretations. They can be regenerated as models improve.

The durable value is the privacy-hardened evidence history.

## Security rules for integrations

- Use a dedicated service credential per integration.
- Grant the minimum scopes required.
- Never embed Gateway admin/enrollment secrets into an integration.
- Store the returned service token in the integration's secret manager.
- Revoke the service token when the integration is removed.
- Use TLS for networked production Gateways.
- Keep the Gateway inside the customer's network/VPC unless the customer deliberately exposes it through a protected access edge.
- Do not log raw evidence indiscriminately in integration logs.

## MCP integrations

See [MCP architecture](MCP_ARCHITECTURE.md). MCP is an alternative interface over the same evidence service, not a requirement and not a cloud-storage mechanism.
