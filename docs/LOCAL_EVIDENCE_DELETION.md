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

## Registry integrity and recovery

Ordinary evidence and optionally deleted conversation ranges retain distinct
version-1 JSON registries. A genuinely absent registry on a fresh installation
means no prior ranges. An existing unreadable, malformed, unsupported-version,
or partially invalid registry is **not** treated as empty. A missing ordinary
registry with a nonempty prior deletion audit also blocks persistence/sharing.
The original file is not overwritten on failure. Cooperating processes
serialize mutations through an adjacent advisory lock and replace the registry
atomically, syncing file contents and, on supported POSIX filesystems, the
directory entry. Do not remove the lock files while these processes run.

A failed boundary check prevents new affected recorder persistence and prevents
the Gateway worker from sending a new structural evidence batch. Conversation
imports and conversation uploads use their separately opted-in registry.
Retained rows that intersect a deleted range are excluded from new Gateway
submissions, and the worker rechecks deletion state and pause status before
each split request. The browser work-text channel filters tombstoned rows and
rechecks the deletion state before upload. These are conservative local checks;
they cannot cancel a request already sent, recall remote copies, or protect
against an older concurrently running binary that ignores the protocol.

If a deletion registry is corrupt, keep organization sharing paused and
restore a trusted copy that includes every established deletion range before
resuming capture/sharing. Do not replace a corrupt registry with an empty
one or discard its audit to make capture work. If the boundaries cannot be
recovered, use an explicitly authorized full local evidence reset with
appropriate treatment of retained source/import data, rather than guessing
which intervals were deleted. A missing conversation registry without another
record of prior opt-in deletions cannot be distinguished from a fresh one;
backups and coordinated upgrades are therefore important.

## Damaged history policy

`history_policy.json` holds the history retention choice, saved-history AI
access and the session deletion tombstones. If the file exists but cannot be
read, is not valid JSON, or holds a wrong-typed retention, tombstone list or
generation, OpenWorkGraph fails closed instead of falling back to "keep until
I delete":

- The damaged bytes are copied, unchanged, to
  `history_policy.json.unreadable-<UTC time>` next to it. The policy file is
  then replaced by a marked damaged state, never by defaults.
- Until the person saves a retention choice again, both human and agent
  retention are "Don't keep after session" (the shortest choice offered),
  saved-history AI access and run memory are off, and the choice counts as
  not yet made. Session tombstones still legible in the damaged text are
  recovered; retention and AI access are never read back from it.
- Because some tombstones may be lost, no observation dated before the damage
  was found is stored, so late or replayed delivery cannot bring a deleted
  session back.
- Automatic cleanup deletes nothing that was saved under the unknown choice:
  startup and hourly expiry of older history, run memory and offline days is
  skipped and reported as `skipped: history_policy_damaged`. Applying "Don't
  keep" to that history would delete every saved session, which cannot be
  undone. Sessions recorded entirely after the damage was found do follow
  "Don't keep". Stores with their own consent (process logs, communications
  review) keep expiring on their own schedule. Feature stores that derive
  their own expiry from history retention (Open Work reviews and case
  declarations, the saved reconstruction review, offline days) consult the
  same guard, `retention_deletion_paused()`: while the policy is damaged they
  hide their saved items but do not delete them, and the hourly, shutdown and
  manual cleanup passes keep the saved reconstruction review too. After an
  explicit retention save they expire as usual under the new choice.
  Deletions the person asks for still happen.
- `GET /v1/history-policy` returns `policy_damaged: true` with the copy's
  name, and the History tab asks the person to choose again. Other policy
  writes (deletions, AI access, run memory) keep the damaged marker; only an
  explicit retention save replaces it. The damaged copy is left for the
  person to inspect or delete. A missing policy file is not treated as damage.

## Damaged settings file

The never-record lists (apps, websites, words in a window title) and the AI
context redaction phrases live in `config.json`. A file that exists but cannot
be read is **not** treated as empty, because that would switch these lists
back to the defaults and record windows you asked never to record:

- Every successful read or save also writes the privacy part of the file to
  `config.json.last-good` (atomically, only when it changed). While
  `config.json` is damaged, the recorder and the local server use those lists.
- With no such copy, every window is treated as on the never-record list: only
  active time is kept, with no app names, window titles, web addresses,
  interface labels or screenshots. The browser extension is told so directly
  (`never_record_everything` in `/v1/browser-context`) and stops collecting
  page titles, web addresses, business references and page text, and drops
  any it had queued, until the file is repaired.
