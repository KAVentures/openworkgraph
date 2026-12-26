"""Meeting transcription without a microphone, a model or a window. docs/MEETING_TRANSCRIPTION.md says what
was tested with real sound and a real model."""
from __future__ import annotations

import hashlib
import io
import json
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest

from collector.meeting import __main__ as cli
from collector.meeting import models
from collector.meeting import session as sessions
from collector.meeting.audio import RATE, Buffer, ComputerSound
from collector.meeting.client import Client, NotSaved, Refused, Unavailable
from collector.meeting.engine import Chunker, Piece, keep
from collector.meeting.session import Session, Stop

ROOT = Path(__file__).resolve().parents[1]
PAUSE = b"\1\0" * RATE  # one second of sound


class Source:
    label = "fake"

    def __init__(self):
        self.buffer, self.is_open, self.healthy = Buffer(), False, True

    def open(self):
        self.is_open = True

    def working(self):
        return self.healthy

    def close(self):
        self.is_open = False


class Engine:
    """Says one word for each second of sound it is given."""

    def __init__(self):
        self.chunkers = []

    def chunker(self):
        made = SimpleNamespace(cleared=False, heard=0)

        def feed(data, now, *, flush=False):
            seconds, made.heard = len(data) // len(PAUSE), made.heard + len(data)
            data.clear()
            return [Piece(now - seconds + n, now - seconds + n + 1, "word") for n in range(seconds)]

        def clear():
            made.cleared = True

        made.feed, made.clear = feed, clear
        self.chunkers.append(made)
        return made


class Server:
    def __init__(self):
        self.answer, self.notes, self.save_error, self.misses = True, [], None, 0

    def allowed(self):
        if self.misses:
            self.misses -= 1
            raise Unavailable("busy")
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer

    def save(self, text, started_at, ended_at, title):
        if self.save_error:
            raise self.save_error
        self.notes.append((text, started_at, ended_at, title))


@pytest.fixture
def running(monkeypatch):
    monkeypatch.setattr(sessions, "CHECK_EVERY_SECONDS", 0.05)
    source, server, engine = Source(), Server(), Engine()
    session = Session(server, engine, [source], title="Planning")
    session.start(everyone_agreed=True)
    alive = threading.Event()

    def indicator():
        while not alive.wait(0.1):
            session.seen()

    threading.Thread(target=indicator, daemon=True).start()
    yield SimpleNamespace(session=session, source=source, server=server, engine=engine, hide=alive.set)
    alive.set()
    session.stop()
    session.wait(5)


def _ends(run, reason, within=5.0):
    limit = time.monotonic() + within
    while not run.session.finished and time.monotonic() < limit:
        time.sleep(0.02)
    assert run.session.finished and run.session.reason is reason
    assert not run.source.is_open and not run.source.buffer.take()
    assert all(chunker.cleared for chunker in run.engine.chunkers)


def test_stop_closes_the_microphone_and_saves_what_was_said(running):
    running.source.buffer.add(PAUSE * 3)
    running.session.stop()
    assert not running.source.is_open  # before any transcription is waited for
    _ends(running, Stop.PERSON)
    [(text, start, end, title)] = running.server.notes
    assert text == "word word word" and title == "Planning" and start < end and start.endswith("+00:00")


@pytest.mark.parametrize("agreed", [False, None, "yes", 1])
def test_nothing_is_opened_without_everyones_agreement(agreed):
    source = Source()
    with pytest.raises(ValueError):
        Session(Server(), Engine(), [source]).start(everyone_agreed=agreed)
    assert not source.is_open


@pytest.mark.parametrize("answer, error", [(False, Refused), (Unavailable("gone"), Unavailable)])
def test_nothing_is_opened_when_openworkgraph_is_paused_off_or_gone(answer, error):
    source, server = Source(), Server()
    server.answer = answer
    with pytest.raises(error):
        Session(server, Engine(), [source]).start(everyone_agreed=True)
    assert not source.is_open


