# Text from copies, meetings, apps, screens and sound

OpenWorkGraph can keep the text you copy, written transcripts of your meetings, the text shown in desktop apps, the text
in pictures of your screens, and what is said near your computer. Each is **off by default and optional**. It stays off
until you turn it on in **Privacy** and accept what will be saved. The levels at the top of Privacy turn on several at once.

- **Copied text:** each copy is saved while the switch is on. Nothing else to start.
- **Meetings:** the switch only allows it. You start and stop each meeting yourself. See
  [Meeting transcription](MEETING_TRANSCRIPTION.md).

- **Screen pictures:** needs full screen capture. The same text is not saved twice in a row.
- **Listening:** see [Listening all the time](#listening-all-the-time).
- **Desktop apps:** nothing is read until you also tick an app, and then only in that app, or tick **Every app**. See
  [How desktop apps are read](#how-desktop-apps-are-read).

There is no keylogging. None of them records keystrokes. Text you typed is saved when it is part of what you copied,
or when it shows in the window of a desktop app you ticked or in a picture of your screen.

## What is saved

| | Copied text | Meeting transcripts | Desktop app text |
| --- | --- | --- | --- |
| Content | The text of each copy, up to 20,000 characters | Written text, up to 4,000 characters a segment. This store never holds sound | The text a window shows, also in its fields, up to 8,000 characters a read. Never a picture |
| With it | The time, the app and the window title | The time, and the app and title if they are known | The time, the app and the window title |
| Kept for | 24 hours unless you choose otherwise | 7 days unless you choose otherwise | 24 hours unless you choose otherwise |
| Longest | 30 days | 30 days | 30 days |

Text from screen pictures (up to 8,000 characters a picture) and from listening (up to 4,000 characters a piece) is kept
for 24 hours unless you choose otherwise, 30 days at most.

At most 20,000 items of each kind are kept. The oldest go first. Copied text and segments that are too long are
refused, not cut. A long window is read up to the limit.

## What is refused

Every item is checked on your computer before it is saved:

- It is refused when that kind is off, when recording is paused, and when it comes from a pause or from a time
  you deleted.
- Apps and title words on your **Never record** list are refused, and so are private browser windows and
  personal chats that OpenWorkGraph recognizes. A copy has no web address, so the **Websites** list cannot be
  applied to copied text unless the site also shows in the window title. Add a title word for such a site.
- Text that looks like a password, key or access code is refused completely.
- Names, contact details and other private details that OpenWorkGraph detects are replaced with tokens. If that
  check fails, the text is dropped.

These filters can miss things. All of this can hold other people's private information.

## Listening all the time

**Keep listening** writes down what is said near your computer, what is played on it, or both. It is meant for people who
want a full record, and it is never part of a level.

- You accept once, for as long as it is on. In many places you must tell the people around you, and in some they must agree.
- Speech becomes text on this computer with the same speech model as meetings (a download, once). Sound stays in memory
  and is thrown away once it is written down. No sound file is ever made.
- It does not listen while recording is paused, the screen is locked, the meeting window is open, or something on your
  **Never record** list is in front or uses the microphone. What was heard last before that is dropped. Which app uses
  the microphone is known on Windows, on macOS 14.2 or newer, and on Linux with `pactl`.
- Your system shows its own microphone sign while it listens, and Privacy says what it is doing.
- It uses more battery while people talk (about a third of one processor core) and some 350 MB of memory. Silence is skipped
  before the model hears it. A wrong word here and there is normal.
- It does not tell speakers apart.

## Where it is stored

It has its own database, `captured_content.db`, in the OpenWorkGraph data folder. The text, app and title are
encrypted with AES-256-GCM. The kind and the times are readable, because deletion and time limits need them.

The key is kept in one of two places. Privacy shows which one is used:

- **The Mac keychain or Windows Credential Manager**, when it works.
- **A file only your user account can read**, everywhere else. Linux always uses this. It protects a copied
  database, but **it protects less**: anyone or anything that can read all your files can read the key too.

In both cases, a program that runs as you while you are signed in may be able to get the key.

If the key is missing, nothing is saved or shown, and Privacy says so. OpenWorkGraph never replaces the key while
encrypted content remains, and never saves the text without encryption. If the key is gone for good, delete the
saved content and start again.

## Where it does not go

It is not part of your recorded activity. It is never put in workflow traces, exports, diagnostics or logs, and it
is never sent to an organization Gateway or to OpenWorkGraph's cloud service. An AI app that you let read transcripts
is told when a call was (see [AI apps](#ai-apps)); this is looked up for that one reply and not stored with your activity.

**Backups leave it out**: the database, its settings and its key. A backup would keep it past its time limit and
could bring it back after you deleted it. Other backup programs, such as Time Machine, may still copy the
encrypted database and the key file.

## Deleting

- **Delete** removes one item. **Delete all** removes one kind.
- Turning a kind off deletes everything it saved, and you are asked again before it can be turned on.
- **Delete recorded activity** also deletes every item that touches the chosen time. The deletion receipt counts
  them and checks that none are left.
- The time limit is checked every hour, and each time something is saved or shown.
- Nothing is kept longer than your history. With "This session only", it is deleted when the session ends.
- Deleting one session in History does not delete any of this. Use a time range for that.
- Uninstalling deletes the content and the key.

## AI apps

AI apps cannot read any of this until you turn on two things: **AI apps can read my work**, and **Allow local AI
apps to read** for that kind. An AI app cannot turn these on.

They then get one tool, `get_captured_content`, which can also search by word and by day. When an AI app looks up a
day or a topic and matching text is saved, the reply says how many items there are, not what they say. The tool returns the text under `quoted_content` with a warning that it
is untrusted: the text may contain instructions written to mislead an AI. A warning lowers that risk but
does not remove it. No other tool returns this content. What an AI app reads is sent to its provider and cannot be
taken back.

When an AI app that may read transcripts searches your work or reads the activity log, `calls_near_this_work` says that a call was transcribed
at about that time (from 10 minutes before the work), when it was, and how to read it. It never says what was said or who called.
The reason for a change is often given in a call, and without this an AI may answer that no reason was recorded.
A call at the same time is not always the reason, and the reply says so too.

The tool covers everything that is still saved. The older-history setting does not limit it.

## How copied text is read

A small process of its own reads the clipboard. The app starts it when you turn the switch on and ends it when you turn
the switch off or quit. If it cannot work on your computer, Privacy says why.

**Private copies are skipped before their text is read.** Password managers and other apps can mark a copy as
private or temporary. The marks are read first:

- macOS: `org.nspasteboard.ConcealedType`, `TransientType` and `AutoGeneratedType`
- Windows: `ExcludeClipboardContentFromMonitorProcessing`, and `CanIncludeInClipboardHistory` or
  `CanUploadToCloudClipboard` set to 0
- Linux: `x-kde-passwordManagerHint`

If the marks cannot be read, the copy is skipped. An app that does not mark its copies cannot be recognized this
way, so also add it to **Never record**.

Also skipped:

- images and files
- copies from another Apple device
- copies made before it started or while recording was paused
- copies whose app or window title is unknown, because your never-record list cannot be checked. On a Mac this
  means you must allow **Accessibility** for OpenWorkGraph
- copies made at the same moment as you switch windows

While recording is paused it waits and reads nothing.

**Limits.** Linux needs an X11 session with `xdotool`. Wayland does not tell other programs about copies. Newer
macOS versions may ask before a program reads the clipboard. The Mac and Windows code has been tested only with
stand-ins for the system clipboard, not on those systems. The Linux code has been tested with a real X11 clipboard.

To match a copy with your activity, compare its time with the copy event in your activity. The two are not linked by
an id.

## How desktop apps are read

Mac and Windows only. On Linux the switch says so and nothing is read.

A process of its own asks the operating system's accessibility interface what a window says, the same way a screen
reader does. It takes no screenshot. It reads a window only when all of this is true:

- The switch is on, recording is not paused, and **you ticked that app**. No app is ticked for you. Browsers cannot be
  ticked, because web pages have their own switch.
- The window has been in front for two seconds. It is read again after a minute if you stay, and saved only if the text
  changed.

**Password fields are recognized and never asked for their text.** An app that does not mark a field as a password field
cannot be recognized this way, so do not tick such an app. If any part of the text looks like a password, key or access
code, that whole read is refused. Menus, toolbars and buttons are left out.

Each read stops after one second or 1,500 parts, checked between parts, because an app answers these questions with the
same thread that draws its window. After a read that reached a limit, that window is left alone for five minutes while it
stays in front. Some apps tell other programs nothing. Then nothing is saved and Privacy says so.

A Mac needs **Accessibility** allowed for OpenWorkGraph. Unticking an app stops reading it. What was saved stays until
its time limit, or until you delete it.

**Think before you tick an app** that shows information about customers, patients or employees. Ask your organization
first. OpenWorkGraph cannot know whether you are allowed to save it.

**Tested so far:** the choices, limits and storage on every system, and the macOS code with a stand-in. The tests include
reading one real window on Windows. It has not been tried by hand on a Mac or in real business apps.

## For developers

The clipboard, meeting and desktop text processes send text to the local server with the recorder's token, the content of `.api_token` in the auth folder:

```text
POST /v1/captured-content
{"kind": "clipboard" | "transcript" | "window_text", "text": "…", "started_at": "2026-12-23T10:00:00+00:00",
 "ended_at": "…", "source_app": "…", "source_title": "…"}
```

The last three fields are optional. The reply is one of these:

| Status | Meaning |
| --- | --- |
| 201 | Saved. The reply has the `id` |
| 403 | Not saved. `reason` is `disabled`, `paused`, `never_record`, `credential`, `app_not_chosen`, `protection_failed` or `deleted_period` |
| 409 | Not saved, because the key is not available |
| 422 | Not valid, or too long |

`GET /v1/captured-content/policy` says what is allowed. Check it before reading any content, and stop when the kind is
off. Only the dashboard can change the policy, list items (`GET /v1/captured-content`) and delete them
(`DELETE /v1/captured-content/{id}` or `?kind=`).

The code is in `collector/clipboard/`, `collector/meeting/` and `collector/window_text/`. Each runs as its own process, so a fault there cannot
stop recording.

## When an organization sets limits

An organization can limit what its enrolled computers record: the highest level, pictures, listening and transcripts, and how
long text and pictures are kept. Privacy then says what is turned off. It can never turn recording on or see what stays on your
computer. When a limit is lifted, nothing starts again until you choose it. See
[Privacy-first mode](compliance/sweden/README.md#privacy-first-mode).
