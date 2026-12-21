# Hosted recorder health: explicit device heartbeat

The hosted connector can **never** infer whether the local recorder is running
from the time of the last synchronized work event. Pauses, offline mode,
network errors, OS permission loss and ordinary inactivity all produce similar
gaps in event history.

This optional, minimal-data health protocol distinguishes a fresh attested
collector heartbeat from stale or absent evidence:

1. The local API collects native collector heartbeats in memory at `/v1/heartbeat`.
   The new `GET /v1/collector-health` reports only (a) whether a native
   collector heartbeat was received within 45 seconds and (b) the local capture
   policy state (recording/paused/stopped). It never includes titles, metadata,
   work text, identity, session IDs or page URLs.
2. While Gateway evidence sharing is enabled and unpaused, the sync worker
   polls this **fixed loopback endpoint** from a separate HTTP client that
   does NOT include its remote Gateway Authorization header. Every 20 seconds,
   it posts only the small state object to authenticated
   `POST /v1/device/recorder-heartbeat`.
3. The Gateway accepts status only from a valid enrolled device token with
   `evidence:write` and scopes the row to token-authorized organization,
   actor and device. Only the most recent state per device is stored, with no
   work contents. A device is allowed to report 'recording' only with a recent
   collector heartbeat.
4. The public `get_current_work_context.capture_status` exposes the latest
   actor-scoped report as recording/paused/stopped/no_recent_collector_heartbeat
   **only if the device report is at most 60 seconds old**. Stale or absent
   reports return `unknown_to_hosted_connector`, NOT `stopped`.
5. Device status is untrusted for remote policy/authorization: it is evidence
   of what an enrolled device recently reported, not unforgeable hardware
   attestation or proof that every browser extension and native agent sensor
   is healthy.

Capture authorization stays unchanged. Pausing Gateway sharing sends no
heartbeat. Unavailability of this optional health endpoint must not block
normal consented evidence synchronization. Old Gateway versions may return
404 to this health report; the worker handles it independently.

**Deployment:** update the Gateway and hosted MCP to add the status table and
read path, then update desktop clients to emit health reports. Until all
components are deployed, state will remain unknown. Health reporting does not
migrate or delete any historical evidence; do the legacy cloud-data cleanup
only after device-first redaction is actually active.


## Local durable queue health

The native heartbeat's existing `outbox_pending` remains the total number of
locally retained queue rows. Its additive `activity.outbox` object gives
`total`, `deliverable` (not currently blocked), `blocked`, `retry_deferred`
and `blocked_without_retry` counts from one SQLite snapshot. The last two
counts partition `blocked`; they do not represent additional rows. These are counts, not content or verified successful
server ingestion. This local detail is not included in the minimal hosted
recorder heartbeat protocol above.

Unreadable JSON, invalid stored UTF-8, inconsistent event identities, and
unrepresentable observation intervals are isolated in the same SQLite table
with a content-free blocked reason. Legacy schema upgrades are additive;
blocked rows survive restart and are not acknowledged as delivered. Valid
rows continue in queue order, with bounded scanning of unreadable prefixes.
A structurally readable row can still fail full server validation. The sender
isolates explicitly indexed HTTP 422 rejections (including the local API's
redacted string indexes) and continues with the remaining rows. HTTP 413
causes bounded batch splitting; only an individually rejected event is
deferred. Ambiguous validation errors, authorization errors, throttling,
network failures and server errors do not permanently classify individual
events as invalid. The sender retains the affected rows, stores only a
content-free reason, and retries on subsequent polls.

A deferred rejection is eligible for another attempt after five minutes;
at most one deferred row is reactivated per poll, including after a
backward wall-clock correction. Each delivery cycle submits at most 12
requests, with at most 500 events per request. Follow-up submissions
recheck exact pending envelopes, and successful acknowledgements remove
only the exact submitted envelope still present in the queue. An HTTP
success indicates acknowledgement, not independent proof of downstream
storage or business facts.

Older concurrently running collector binaries do not honor the new blocked
and retry markers, so update local collector/server components together.
No automatic raw-payload upload, repair, or deletion of unclassifiable
rows is performed. See [local evidence deletion](LOCAL_EVIDENCE_DELETION.md).

## When the disk is full or a local file is damaged

The recorder keeps recording window and document spans when part of local
storage fails, and says what it could not do:

- **Screenshots.** If screenshots or full screen capture are on and a capture
  cannot be saved (full disk, no display access), the span is still recorded
  without a screenshot. `capture_health.screen_capture_failures` in the
  heartbeat counts these, and a `capture_health` event reports it like other
  capture problems. A capture that fails partway is removed whole, so no
  image is left on disk without the manifest that deletion and retention use
  to find it.
- **Delivery queue.** If the queue cannot be read for the heartbeat,
  `activity.outbox` is `{"unavailable": true}` instead of a count, and
  recording continues. Events that cannot be queued are counted in
  `capture_health.persistence_errors`.
- **Device identity.** `identity.json` is replaced in one step and only when
  it changes, so a crash or full disk cannot leave it empty and give this
  computer a new device and sensor id on the next start. A file that cannot
  be parsed is kept as `identity.json.unreadable-<time>` before a new identity
  is written. A file that exists but cannot be read is left alone.
- **Wall clock changes.** Span durations come from the monotonic clock, so
  they are never negative. A forward jump of the wall clock larger than the
  capture-gap threshold is recorded as a `capture_gap`, the same way as sleep,
  because the two cannot be told apart from inside the recorder.
