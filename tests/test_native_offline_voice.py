"""Synthetic microphone tests. Never open a physical input device."""
import pytest

from shared import offline_voice as voice

PHRASE = "meeting zero nine zero zero until one zero zero zero"
DATE = "2026-09-10"


class Device:
    class CallbackAbort(Exception):
        pass

    def RawInputStream(self, **kwargs):
        self.callback = kwargs.pop("callback")
        assert kwargs == dict(samplerate=16000, channels=1, dtype="int16", blocksize=800)
        return self

    def start(self):
        self.open = True

    def close(self):
        self.open = False


def test_hold_consent_release_and_local_disposal(monkeypatch):
    take, device = voice.Take(), Device()
    with pytest.raises(ValueError):
        take.start(device, consent=False)
    assert not hasattr(device, "callback")
    take.start(device, consent=True)
    with pytest.raises(ValueError):
        take.start(device, consent=True)
    device.callback(b"\x00\x01", 1, None, False)

    def decode(model, data):
        assert not device.open
        assert data == b"\x00\x01"
        return PHRASE

    monkeypatch.setattr(voice, "decode", decode)
    draft = take.finish(None, DATE, "+00:00", "UTC")
    assert draft == {"category": "meeting", "started_at": DATE + "T09:00:00+00:00",
                     "ended_at": DATE + "T10:00:00+00:00"}
    assert not take.audio and take.stream is None
    with pytest.raises(ValueError):
        take.finish(None, DATE, "+00:00", "UTC")


