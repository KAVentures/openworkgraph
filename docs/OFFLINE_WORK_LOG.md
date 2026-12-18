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
and deletion. The local filesystem is not encrypted by OWG. A dedicated native
voice recorder remains future work; an optional browser pilot is described below.

## Experimental local voice entry

Set `OWG_OFFLINE_VOICE_PILOT=1` before starting the local dashboard. The
default remains off. Expand the local voice section and explicitly check
the already installed English (en-US) speech pack, then start a single
short dictation. The browser must implement SpeechRecognition.processLocally
and report availability with processLocally=true. OWG never requests a
language pack install, cloud fallback, MediaRecorder, raw audio file or
remote transcription endpoint. See the [MDN local recognition API](https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition/processLocally)
and [availability contract](https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition/available_static).

The pilot accepts only a fixed category followed by a 24-hour time range
("meeting 09:00 to 10:00"). The user supplies an explicit UTC offset and
reviews the parsed draft before applying it to the manual form. A second
confirmation is required before storage. Unrecognized phrases and arbitrary
transcript text are discarded, not logged or sent to the server. A single
session is bounded to 15 seconds; cancel, blur, hidden page, closing the
section and range deletion clear the pending draft and abort recognition.
This feature trusts the browser's local-processing implementation; OWG
does not independently attest browser networking or OS microphone behavior.
It is not a continuous recorder, meeting transcription system or general
voice assistant. Unsupported browsers/languages retain manual entry.
Synthetic state-machine tests do not establish actual microphone quality,
browser support or real-world transcription accuracy.
