# Meeting transcription

Turns speech into text on your computer and saves the text in OpenWorkGraph's encrypted store. It is off until you
turn transcripts on in Privacy, and it listens only between the moment you press **Start transcribing** and the moment
it stops. When a call starts it can ask you first, every time.

## Set up

1. In OpenWorkGraph, open **Privacy**, turn on **Save meeting transcripts** and choose how long to keep them.
2. Choose a speech model and press **Download speech model**. The first time this also downloads speech recognition itself
   (61 MB on macOS, 94 MB on Windows, 114 MB on Linux) from pypi.org, because the installer leaves it out. This is needed once. After that it works without internet.
   A file with the wrong size or checksum is deleted.

| Model | Download | Use it for |
| --- | --- | --- |
| `small` | 486 MB | Most languages, English included |
| `swedish` | 489 MB | Swedish only. From the National Library of Sweden (KBLab) |
| `base` | 148 MB | Slow computers. Clearly less accurate, especially outside English |

It needs macOS 14 or newer on Apple silicon, 64-bit Windows, or Linux with glibc 2.28 or newer.

On Linux you may also need `libportaudio2` from your package manager. On macOS, the system asks once whether
OpenWorkGraph may use the microphone.

## Use it

**It asks when a call starts.** While transcripts are on, OpenWorkGraph checks every two seconds which app uses the microphone. When that is a
known meeting app (such as Zoom, Teams, Slack, Webex, Discord or FaceTime) or a browser for five seconds, a window asks
whether to transcribe that call. It does not listen to find this out. Press **No, not this call**, or ignore the window: it closes when
the call ends, and nothing is recorded. Each new call is asked about again. You can turn this off under **Ask me when a call
starts**. A voice message or dictation in one of those apps can also bring up the question. Apps that are not known, and
calls you join without a microphone, do not.

You can also start it yourself:

1. In **Privacy**, press **Open meeting window**.
2. Name the meeting if you like.
3. Tell everyone taking part. Tick the box that says so. It must be ticked again for each session.
4. Press **Start transcribing**. A red bar with the elapsed time and a **Stop** button stays on top of
   other windows.
5. Press **Stop**. The last words are transcribed after the microphone has closed.

A session ends after two hours at most. It uses the system's default microphone. `python -m collector.meeting --help`
lists choices for the language, microphone and time limit. Name the right language: with the wrong one the model tends
to translate.

### It also stops by itself

| What happened | Text from about the last minute |
| --- | --- |
| The call that it asked about ended: that app has not used the microphone for 45 seconds. Some browsers let go of it while you are muted, so the window says beforehand that it will stop, and **Keep transcribing** keeps it going | Saved |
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
- **Not stored:** who said what. It does not recognize voices or judge feelings.

While transcribing, the meeting window talks only to OpenWorkGraph on `127.0.0.1`. Only the model download uses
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
- **The computer's own sound:** in a call, the other people. It is an extra choice in the window, already ticked when the
  window asks about a call. It is everything the computer plays, so music and other apps count too.
  - **Windows:** needs no permission. If calls have their own output, such as a headset, both outputs are heard. It
    follows you to another output.
  - **macOS:** needs **Screen & System Audio Recording** in System Settings, Privacy & Security. macOS has no
    separate permission for this method. OpenWorkGraph asks for sound only and receives no picture. After you allow it, open the window again.
  - **Linux:** needs PulseAudio or PipeWire. It follows the output that was the default when transcribing started.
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
text from any of the three models. Speech recognition can still invent words. OpenWorkGraph removes silence before
the model and drops parts the model is unsure of, which lowers that risk but does not remove it.

If the computer cannot keep up, the oldest waiting sound is dropped and the window says how much.

## What has been tested

- **On Linux, for real:** the window, a virtual microphone and loudspeaker, the models, and saving to
  OpenWorkGraph's own server, with recorded and synthetic speech. So were stopping when the bar is
  closed, minimized or hidden, when OpenWorkGraph is paused, turned off or killed, and when a device
  disappears. A trace of the program's file and network calls during a session showed no sound file and
  no connection except to OpenWorkGraph. `scripts/smoke_meeting_transcription.py` repeats the main run.
- **A call, on Linux, for real:** a program named "zoom" used the virtual microphone. The window asked after 6 seconds, and nothing
  listened before it was answered. After a yes, both sides were transcribed. It stopped by itself after the call ended.
- **Windows:** noticing which app uses the microphone, on a real Windows build machine. That machine has no sound output, so the
  code that reads sound ran under Wine: a 440 Hz tone arrived with the right pitch, loudness and length. Wine cannot listen to an output, so
  it was given an input with the same sound.
- **macOS:** on a real macOS build machine the source opens, keeps running and closes. No voices were played.
- **With stand-ins only:** sleep, the time limit, a full or locked store, and changing the sound output on Windows.
- **Not tested:** a real call on macOS or Windows, a physical microphone and a real meeting.
