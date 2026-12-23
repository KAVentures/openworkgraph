# Reviewed operational follow-up packets

Refs #1572, #1607 and #1627. A reviewed or deferred evidence exception with an actionable disposition can be converted into a bounded internal follow-up request. These are human workflow records, not automatically dispatched tasks, external agent execution authority or independently verified remediation.

## Operator workflow

Select up to 50 reviewed or deferred exceptions in the Gateway owner triage console. Preview exact item revisions, evidence outcomes, dispositions and proposed fixed action codes. Source gaps map to source-coverage inspection; process follow-up maps to investigation; timestamp uncertainty maps to time-assumption review; scope/rule issues map to scope review; other reviewed reasons map to evidence review. Expected sample variation is not actionable through this workflow.

Optionally set a deadline of 1 to 168 whole hours after creation. Review the interval with the proposed actions. The deadline must fall before the queue expires. Refresh the packet list to see overdue requests. Only active requests with current item revisions can be overdue. Passing the deadline leaves the evidence, packet status and history unchanged.

Approve the exact proposal and acknowledge the absence of external execution authority. Creating a packet is transactional, increments the queue revision, and does not change item disposition or underlying evidence. Up to 50 packets are retained per queue. The original evidence grants, expiry and queue deletion lifecycle apply.

A packet can progress requested -> in_progress -> completed_unverified, or be cancelled before completion. Status is a human report, not independent evidence that a source record changed or a process was corrected. A changed item disposition/revision makes the entire pinned packet stale; a stale outstanding packet can be cancelled but not progressed or exported. Unrelated queue changes require refreshed queue revisions. Current active duplicate requests for the same items are refused. Status history is bounded. An explicitly approved JSON export includes pseudonymous linked cases, rule IDs, fixed action codes and digest provenance, not source event rows or credentials. Downloaded copies cannot be recalled by grant revocation.

No provider request, write, ticket creation, notification, assignment, scheduled enforcement or agent execution is performed. A separate verified implementation/runtime workflow is necessary for automated remediation.

## API

All endpoints are owner-only under /v1/admin/connector-events/{organization_id}/exception-queues/{queue_id}/followups. GET lists packets; POST /preview reviews item pins, POST on the collection creates a reviewed packet, and POST /{packet_id}/change and /{packet_id}/export use exact queue and packet revisions plus separate explicit consent.

Preview and creation accept the same optional integer `due_hours`. The plan digest includes the interval when supplied. Creation checks the remaining lifetime again and stores `due_at` as a Unix timestamp in seconds. GET computes `overdue` for dated packets. Exports retain the deadline and omit the time-dependent flag. Omitting the interval preserves the original plan digest and packet fields.

## Worklist

The owner can review item counts with `GET /worklist`. Each item contributes its newest request, or a suggested action if it has no request and its disposition is actionable. Stale and overdue counts overlap with the status totals. Items in stale packets cannot be overdue.

To download a worklist, approve disclosure separately and use `POST /worklist-export` with the reviewed `expected_queue_revision` and `confirm_followup_export` set to true. A changed queue requires a fresh review. The JSON file sorts overdue items first, then by deadline and opaque item ID. Each item names its rule ID, evidence outcome, review disposition and item revision, as the packet export does. The file includes the time it was observed, a digest, fixed action codes and status flags. It omits linked case IDs, source rows and notes. Treat the item IDs as sensitive metadata. Deleting a queue cannot recall downloaded files.

## Verification

The full integrated evidence journey and route precedence fixtures are included, along with follow-up lifecycle, stale item, concurrency, grant expiry and queue deletion tests. The shared quality computation uses the same contract as the offline verifier. Browser fixtures exercise creation, status changes, export and queue deletion. JavaScript parsing passed; runtime tests, CI and live customer acceptance remain outstanding.