- Full screen capture is off, AI context stays redacted (keeping the "always
  redact" phrases from the copy), Gateway sharing stays off, and other
  settings use their defaults.
- The recorder starts with a plain message instead of a JSON error. A running
  recorder keeps the lists it last read and picks up a repaired file at once.
- `/v1/capture/status` and `/v1/capture-exclusions` report
  `settings_file.state: "damaged"` with a plain explanation, shown in
  **Privacy → Never record**; the recorder heartbeat carries the same state.

Saving a setting over a damaged file is refused, so repair the file by hand or
remove it (settings then start from the defaults, and the last-good copy is
replaced at the next save).

## Auxiliary recording files and uncertain verification

The recorder serializes append/rotation of `events.jsonl` and
`events.jsonl.1` with range rewriting and verification. It checks deletion
boundaries before storing new observations, writes the durable delivery
queue before its auxiliary copy, and reports persistence failures in its
existing capture-health counters. An observation overlapping a deleted range
is not added to either raw sink. Unclassifiable pre-existing auxiliary bytes
are retained exactly rather than interpreted as clean or silently rewritten.

Verification reports `unclassifiable_collector_jsonl_rows` alongside the
outbox uncertainty count. Both prevent a clean receipt. An incomplete or
unverified deletion pauses organization sharing and does not automatically
restart the managed uploader; the dashboard explains this separately from
a successful deletion followed by a worker-launch failure. Explicitly
review/retry the purge before resuming sharing. The verifier is not a
single atomic snapshot across every store or a forensic disk-erasure
certificate.

## History retention and the recorder's raw copies

History retention (a number of days) checks the recorder's queue
(`collector_outbox.db`) and its raw copies (`events.jsonl`, `events.jsonl.1`)
on every cleanup, separately from the database. Those copies can hold
observations the database never received: rows the local API rejected or
could not read, rows still waiting for delivery, and lines whose database row
an earlier cleanup already removed. A queued row or raw line observed before
the retention cutoff for its kind (person or agent) is deleted, delivered or
not. A queued row whose time or identity cannot be read is deleted once it was
queued before both cutoffs; if either kind keeps history forever it is kept,
because its kind is unknown. Unreadable raw lines are kept byte for byte, as
with range deletion. A raw file is rewritten only when something in it has
expired, under the same lock the recorder uses to append and rotate it.

Deleting a session (by hand, at Stop/Start under "Don't keep after session",
or by retention) removes its queued rows and its raw lines too. The raw files
are rewritten under the same lock, so a line the recorder appends or a
rotation it does at that moment is neither lost nor able to carry the deleted
session's lines past the rewrite. Unreadable raw lines are kept byte for byte.

Under "Don't keep after session", startup also removes queue rows and raw
lines whose session never reached the database, for example after the
recorder crashed before delivering. A row or line goes only when all of these
hold:

- no recorder is running for this data folder (its single-instance lock is
  free). A freshly started server has not heard from a running recorder yet
  and cannot tell its session apart, so while one runs nothing is removed and
  the leftovers wait for the next startup;
- it was observed more than two minutes before the server started. A
  recorder that starts after the check begins a new session observed after
  that moment, so it is never touched;
- it is not from the session the recorder last reported to the server;
- its kind (person or agent) is the one kept only for the session.

Unreadable raw lines are kept; an unreadable queued row goes only when both
kinds are kept only for the session and it was queued before that moment.
The same check also runs when the server shuts down.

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

### Damaged outbox file

If the outbox file itself is damaged (SQLite reports it as not a database or
as malformed, for example after a power loss or a disk fault), the recorder
does not stop. When the queue is next opened, the file is moved aside and
every queued row SQLite can still read is copied into a fresh outbox, where
the normal startup check validates deliverable envelopes again. Readable
original queue timestamps and retry/block metadata survive recovery; a
non-text event key is not converted into a deliverable identity. If the
original queue timestamp is unreadable its recovered age starts at recovery.
The damaged copy is then
deleted, so no evidence is left outside the reach of deletion requests and
retention. Rows stored on the damaged pages are lost. A busy, locked or
read-only outbox is never treated as damaged. Tests:
`tests/test_collector_outbox_damaged_file.py`.

Tests: `tests/test_v057_evidence_deletion.py`,
`tests/test_retention_covers_queue_and_raw_copies.py`,
`tests/test_session_deletion_covers_raw_copies.py`,
`tests/test_evidence_deletion_receipt.py` and `tests/js/evidence_delete.test.mjs`.