@pytest.mark.parametrize("reason", ["timeout", "error", "oversize", "partial"])
def test_failed_capture_never_decodes(monkeypatch, reason):
    take, device = voice.Take(), Device()
    clock = [0]
    monkeypatch.setattr(voice.time, "monotonic", lambda: clock[0])
    take.start(device, consent=True)
    device.callback(b"ab", 1, None, False)
    if reason == "timeout":
        clock[0] = 15
    with pytest.raises(Device.CallbackAbort):
        data = bytes(voice.MAX_BYTES) if reason == "oversize" else b"ab"
        device.callback(data, 4 if reason == "partial" else len(data) // 2, None, reason == "error")
    with pytest.raises(ValueError):
        take.finish(None, DATE, "+00:00", "UTC")
    assert not device.open and not take.audio


def test_cancel_and_error_discard_samples(monkeypatch):
    device, take = Device(), voice.Take()
    take.start(device, consent=True)
    device.callback(b"ab", 1, None, False)
    take.cancel()
    assert not device.open and not take.audio
    take.start(device, consent=True)
    device.callback(b"cd", 1, None, False)
    monkeypatch.setattr(voice, "decode", lambda *_: "private name " + PHRASE)
    with pytest.raises(ValueError):
        take.finish(None, DATE, "+00:00", "UTC")
    assert not device.open and not take.audio


@pytest.mark.parametrize("phrase", [PHRASE.replace("until ", ""), PHRASE + " please",
    PHRASE.replace("meeting", "unknown"), PHRASE.replace("nine", "eleven"),
    PHRASE.replace("one zero", "zero eight"), PHRASE.replace("one zero", "two four")])
def test_unrecognized_or_invalid_time_refused(phrase):
    with pytest.raises(ValueError):
        voice.interval(phrase, DATE, "+00:00", "UTC")


def test_zone_offset_and_multiple_word_category():
    with pytest.raises(ValueError):
        voice.interval(PHRASE, DATE, "+02:00", "UTC")
    assert voice.interval(PHRASE.replace("meeting", "phone call"), DATE, "+00:00", "UTC")["category"] == "phone_call"


def test_release_after_deadline_discards_even_if_callbacks_stall(monkeypatch):
    device, take = Device(), voice.Take()
    clock = [0]
    monkeypatch.setattr(voice.time, "monotonic", lambda: clock[0])
    take.start(device, consent=True)
    device.callback(b"ab", 1, None, False)
    clock[0] = 16
    with pytest.raises(ValueError):
        take.finish(None, DATE, "+00:00", "UTC")
    assert not device.open and not take.audio


def test_late_callback_cannot_repopulate_or_contaminate_the_next_take():
    device, take = Device(), voice.Take()
    take.start(device, consent=True)
    stale = device.callback
    stale(b"ab", 1, None, False)
    take.cancel()
    with pytest.raises(Device.CallbackAbort):
        stale(b"cd", 1, None, False)
    assert not take.audio
    take.start(device, consent=True)
    device.callback(b"ef", 1, None, False)
    for status in (False, True):
        with pytest.raises(Device.CallbackAbort):
            stale(b"gh", 1, None, status)
    assert take.audio == b"ef" and not take.failed
    take.cancel()


def test_device_failure_discards_immediately_and_rejects_later_samples():
    device, take = Device(), voice.Take()
    take.start(device, consent=True)
    device.callback(b"ab", 1, None, False)
    for status in (True, False):
        with pytest.raises(Device.CallbackAbort):
            device.callback(b"cd", 1, None, status)
        assert not take.audio and take.failed
    take.cancel()


def test_sleep_during_a_take_discards_it(monkeypatch):
    # Monotonic time stops during system sleep on Linux and macOS.
    device, take = Device(), voice.Take()
    wall = [1_800_000_000.0]
    monkeypatch.setattr(voice.time, "monotonic", lambda: 0)
    monkeypatch.setattr(voice.time, "time", lambda: wall[0])
    monkeypatch.setattr(voice, "decode", lambda *_: pytest.fail("take spanning sleep was decoded"))
    take.start(device, consent=True)
    device.callback(b"ab", 1, None, False)
    wall[0] += 3600
    with pytest.raises(Device.CallbackAbort):
        device.callback(b"cd", 1, None, False)
    with pytest.raises(voice.TimeLimit):
        take.finish(None, DATE, "+00:00", "UTC")
    assert not device.open and not take.audio


@pytest.mark.parametrize("value", [None, 1, "yes", "true"])
def test_only_literal_true_counts_as_consent(value):
    device, take = Device(), voice.Take()
    with pytest.raises(ValueError):
        take.start(device, consent=value)
    assert not hasattr(device, "callback") and take.stream is None


def test_model_error_mid_transcription_clears_audio_and_writes_nothing(monkeypatch, tmp_path):
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    device, take = Device(), voice.Take()
    take.start(device, consent=True)
    device.callback(b"ab", 1, None, False)

    def crash(model, audio):
        assert audio == b"ab" and not device.open
        raise MemoryError("model crashed")

    monkeypatch.setattr(voice, "decode", crash)
    with pytest.raises(voice.ModelFailed):
        take.finish(None, DATE, "+00:00", "UTC")
    assert not take.audio and take.stream is None
    assert list(tmp_path.iterdir()) == []


def test_missing_model_library_is_a_model_failure(monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, "vosk", None)
    device, take = Device(), voice.Take()
    take.start(device, consent=True)
    device.callback(b"ab", 1, None, False)
    with pytest.raises(voice.ModelFailed):
        take.finish(None, DATE, "+00:00", "UTC")
    assert not take.audio


def test_decode_uses_only_the_local_model_and_fixed_grammar(monkeypatch):
    import json
    import sys
    from types import ModuleType
    seen = {}

    class Recognizer:
        def __init__(self, model, rate, grammar):
            seen.update(model=model, rate=rate, grammar=json.loads(grammar))

        def AcceptWaveform(self, data):
            seen["audio"] = data

        def FinalResult(self):
            return json.dumps({"text": PHRASE})

    fake = ModuleType("vosk")
    fake.KaldiRecognizer = Recognizer
    monkeypatch.setitem(sys.modules, "vosk", fake)
    assert voice.decode("local-model", bytearray(b"ab")) == PHRASE
    assert seen["model"] == "local-model" and seen["rate"] == 16000 and seen["audio"] == b"ab"
    assert seen["grammar"][-1] == "[unk]" and "meeting" in seen["grammar"]


def test_voice_module_has_no_network_or_file_upload_path():
    import ast
    from pathlib import Path
    tree = ast.parse(Path(voice.__file__).read_text())
    names = {alias.name.split(".")[0] for node in ast.walk(tree)
             if isinstance(node, (ast.Import, ast.ImportFrom)) for alias in node.names}
    names |= {node.module.split(".")[0] for node in ast.walk(tree)
              if isinstance(node, ast.ImportFrom) and node.module}
    assert not names & {"socket", "urllib", "http", "requests", "httpx", "aiohttp", "tempfile", "wave"}


def test_check_reports_device_stop_and_limit_without_decoding(monkeypatch):
    clock = [0]
    monkeypatch.setattr(voice.time, "monotonic", lambda: clock[0])
    device, take = Device(), voice.Take()
    assert take.check() is None
    take.start(device, consent=True)
    device.callback(b"ab", 1, None, False)
    assert take.check() is None and device.open
    device.active = False
    assert take.check() is voice.DeviceStopped
    assert not device.open and not take.audio and take.stream is None
    take.start(device, consent=True)
    clock[0] = voice.SECONDS
    assert take.check() is voice.TimeLimit and not device.open
