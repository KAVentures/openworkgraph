# Organization-enforced structural upload ceiling (pilot)

Previously the organization policy was intersected with endpoint policy by
the sync worker, but structural ingestion did not independently enforce that
ceiling. Administrators may now opt into additional server-side enforcement
using the existing authenticated organization policy endpoint.

Example policy (replace the entire policy deliberately; review existing
settings first):

    {
      "enforce_upload_ceiling": true,
      "share_window_titles": false,
      "share_metadata": false,
      "share_excluded": false,
      "allow_agent_events": false,
      "allow_agent_session_messages": false,
      "force_redacted_ai_context": true,
      "allowed_event_types": [],
      "strip_metadata_keys": []
    }

Submit as the `policy` object to PUT /v1/admin/policy/{organization_id}.
Read back via the existing admin and device policy endpoints. The join preview
also reports the enforcement flag. This is per organization, not an
installation-wide mandatory default. The new flag defaults off for compatibility.

With the flag on, new structural batches require the current device projection
marker. Away spans, prohibited agent categories, excluded events and event
types outside the allowlist are rejected with HTTP 409 before any row in that
batch is inserted. Updated sync workers immediately invalidate the cached
policy on 409 and retry under a newly fetched policy; no terminal quarantine
or cursor advancement occurs merely because the server rejected the batch.
A legacy device missing the marker will remain blocked until upgraded.
Existing global OWG_REQUIRE_DEVICE_REDACTION behavior remains unchanged.

For accepted events the Gateway retains only the current top-level structural
fields, removes window titles when disallowed, and either removes metadata
except the fixed provenance envelope or recursively strips configured keys
(case-insensitive). The same minimization is applied after legacy browser
hardening, so structural fields synthesized by that layer do not bypass the
ceiling. Strict-mode boolean/list values are type-checked instead of coercing
strings into permissive values. The provenance envelope is reconstructed from
fixed values, not arbitrary supplied fields. Device restrictions still intersect
the organization policy; a company cannot opt a device into local sharing.

## Scope and rollout limitations

- Upgrade and test the fleet before opting in. Verify local capture/queue
  and server sync health. No historical data or backup is rewritten.
- This is a new-upload structural storage ceiling, not remote device
  attestation, a complete content redactor, a guarantee of GDPR compliance,
  or an authorization to monitor workers. Markers can be forged.
- Enforcement uses a policy snapshot for each batch; policy publication is
  not transactionally serialized with insertion. A batch in flight may use
  the preceding snapshot. The endpoint remains responsible for minimizing
  evidence before transmission. Server rejection cannot unsend a payload.
- Existing separate agent-session messages already have an organization
  allow gate; personal cloud work text is separate and unavailable to
  enterprise actors. Neither is redesigned by this pilot.
- The floor does not currently enforce local collection exclusions,
  organization-wide historical read policy or device lock-state.
  Additional rollout and policy reconciliation work is required.