def test_a_session_and_its_agreement_are_used_once(running):
    running.session.stop()
    with pytest.raises(ValueError):
        running.session.start(everyone_agreed=True)


@pytest.mark.parametrize("answer, reason", [(False, Stop.PAUSED), (Unavailable("gone"), Stop.GONE)])
def test_pausing_turning_off_or_closing_openworkgraph_discards_the_sound(running, answer, reason):
    running.server.answer = answer
    _ends(running, reason)
    assert running.server.notes == []


def test_something_private_drops_what_was_just_heard_and_keeps_what_was_said_before(running, monkeypatch):
    monkeypatch.setattr(sessions, "PRIVATE_SECONDS", 2.0)
    running.source.buffer.add(PAUSE * 6)  # six words, one a second, the last one just now
    limit = time.monotonic() + 5
    while not running.engine.chunkers[0].heard and time.monotonic() < limit:
        time.sleep(0.02)
    time.sleep(0.1)
    running.source.buffer.add(PAUSE)
    running.session.stop(Stop.PRIVATE)
    _ends(running, Stop.PRIVATE)
    [(text, _start, end, _title)] = running.server.notes
    assert 3 <= text.count("word") <= 4  # not the last ones


def test_a_single_unanswered_question_does_not_end_the_session(running):
    running.server.misses = 1
    time.sleep(1)
    assert running.server.misses == 0 and running.session.listening


def test_a_hidden_or_closed_indicator_ends_the_session(running, monkeypatch):
    monkeypatch.setattr(sessions, "INDICATOR_SECONDS", 0.3)
    running.hide()
    _ends(running, Stop.INDICATOR)


def test_a_lost_device_ends_the_session_and_keeps_what_was_said(running):
    running.source.buffer.add(PAUSE)
    running.source.healthy = False
    _ends(running, Stop.DEVICE)
    assert [note[0] for note in running.server.notes] == ["word"]


def test_a_check_that_fails_ends_the_session(running):
    running.source.working = lambda: 1 / 0
    _ends(running, Stop.DEVICE)


def test_computer_sound_stops_when_its_output_disappears(monkeypatch):
    # The sound system would move the listener to the microphone without a word.
    sound = ComputerSound("speaker.monitor")
    sound._process, sound._next_look = SimpleNamespace(poll=lambda: None), 0.0
    monkeypatch.setattr(ComputerSound, "_ask", staticmethod(lambda *_question: "0\tmic\tnull\n"))
    assert sound.working() is False


def test_the_time_limit_ends_the_session(running):
    running.session._deadline = 0
    _ends(running, Stop.LIMIT)


def test_sleep_ends_the_session(running):
    running.session._last_wall -= 60
    _ends(running, Stop.SLEEP)


@pytest.mark.parametrize("error, reason", [
    (Refused("never_record"), Stop.REFUSED), (Refused("locked"), Stop.LOCKED), (Refused("disabled"), Stop.PAUSED),
    (Unavailable("gone"), Stop.GONE), (RuntimeError("what was said"), Stop.ENGINE)])
def test_a_failed_save_ends_the_session(running, monkeypatch, error, reason):
    monkeypatch.setattr(sessions, "SAVE_EVERY_SECONDS", 0)
    running.server.save_error = error
    running.source.buffer.add(PAUSE)
    _ends(running, reason)
    assert running.session.unsaved


def test_a_note_turned_down_for_what_it_holds_does_not_end_the_session(running, monkeypatch):
    monkeypatch.setattr(sessions, "SAVE_EVERY_SECONDS", 0)
    running.server.save_error = NotSaved("credential")
    running.source.buffer.add(PAUSE)
    time.sleep(1.2)
    assert running.session.listening and running.session.withheld == 1


