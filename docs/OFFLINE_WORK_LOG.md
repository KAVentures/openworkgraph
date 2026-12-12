# Offline work day declarations (initial local workflow)

Record work away from the desktop without extending automatic collection:
in-person meetings, phone calls, paper work, field work, in-person service,
training, work travel, or other activity. This is an explicit user declaration,
not observed evidence, proof of attendance, billable time, or business success.

A user enters one day's fixed-category time intervals as JSON. No customer,
patient, person, project, message, audio or free-text fields are accepted.
For example, with the input below supplied through stdin:

    [{"category":"meeting","started_at":"2026-12-12T09:00:00+01:00","ended_at":"2026-12-12T10:00:00+01:00"}]

run:

    python -m shared.offline_work_log record --day 2026-12-12 --zone Europe/Stockholm --out /absolute/private/path/day.json --confirm-self-report

On Windows use an absolute Windows path. Choose a private local directory that
is not synchronized to a third party. The command creates a new file only,
with owner-only POSIX permissions. Existing files are not overwritten. Use
your normal operating-system privacy controls; the file is not encrypted.
Review the saved file:

    python -m shared.offline_work_log review --input /absolute/private/path/day.json

The tool reports only aggregate category totals to stdout, rejects overlapping
intervals and calculates elapsed time with timezone-aware instants, including
daylight-saving transitions. Unreported time remains unknown. Review validates
the stored structure and recomputes totals, not the truth of the declaration.

This portable manual artifact deliberately does not enter OWG's automatic
evidence store, Gateway sync, MCP history, labor analytics or retention system.
There is no background writer, microphone, transcription, or AI permission.
Delete the file (and any copies) through the operating system when no longer
needed; normal OWG history deletion does not cover it. A future dashboard
journal needs explicit retention/deletion integration, privacy approval and
distinct declared-evidence provenance before it can enter contextual views.
Voice entry would require separate explicit recording consent, local
transcription, review and disposal of the audio; it is not implemented here.

## Managed dashboard journal

In the Export panel, **Offline work declarations** allows manual entry and
explicit confirmation, review and whole-day deletion. The managed journal
is distinct from portable CLI files. It requires completed saved human
history onboarding and refuses ephemeral retention, future time, overlap
with existing declared intervals or deleted evidence ranges. Retention is
the shorter of the human retention period and 30 days; an expired interval
removes its entire immutable day. The existing hourly/startup retention pass
and review-time pruning enforce this boundary. Range deletion removes any
overlapping day and independently verifies its absence in the deletion receipt.
The existing deletion tombstone also prevents re-declaration of a deleted range.
A whole-day delete in the journal does not create a global evidence tombstone.
Portable CLI files remain outside these controls.

The store is in the private local auth directory, not the event database;
there are no exports, MCP reads, auto-upload or automatic capture. A startup
module disable hides the API and dashboard card but does not stop retention
and deletion. The local filesystem is not encrypted by OWG. A dedicated
voice recorder and local transcription remain future work.
