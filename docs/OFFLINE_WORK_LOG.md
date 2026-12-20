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
needed. Normal OWG history deletion does not cover portable files.
The optional desktop voice helper below saves to the managed journal instead,
unless you ask it for a portable file.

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

Each managed save writes and syncs a private staging file before publishing
the day under an exclusive name. The next journal operation after a process
exit discards an unpublished draft or keeps the published day. Review the
day list before retrying. Other OWG processes wait for the journal lock
before recovery. Use a local filesystem supporting hard links on POSIX.
Windows uses an exclusive rename. These safeguards cover interrupted
processes. They do not guarantee recovery after hardware failure or repair
corrupt files created by older releases.
The existing deletion tombstone also prevents re-declaration of a deleted range.
A whole-day delete in the journal does not create a global evidence tombstone.
Portable CLI files remain outside these controls.

The store is in the private local auth directory, not the event database;
there are no exports, MCP reads, auto-upload or automatic capture. A startup
module disable hides the API and dashboard card but does not stop retention
and deletion. The local filesystem is not encrypted by OWG. The browser pilot and the native helper below both use the managed journal.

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

## Native hold-to-talk entry

The optional source-runtime helper uses Tk, PortAudio, sounddevice 0.5.3
and Vosk 0.3.45. Install the optional libraries and a trusted English Vosk
model locally before use. The helper loads only the supplied model directory.
It never requests downloads, cloud recognition, background listening or AI
access.

    python -m shared.offline_voice --model-dir /path/to/vosk-model-small-en-us-0.15 \
      --day 2026-09-10 --zone Europe/Stockholm --offset=+02:00

The confirmed interval goes into the managed journal above, so your history
retention and time-range deletion remove it like any dashboard entry. The
helper refuses to start, before opening the microphone, when the journal
cannot keep a declaration: history setup not finished, or history set to
"This session only". Each take adds its interval to that day's journal
entry, so several takes a day are kept together; a take that overlaps a
saved interval, or uses a different time zone for an already saved day, is
refused. Deleting any part of the day deletes the whole day. Pass `--out /private/day.json` (a new absolute path in a private,
unsynchronized directory) only if you want a portable file instead; that file
is outside retention and deletion and must be deleted manually.

Check the microphone consent box for one take, then hold **Hold to speak**.
Say a category followed by four digits for each 24-hour time, separated by
“until”. For example, “meeting zero nine zero zero until one zero zero zero”.
The categories are meeting, phone call, paper work, field work, in person
service, training, travel for work and other. Use one date and one UTC
offset for both times. Enter intervals across a clock change manually.

The microphone opens only while the button is held and only while the
consent box is checked. The box stays checked during the take and clears
after it, so each take needs its own consent. Unchecking it during a take
closes the microphone and discards the recording and any draft. This
consent is separate from screen capture, Observe and AI access; none of
them turns the microphone on, and it turns none of them on.

Release to stop the microphone before local recognition. The app drops
the recording on Escape, focus loss (also when the release is lost because
another window took focus), hiding, stream error, a microphone that stops
delivering audio, the 15-second limit, or system sleep during a take. The
status line stops saying "Recording" as soon as the microphone closes, and
names the reason: no microphone, no audio received, microphone stopped or
disconnected, time limit or sleep, or a local speech model failure. None
of these closes the window; check the box and try again.

It uses 16 kHz mono signed 16-bit audio in memory. It clears its sample
buffer after each take, also when recognition raises an error. Neither
audio nor transcript is written by OWG, including to temporary
directories, and nothing is sent over the network. Only the category and
two times are kept for review; any other recognized words are discarded.
This is not a guarantee of OS-level memory erasure. The recognizer can
mishear words as valid categories or digits, so check the displayed interval.
Only a separate confirmation saves the self-report. Cancel or close to
discard it. With `--out`, portable files must be deleted manually and do not
enter the managed journal or its retention system.

### Synthetic verification

The Linux smoke test ran with an isolated Tk window, simulated input stream
and real local Vosk English model (archive SHA-256
`30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498`).
It verifies consent, cancellation, recognition and the structured save.
It does not verify physical microphone support or real-world accuracy.

    espeak-ng -v en-us -s 135 --stdout "meeting zero nine zero zero until one zero zero zero" |
      ffmpeg -loglevel error -i pipe:0 -ar 16000 -ac 1 -f s16le /tmp/owg-synthetic.pcm
    xvfb-run -a python -m scripts.smoke_offline_voice /path/to/vosk-model-small-en-us-0.15 /tmp/owg-synthetic.pcm

For a Linux audio-stack check, use the same synthetic PCM with ALSA's file
plugin, PortAudio and sounddevice installed. Run this in its own process.

    python -m scripts.smoke_voice_portaudio /path/to/vosk-model-small-en-us-0.15 /tmp/owg-synthetic.pcm

The test selects a uniquely named file-backed ALSA input and has no default
device fallback. It compares all supplied bytes before recognition, checks
the expected one-hour meeting, and verifies that the stream and sample buffer
are cleared. It passed with 152,708 bytes of synthetic speech on Linux.
The file plugin does not reproduce physical device timing or OS microphone
permissions.

A failed stream discards buffered samples immediately. Late device callbacks
from a discarded take cannot append to the next take. If a declaration write
or sync fails, OWG attempts to remove the newly created incomplete file so
the same path can be retried. A process crash or power failure may still
leave a file. Inspect it before retrying. Existing files are never overwritten.