def test_long_speech_is_saved_in_whole_pieces_within_the_limit(running):
    pieces = [Piece(1000.0 + n, 1001.0 + n, f"{n:04d} " + "a" * 895) for n in range(9)]
    running.session._save(list(reversed(pieces)))
    texts = [note[0] for note in running.server.notes]
    assert len(texts) == 3 and all(len(text) <= 4000 for text in texts)
    assert " ".join(texts) == " ".join(piece.text for piece in pieces)


def test_the_buffer_drops_the_oldest_sound_when_the_computer_is_too_slow():
    buffer = Buffer(limit_seconds=2)
    buffer.add(PAUSE + b"\2\0" * RATE + b"\3\0" * RATE)
    assert buffer.dropped_seconds == 1.0
    assert buffer.take() == bytearray(b"\2\0" * RATE + b"\3\0" * RATE)
    assert buffer.take() == bytearray()


@pytest.mark.parametrize("changed, kept", [
    ({}, True), ({"avg_logprob": -1.3}, False), ({"no_speech_prob": 0.7}, False),
    ({"compression_ratio": 3.0}, False), ({"text": " ... "}, False)])
def test_text_the_model_is_unsure_of_is_left_out(changed, kept):
    segment = {"avg_logprob": -0.3, "no_speech_prob": 0.1, "compression_ratio": 1.4, "text": "Hej", **changed}
    assert keep(SimpleNamespace(**segment)) is kept


@pytest.mark.parametrize("speech, seconds, cut", [
    ([], 12, 11.5), ([(1, 9)], 12, 9), ([(1, 5), (6, 12)], 12, 5.5), ([(1, 12)], 12, 0), ([(0, 28)], 28, 28)])
def test_sound_is_cut_at_pauses(speech, seconds, cut):
    assert Chunker._cut([(start * RATE, end * RATE) for start, end in speech], seconds * RATE) == cut * RATE


# --- talking to OpenWorkGraph ---------------------------------------------------------------------------------

