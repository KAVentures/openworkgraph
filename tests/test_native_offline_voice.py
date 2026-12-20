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
