# Meeting transcription

A separate add-on that turns speech into text on your computer and saves the text in OpenWorkGraph's
encrypted store. It is off until you turn transcripts on, and it listens only between the moment you
press **Start transcribing** and the moment it stops.

It is a separate program with its own requirements. OpenWorkGraph never starts or imports it, and the
installers do not contain it. For now you need a copy of the source code and Python 3.11 or later.

## Set up

From the source folder:

```bash
python -m venv .venv-meeting
.venv-meeting/bin/pip install -r addons/meeting/requirements.txt    # Windows: .venv-meeting\Scripts\pip
.venv-meeting/bin/python -m addons.meeting model small              # or: model swedish
```

The last command shows the model's size, source, license and checksums, and asks before it downloads.
A file with the wrong size or checksum is deleted.

| Model | Download | Use it for |
| --- | --- | --- |
| `small` | 486 MB | Most languages, English included |
| `swedish` | 489 MB | Swedish only. From the National Library of Sweden (KBLab) |
| `base` | 148 MB | Slow computers. Clearly less accurate, especially outside English |

On Linux you may also need `python3-tk` and `libportaudio2` from your package manager. On macOS, the
system asks once whether your terminal may use the microphone.

## Use it

1. In OpenWorkGraph, open **Privacy**, turn on transcripts and choose how long to keep them.
2. Run `.venv-meeting/bin/python -m addons.meeting`. Add `--language sv` or another code if everyone
   speaks one language. Name the right one: with the wrong language the model tends to translate.
3. Tell everyone taking part. Tick the box that says so. It must be ticked again for each session.
4. Press **Start transcribing**. A red bar with the elapsed time and a **Stop** button stays on top of
   other windows.
5. Press **Stop**. The last words are transcribed after the microphone has closed.

`--minutes 60` sets another time limit (the default is 120, the most is 240). `--microphone NAME`
chooses an input device.

### It also stops by itself

| What happened | Text from about the last minute |
| --- | --- |
| The time limit was reached, or the microphone or sound source was lost | Saved |
| The bar was closed, minimized or hidden | Discarded |
| OpenWorkGraph was paused or closed, or transcripts were turned off | Discarded |
| The computer slept | Discarded |

Text that was already saved stays until you delete it or its time runs out. Turning transcripts off
deletes all of them.

## What is stored

- **Sound: never.** It stays in memory, at most three minutes of it, and is overwritten after it has
  been transcribed. It is not written to a file or a log. As with any program, the operating system can
  move memory to its swap file or include it in a crash report.
- **Text:** in notes of at most 4,000 characters, about once a minute, with start time, end time and the
  meeting name if you gave one. OpenWorkGraph encrypts them, masks some private details, and turns down
  a note that seems to hold a password or key. See [Captured content](CAPTURED_CONTENT.md).
- **Not stored:** who said what. The add-on does not recognize voices or judge feelings.

While transcribing, the add-on talks only to OpenWorkGraph on `127.0.0.1`. Only the `model` command uses
the internet. AI apps can read transcripts only if you turn that on separately.

## Telling people, and the law

This is general information, not legal advice.

- Rules differ between countries and states, and a transcript can count as a recording even though no
  sound is kept. In some places every person must agree first. In others it is enough that one person
  taking part knows.
- What people say is usually personal data. If you use this for work, data protection law such as the
  GDPR may apply: a legal basis, information to those taking part, and limits on use and storage time.
- Your employer, a client contract or a meeting's own rules may forbid it even where the law allows it.
- Do not use it in a conversation you are not part of. Be extra careful with health, legal, union and
  staff matters, and with children.
- The tick box is a reminder. It does not record or prove that anyone agreed. If someone objects, press
  **Stop** and delete the notes in **Privacy**.

## What it can hear

- **Microphone:** you and others in the room, on every system. With headphones on, it does not hear the
  other people in a call.
- **The computer's own sound:** only on Linux with PulseAudio or PipeWire, as an extra choice in the
  window. It follows the output that was the default when the window opened. If you switch to another
  output, open the window again. macOS and Windows need a different method that is not built.
- If both are on and the loudspeakers are loud, the same words can appear twice.

## Accuracy and speed

Measured on 2026-12-23 with 25 recorded sentences per language from Google's FLEURS test set (CC BY 4.0),
with silence and noise between them, on four cores of a 2.1 GHz server processor that was also doing other
work. The word error rate counts every wrong, missing or extra word, and also "25" for "twenty-five".

| Model | Swedish errors | English errors | Speed |
| --- | --- | --- | --- |
| `small` | 21.7% | 11.3% | 3 to 4 times faster than speech |
| `swedish` | 9.3% | unusable (82.6%) | about 3 times faster than speech |
| `base` | 41.5% | 14.6% | 5 to 8 times faster than speech |

These are clear recordings of one person reading. Expect more errors in a real meeting: people talk at
once, sit far from the microphone and use names the model does not know. Treat the text as notes, not as
a record of what was said.

One minute each of silence, white, pink and brown noise, mains hum, a tone and keyboard-like clicks gave no
text from any of the three models. Speech recognition can still invent words. The add-on removes silence before
the model and drops parts the model is unsure of, which lowers that risk but does not remove it.

If the computer cannot keep up, the oldest waiting sound is dropped and the window says how much.

## What has been tested

- **On Linux, for real:** the window, a virtual microphone and loudspeaker, the models, and saving to
  OpenWorkGraph's own server, with recorded and synthetic speech. So were stopping when the bar is
  closed, minimized or hidden, when OpenWorkGraph is paused, turned off or killed, and when a device
  disappears. A trace of the program's file and network calls during a session showed no sound file and
  no connection except to OpenWorkGraph. `scripts/smoke_meeting_transcription.py` repeats the main run.
- **With stand-ins only:** sleep, the time limit and a full or locked store.
- **Not tested:** macOS, Windows, a physical microphone and a real meeting.
