"""Listening all the time: only while it is on, never while recording is paused or something private is in use."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from collector.meeting import always
from collector.meeting.audio import DeviceLost
from collector.meeting.client import Client, Unavailable
from collector.meeting.session import Session, Stop


def rules(**change):
    return {"enabled": True, "recording": True, "meeting": False, "listen_to": "both", **change}


class Fake:
    """A client whose settings change over time, and the sessions that were started."""

    def __init__(self, *policies):
        self.policies, self.states, self.sessions = list(policies), [], []

    def policy(self):
        found = self.policies.pop(0) if len(self.policies) > 1 else self.policies[0]
        if found is None:
            raise Unavailable
        return found

    def make(self, listen_to):
        self.sessions.append(FakeSession(listen_to))
        return self.sessions[-1]


class FakeSession:
    def __init__(self, listen_to, lasts=3):
        self.listen_to, self.lasts, self.reason, self.started, self.seen_count = listen_to, lasts, None, False, 0

    listening = property(lambda self: self.started and self.reason is None)

    @property
    def finished(self):
        self.lasts -= 1
        if self.lasts < 0 and self.reason is None:
            self.reason = Stop.LIMIT
        return self.reason is not None

    def start(self, *, everyone_agreed):
        assert everyone_agreed
        self.started = True

    def seen(self):
        self.seen_count += 1

    def stop(self, reason):
        self.reason = reason


def go(fake, private=lambda: False, make=None):
    return always.run(fake, make or fake.make, private, report=fake.states.append, sleep=lambda _seconds: None)


def test_it_goes_on_with_a_new_session_until_it_is_turned_off():
    fake = Fake(rules(), rules(listen_to="microphone"), rules(enabled=False))
    assert "turned off" in go(fake)
    assert [session.listen_to for session in fake.sessions] == ["both", "microphone"]
    assert all(session.seen_count for session in fake.sessions)


@pytest.mark.parametrize("change, state", [({"recording": False}, "waiting"), ({"meeting": True}, "meeting")])
def test_it_does_not_listen_while_paused_or_during_a_transcribed_meeting(change, state):
    fake = Fake(rules(**change), rules(enabled=False))
    go(fake)
    assert fake.sessions == [] and fake.states == [state]


def test_it_does_not_start_and_stops_at_once_for_something_never_recorded():
    fake = Fake(rules(), rules(enabled=False))
    go(fake, private=lambda: True)
    assert fake.sessions == []
    fake, answers = Fake(rules(), rules(enabled=False)), iter([False, False, True])
    go(fake, private=lambda: next(answers))
    assert fake.sessions[0].reason is Stop.PRIVATE and not Stop.PRIVATE.finishes


def test_a_missing_model_or_microphone_is_told_and_tried_again():
    def lost(_listen_to):
        raise DeviceLost
    fake = Fake(rules(), rules(enabled=False))
    go(fake, make=lambda _listen_to: None)
    assert fake.states == ["no_model"]
    with pytest.raises(DeviceLost):
        Session(object(), object(), [], minutes=5)


def test_when_the_never_record_check_fails_it_does_not_listen(monkeypatch):
    monkeypatch.setattr("collector.platform.active_window", lambda: 1 / 0)
    assert always.NeverRecorded()() is True


@pytest.mark.parametrize("name, private", [
    ("org.whispersystems.signal-desktop", True), (r"C:#Users#me#AppData#Local#Programs#signal-desktop#Signal.exe", True),
    ("zoom", False)])
def test_a_private_app_that_uses_the_microphone_in_the_background_counts(monkeypatch, tmp_path, name, private):
    config = tmp_path / "config.json"
    config.write_text("{}")
    monkeypatch.setenv("WORKFLOW_OBSERVER_CONFIG", str(config))
    monkeypatch.setattr("collector.platform.active_window", lambda: SimpleNamespace(app="Books", title="Invoice 118"))
    monkeypatch.setattr("collector.platform.screen_locked", lambda: False)
    monkeypatch.setattr("collector.meeting.calls.names_on_microphone", lambda: [name])
    assert always.NeverRecorded()() is private


def test_its_text_is_saved_as_sound_not_as_a_meeting():
    sent = []
    for kind in (Client, always.SoundClient):
        client = kind(token="x")
        client._call = lambda _path, body=None: sent.append(body)
        client.save("Hello there", "2026-01-01T10:00:00Z", "2026-01-01T10:00:20Z")
    assert [body["kind"] for body in sent] == ["transcript", "sound"]
