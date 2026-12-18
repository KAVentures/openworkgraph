"""Linux synthetic voice test using an ALSA file source and real PortAudio."""
import argparse
import os
from pathlib import Path
import tempfile
import threading

from shared.offline_voice import MAX_BYTES, Take


def run(model_dir: Path, pcm: bytes, scratch: Path):
    # Load ALSA defaults for the plugin definitions, but select only the
    # temporary file-backed source. Never fall back to the default device.
    name = "owgtest" + os.urandom(8).hex()
    source = scratch / "synthetic.pcm"
    source.write_bytes(pcm)
    config = scratch / "alsa.conf"
    config.write_text(f'''</usr/share/alsa/alsa.conf>
pcm.{name}null {{ type null }}
pcm.{name} {{
  type file
  slave.pcm "{name}null"
  file "/dev/null"
  infile "{source}"
  format "raw"
  hint {{ show on description "Synthetic voice fixture" }}
}}
''')
    os.environ["ALSA_CONFIG_PATH"] = str(config)
    import sounddevice as sd
    import vosk

    index, = [i for i, d in enumerate(sd.query_devices())
              if d["name"] == name and sd.query_hostapis(d["hostapi"])["name"] == "ALSA"]
    complete = threading.Event()
    take = Take()

    class SyntheticDevice:
        CallbackAbort = sd.CallbackAbort

        @staticmethod
        def RawInputStream(*, callback, **kwargs):
            def receive(data, frames, timing, status):
                callback(data, frames, timing, status)
                if len(take.audio) >= len(pcm):
                    complete.set()
                    raise sd.CallbackStop

            return sd.RawInputStream(device=index, callback=receive, **kwargs)

    vosk.SetLogLevel(-1)
    model = vosk.Model(model_path=str(model_dir))
    try:
        take.start(SyntheticDevice, consent=True)
        if not complete.wait(10) or take.audio[:len(pcm)] != pcm:
            raise RuntimeError("Synthetic input did not match the PCM fixture")
        draft = take.finish(model, "2026-09-10", "+00:00", "UTC")
        assert draft == {"category": "meeting", "started_at": "2026-09-10T09:00:00+00:00",
                         "ended_at": "2026-09-10T10:00:00+00:00"}
        assert not take.audio and take.stream is None
    finally:
        take.cancel()
    print("PASS file-backed ALSA, PortAudio, PCM comparison, Vosk and buffer disposal")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model_dir", type=Path)
    parser.add_argument("pcm", type=Path)
    args = parser.parse_args()
    with args.pcm.open("rb") as stream:
        samples = stream.read(MAX_BYTES + 1)
    if not samples or len(samples) > MAX_BYTES or len(samples) % 2:
        parser.error("Expected a bounded synthetic signed 16-bit mono fixture")
    with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
        run(args.model_dir, samples, Path(tmp))
