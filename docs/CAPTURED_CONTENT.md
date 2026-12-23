# Copied text and meeting transcripts

OpenWorkGraph does not read your clipboard or your microphone. If you want it to keep the text you copy, or
transcripts of your meetings, you can add that yourself. It takes two separate steps for each kind:

1. Turn on saving in **Privacy → Copied text and meeting transcripts**, and accept what will be saved.
2. Start the add-on for it. Add-ons are separate programs. OpenWorkGraph never starts them.

There is no keylogging. No add-on records keystrokes, and none is planned.

## What is saved

| | Copied text | Meeting transcripts |
| --- | --- | --- |
| Content | The text of each copy, up to 20,000 characters | Written text, up to 4,000 characters a segment. This store never holds sound |
| With it | The time, the app and the window title | The time, and the app and title if the add-on sends them |
| Kept for | 24 hours unless you choose otherwise | 7 days unless you choose otherwise |
| Longest | 30 days | 30 days |

At most 5,000 items of each kind are kept. The oldest go first. Text that is too long is refused, not cut.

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

These filters can miss things. Copied text and transcripts can hold other people's private information.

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
is never sent to an organization Gateway or to OpenWorkGraph's cloud service.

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
- Deleting one session in History does not delete copied text or transcripts. Use a time range for that.
- Uninstalling deletes the content and the key.

## AI apps

AI apps cannot read any of this until you turn on two things: **AI apps can read my work**, and **Allow local AI
apps to read** for that kind. An AI app cannot turn these on.

They then get one tool, `get_captured_content`. It returns the text under `quoted_content` with a warning that it
is untrusted: text you copied may contain instructions written to mislead an AI. A warning lowers that risk but
does not remove it. No other tool returns this content. What an AI app reads is sent to its provider and cannot be
taken back.

The tool covers everything that is still saved. The older-history setting does not limit it.

## The clipboard add-on

The installers leave out all clipboard-reading code, so the add-on is run from the source code for now. There is no
installer for it yet.

1. Download the source code and open a terminal in its folder.
2. Run it with the Python that came with your OpenWorkGraph. `INSTALL` stands for the folder it is installed in:

   | | Folder |
   | --- | --- |
   | macOS | `~/Library/Application Support/WorkflowObserver` |
   | Windows | `%LOCALAPPDATA%\OpenWorkGraph` |
   | Linux | `~/.local/share/openworkgraph` |

   ```text
   INSTALL/.venv/bin/python -m addons.clipboard --auth-dir INSTALL/data/auth
   ```

   On Windows the program is `INSTALL\.venv\Scripts\python.exe`. If there is no `.venv` folder there, run
   `uv sync` in the source code folder and use its `.venv` instead. If you run OpenWorkGraph from the source code,
   `python -m addons.clipboard` is enough.

It prints one line for each copy, saying whether it was saved or why not. It never prints the text. Press Ctrl+C to
stop it.

**Private copies are skipped before their text is read.** Password managers and other apps can mark a copy as
private or temporary. The add-on reads the marks first:

- macOS: `org.nspasteboard.ConcealedType`, `TransientType` and `AutoGeneratedType`
- Windows: `ExcludeClipboardContentFromMonitorProcessing`, and `CanIncludeInClipboardHistory` or
  `CanUploadToCloudClipboard` set to 0
- Linux: `x-kde-passwordManagerHint`

If the marks cannot be read, the copy is skipped. An app that does not mark its copies cannot be recognized this
way, so also add it to **Never record**.

The add-on also skips:

- images and files
- copies from another Apple device
- copies made before it started or while recording was paused
- copies whose app or window title is unknown, because your never-record list cannot be checked. On a Mac this
  means you must allow **Accessibility** for the program you start it from, such as Terminal
- copies made at the same moment as you switch windows

It stops when you turn saving off or when OpenWorkGraph stops. While recording is paused it waits and reads nothing.

**Limits.** Linux needs an X11 session with `xdotool`. Wayland does not tell other programs about copies. Newer
macOS versions may ask before a program reads the clipboard. The Mac and Windows code has been tested only with
stand-ins for the system clipboard, not on those systems. The Linux code has been tested with a real X11 clipboard.

To match a copy with your activity, compare its time with the copy event in your activity. The two are not linked by
an id.

## For add-on authors

An add-on sends text to the local server with the recorder's token, the content of `.api_token` in the auth folder:

```text
POST /v1/captured-content
{"kind": "clipboard" | "transcript", "text": "…", "started_at": "2026-12-23T10:00:00+00:00",
 "ended_at": "…", "source_app": "…", "source_title": "…"}
```

The last three fields are optional. The reply is one of these:

| Status | Meaning |
| --- | --- |
| 201 | Saved. The reply has the `id` |
| 403 | Not saved. `reason` is `disabled`, `paused`, `never_record`, `credential`, `protection_failed` or `deleted_period` |
| 409 | Not saved, because the key is not available |
| 422 | Not valid, or too long |

`GET /v1/captured-content/policy` says what is allowed. Check it before reading any content, and stop when the kind is
off. Only the dashboard can change the policy, list items (`GET /v1/captured-content`) and delete them
(`DELETE /v1/captured-content/{id}` or `?kind=`).

Add-ons live in `addons/`. The recorder, the server and the installers must never import, start or include them.
Tests check this.
