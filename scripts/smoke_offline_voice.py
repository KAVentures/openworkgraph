"""Desktop smoke test with synthesized PCM only. No sound device is imported."""
import argparse
import json
from pathlib import Path
import tempfile
import tkinter as tk
from types import SimpleNamespace
from unittest.mock import patch

from shared import offline_voice as voice


class SyntheticInput:
    def __init__(self, pcm):
        self.pcm = pcm
        self.open = False

    def RawInputStream(self, *, callback, **kwargs):
        self.callback = callback
        return self

    def start(self):
        self.open = True
        self.callback(self.pcm, len(self.pcm) // 2, None, False)

    def close(self):
        self.open = False


def main():
    import vosk
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model_dir", type=Path)
    parser.add_argument("pcm", type=Path)
    args = parser.parse_args()
    vosk.SetLogLevel(-1)
    model = vosk.Model(model_path=str(args.model_dir))
    device = SyntheticInput(args.pcm.read_bytes())

    def journey(root):
        root.update()
        frame, = root.winfo_children()
        controls = {w.cget("text"): w for w in frame.winfo_children()}
        hold = controls["Hold to speak"]
        consent = next(w for k, w in controls.items() if k.startswith("Allow one"))
        save = next(w for k, w in controls.items() if k.startswith("I confirm"))
        hold.event_generate("<ButtonPress-1>")
        assert not device.open
        hold.event_generate("<ButtonRelease-1>")
        consent.invoke()
        hold.event_generate("<ButtonPress-1>")
        assert device.open
        root.event_generate("<FocusOut>")
        assert not device.open
        hold.event_generate("<ButtonRelease-1>")
        assert save.instate(["disabled"])
        consent.invoke()
        hold.event_generate("<ButtonPress-1>")
        assert device.open
        hold.event_generate("<ButtonRelease-1>")
        assert not device.open and not options.out.exists()
        assert save.instate(["!disabled"])
        save.invoke()
        packet = json.loads(options.out.read_text())
        assert packet["intervals"][0]["category"] == "meeting"
        assert packet["intervals"][0]["declared_elapsed_seconds"] == 3600
        assert packet["capture_evidence"] is False and packet["automatic_upload"] is False
        assert "until" not in options.out.read_text()
        root.destroy()

    with tempfile.TemporaryDirectory() as tmp, patch.object(tk.Tk, "mainloop", journey):
        options = SimpleNamespace(day="2026-09-10", zone="UTC", offset="+00:00",
                                  out=Path(tmp) / "day.json")
        voice.window(options, model, device)
    print("PASS synthetic hold, focus cancellation, Vosk decode, review and portable save")


if __name__ == "__main__":
    main()
