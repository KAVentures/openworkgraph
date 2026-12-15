# Focus and switching

**Export › Focus and switching** shows how recorded foreground time on this computer was split
between apps: the uninterrupted blocks of time in one app, and how often you switched.

## How blocks are formed

Recorded focus spans are taken in order:

- Spans in the same app with gaps of at most two minutes join one **focus block**.
- A **short detour** to another app (under 30 seconds) followed by a return to the same app
  is folded into the block, and is neither a switch nor a block of its own.
- A move to another app within the gap is a **switch**.
- After a longer gap, a new block starts without counting a switch.

A block's length is the elapsed time from its first to its last span, short detours
included.

## Native document evidence within an application

The default application-and-document capture mode also uses the already
observed local file reference to distinguish different native documents with
identical window titles. The existing document debounce still applies. A file
reference identifies a path, not immutable content; saving a newer version is
not itself a document switch. A newly observed or unavailable reference can
split a span with the explicit boundary reason
`document_reference_observed` or `document_reference_unavailable`, rather
than claiming that a different document was opened. Explicit application-only
capture and hidden-title mode retain their previous boundary behavior.
The app-level report above still joins same-app spans.

Native file fingerprints are best-effort SHA-256 observations of a regular
file. The collector checks file identity, size and timestamps before and after
reading, including the resolved original path; it omits unstable observations.
Its small digest cache is keyed by file identity/version, not window title.
Explicit UNC/device-namespace paths are refused; this is not detection of every
remotely mounted filesystem or proof that a file cannot change later. On macOS,
the document pointer must match the foreground app, focused window and title
before and after the Accessibility lookup. Native APIs can be unavailable,
and no pointer is inferred in their absence. No file contents are persisted
by fingerprinting. Existing consent, exclusions and upload rules still apply.

The local resolver dictionary retains the existing JSON format. Identical
entries refresh at most once per minute; changed entries and actual subsequent
observations of deleted entries write immediately. Resolver `updated_at` is
maintenance/eviction metadata, not an observation timestamp. Current-version
collector and server writers serialize read-modify-write with a local advisory
lock; optional enrichment can be skipped under contention, while a deletion
that cannot acquire the lock raises instead of claiming success. Do not remove
the lock file while processes are running. Older concurrently running binaries
do not participate in this lock; upgrade them together. A resolver entry does
not confer evidence access, verify business facts or authorize a source action.

## Interaction and clipboard provenance

Interaction callbacks record their best-effort foreground context without
performing native document or message enrichment that the interaction event
does not retain. An unavailable callback snapshot stays unavailable: the
worker does not substitute the application visible later. Delayed target and
screenshot enrichment is optional and requires a recent (at most two seconds)
callback snapshot and a matching, non-excluded foreground app and title.
The worker checks current exclusions before processing queued interactions.
A detected mismatch remains disqualifying throughout target collection.
App/title matching is not an atomic window-identity check; it cannot establish
that the target or screenshot is exactly what was visible at action time.
The `context_observation_phase`, `target_observation_status`,
`destination_target_observation_status`, and `screenshot_observation_status`
fields describe these limits when applicable. Optional enrichment failures
do not by themselves erase a structural action; the existing interactive-target
requirement for hover events remains in force. No native lookup error text or
transient foreground guard is retained.

Clipboard links identify candidate preceding source observations, not the
contents or successful completion of a transfer. The worker requires a
persisted source, matching positive local source generation, strictly earlier
timestamp and an age inside the configured link window. Dropped, failed or
ambiguous sources cannot justify a link to an earlier superseded source.
Source generations are transient and are not written into the evidence.

While an away interval is established, the foreground loop does not perform
native window or document lookups; it records away state rather than treating
a locked or unavailable window as a capture failure. Live privacy reloads
check file identity, size and timestamps before and after reading, including
atomic replacement with unchanged modification time and size. Malformed
exclusion lists do not replace the previous valid list. These are local
best-effort consistency checks, not a transactional OS privacy guarantee.

## The report

- **Per local day**, in the time zone you choose: recorded time, focus blocks, switches,
  switches per active hour (for days with at least ten minutes recorded), and the median and
  longest block.
- **Overall**: median block, blocks of 25 minutes or more, the app pairs switched between
  most, and the ten longest blocks with their short detours.

A report covers up to 92 days. Gap and detour thresholds can be changed through the API.

Switching is not a measure of attention, productivity or quality of work; many jobs need
frequent switching. The report reads only this computer's local history.

## API (dashboard session only)

`GET /v1/focus-report?start=YYYY-MM-DD&end=YYYY-MM-DD&tz=Europe/Stockholm[&max_gap_seconds=120][&ignore_detours_seconds=30]`
