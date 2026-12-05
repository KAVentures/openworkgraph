# Local evidence deletion

The dashboard's **Delete recent evidence** control (last 15 minutes, last hour
or a custom range) calls the authenticated local `POST /v1/evidence/delete`
route. It deletes everything on this computer that overlaps the range:
canonical, normalized and context events, run memory and outcome watches, the
agent brief log, opted-in browser work text, collector outbox rows, JSONL copies
and screenshots. The range is tombstoned so late or re-delivered evidence cannot
recreate it, and unsent rows are marked never to be shared with a Gateway.
Evidence already synchronized to an organization Gateway is not recalled; see
[data lifecycle](DATA_LIFECYCLE.md) for Gateway retention and purge.

## Concurrent ingestion

Canonical and derived event insertion rechecks deletion tombstones after
acquiring the SQLite write transaction. The canonical deletion scan also
acquires its write transaction before reading candidates. This prevents
an earlier capture-control check from authorizing insertion of evidence
that was deleted before the insertion transaction began. If insertion
wins the writer slot first, subsequent deletion sees its committed rows.
The existing clipping rule for spans crossing a deleted interval remains
in effect.

Queue range and session pruning uses exact SQLite row identities, in
bounded pages within a write transaction. This avoids conflating legacy
BLOB keys with distinct text keys containing the same decoded bytes.
Temporarily rejected events remain eligible for user-authorized deletion;
follow-up delivery and acknowledgement recheck the exact queued envelope.

These guarantees concern the local canonical event database and queue;
they are not an atomic transaction across every local store, nor proof
that remote copies or already in-flight network requests were recalled.

## AI conversation messages

The confirmation includes **Also delete AI conversation messages and agent
working detail from this time**, checked by default. The API field is
`include_agent_conversations` and defaults to `false`, so existing API callers
keep their previous behavior.

When included, agent conversation messages and agent working detail observed in
the range are deleted, and the range is recorded in a separate conversation
tombstone. Later imports from Claude Code or Codex session files, including an
explicit re-import, skip messages and working detail from that time. The
AI tools' own session files are never modified. When the option is not chosen,
those records are kept, and later conversation imports for that time are not
blocked.

## Verification and receipt

After deleting, the route re-reads every local time-indexed store using the
deletion's own overlap rules and returns `verification` with per-store counts
of rows still overlapping and `verified_clean`. Stores the deletion did not
cover (agent conversations when the option is off) are counted separately.
`receipt` is a SHA-256 over the range, deleted counts and verification; it
contains no event IDs, titles, URLs or message text. The dashboard shows
whether the deletion verified clean, how many conversation records were
deleted or kept, and the receipt prefix.

### Unclassifiable queued evidence

A local outbox row with an unreadable identity or timestamp cannot be assigned
to a time range reliably. Such rows remain in the original SQLite outbox
rather than being acknowledged or deleted on a guess. The verifier reports
`unclassifiable_collector_outbox_rows` separately from confirmed overlap;
a nonzero count prevents `verified_clean` even if all known overlap counts
are zero. A valid range or session deletion still removes identifiable
matching rows, including blocked rows where the relevant scope can be
established. An explicit full local evidence deletion is the way to remove
an unreadable outbox without relying on range attribution.

Tests: `tests/test_v057_evidence_deletion.py`,
`tests/test_evidence_deletion_receipt.py` and `tests/js/evidence_delete.test.mjs`.