@pytest.fixture
def local():
    seen, state = [], {"policy": {"transcript": {"enabled": True}, "recording": True}, "save": (201, {"id": "x"})}

    class Handler(BaseHTTPRequestHandler):
        def _answer(self, code, value):
            self.send_response(code)
            if code == 302:
                self.send_header("Location", "http://127.0.0.1:1/elsewhere")
            self.end_headers()
            self.wfile.write(json.dumps(value).encode())

        def do_GET(self):
            self._answer(*state.get("get", (200, state["policy"])))

        def do_POST(self):
            seen.append((self.headers["Authorization"], json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            self._answer(*state["save"])

        def log_message(self, *_args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield SimpleNamespace(client=Client(f"http://127.0.0.1:{server.server_port}", "secret"), seen=seen, state=state)
    server.shutdown()
    server.server_close()


def test_the_client_follows_the_agreed_contract(local, monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
    assert local.client.allowed()
    local.client.save("Hej", "2026-12-23T10:00:00+00:00", "2026-12-23T10:01:00+00:00", "Planning")
    assert local.seen == [("Bearer secret", {
        "kind": "transcript", "text": "Hej", "started_at": "2026-12-23T10:00:00+00:00",
        "ended_at": "2026-12-23T10:01:00+00:00", "source_title": "Planning"})]


@pytest.mark.parametrize("policy", [
    {"transcript": {"enabled": False}, "recording": True}, {"transcript": {"enabled": True}, "recording": False},
    {"transcript": {"enabled": True}}, {"transcript": {"enabled": "yes"}, "recording": True}])
def test_only_a_clear_yes_allows_a_session(local, policy):
    local.state["policy"] = policy
    assert local.client.allowed() is False


@pytest.mark.parametrize("answer", [(500, {}), (401, {}), (302, {}), (200, []), (200, {"clipboard": {}})])
def test_any_other_answer_counts_as_no_answer(local, answer):
    local.state["get"] = answer
    with pytest.raises(Unavailable):
        local.client.allowed()


@pytest.mark.parametrize("code, reason, error", [
    (403, "disabled", Refused), (403, "never_record", Refused), (409, "locked", Refused), (403, "", Refused),
    (403, "credential", NotSaved), (403, "protection_failed", NotSaved), (422, "", NotSaved), (500, "", Unavailable)])
def test_refusals_are_told_apart(local, code, reason, error):
    local.state["save"] = (code, {"detail": "no", "reason": reason})
    with pytest.raises(error):
        local.client.save("Hej", "a", "b")


@pytest.mark.parametrize("server", [
    "https://127.0.0.1:8787", "http://example.com", "http://127.0.0.1.example.com:80", "http://localhost:8787",
    "http://127.0.0.1:8787/path"])
def test_only_this_computer_is_accepted(server):
    with pytest.raises(ValueError):
        Client(server, "secret")


# --- the model ------------------------------------------------------------------------------------------------

def _model(monkeypatch, tmp_path, content=b"weights", digest=None):
    monkeypatch.setenv("OWG_MEETING_MODELS", str(tmp_path))
    files = (("model.bin", 7, digest or hashlib.sha256(b"weights").hexdigest()),)
    monkeypatch.setitem(models.MODELS, "small", models.Model("owner/name", "abc", files, "test"))
    return lambda address, timeout: io.BytesIO(content)


def test_a_model_is_kept_only_when_its_checksum_matches(monkeypatch, tmp_path):
    opener = _model(monkeypatch, tmp_path)
    assert models.installed("small") is None
    assert models.download("small", opener=opener) == models.installed("small") == tmp_path / "small"


@pytest.mark.parametrize("content", [b"weighty", b"short", b"weights and more"])
def test_a_wrong_model_file_is_not_kept(monkeypatch, tmp_path, content):
    opener = _model(monkeypatch, tmp_path, content)
    with pytest.raises(models.ModelError):
        models.download("small", opener=opener)
    assert models.installed("small") is None and list((tmp_path / "small").iterdir()) == []


def test_the_download_states_size_source_license_and_checksum():
    for name, size, source, license_name in (
            ("small", "486 MB", "https://huggingface.co/Systran/faster-whisper-small", "MIT"),
            ("swedish", "489 MB", "https://huggingface.co/KBLab/kb-whisper-small", "Apache-2.0")):
        text = models.describe(name)
        assert f"{size} from {source}" in text and license_name in text
        assert models.MODELS[name].files[1][2] in text


def test_the_window_never_opens_without_a_model_or_openworkgraph(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("OWG_MEETING_MODELS", str(tmp_path))
    monkeypatch.setenv("WORKFLOW_OBSERVER_AUTH_DIR", str(tmp_path))
    with pytest.raises(SystemExit):
        cli.main([])
    assert "python -m collector.meeting model small" in capsys.readouterr().err
    opener = _model(monkeypatch, tmp_path)
    models.download("small", opener=opener)
    with pytest.raises(SystemExit):
        cli.main(["--server", "http://127.0.0.1:9"])
    assert "not running" in capsys.readouterr().err


def test_the_swedish_model_is_not_used_for_another_language(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(models, "installed", lambda name: tmp_path if name == "swedish" else None)
    with pytest.raises(SystemExit):
        cli.main(["--language", "en"])
    assert "only for the language sv" in capsys.readouterr().err


def test_nothing_is_downloaded_without_a_yes(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("OWG_MEETING_MODELS", str(tmp_path))
    monkeypatch.setattr("builtins.input", lambda _question: "")
    monkeypatch.setattr(models, "download", lambda *_args, **_kwargs: pytest.fail("downloaded"))
    assert cli.main(["model", "small"]) == 1
    assert "Nothing was downloaded" in capsys.readouterr().out


# --- kept apart from OpenWorkGraph itself ---------------------------------------------------------------------

def test_importing_the_window_loads_no_audio_or_model_library():
    code = ("import sys, collector.meeting.__main__, collector.meeting.session; "
            "print([m for m in ('sounddevice', 'faster_whisper', 'tkinter', 'server') if m in sys.modules])")
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True)
    assert result.stdout.strip() == "[]"
