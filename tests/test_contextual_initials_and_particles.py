"""Initial + surname and honorific + particle surnames in captured text."""
import pytest

from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


@pytest.mark.parametrize("text,name", [
    ("J. Smith approved", "Smith"),
    ("J. Smith wrote.", "Smith"),
    ("Meeting with J. Smith today", "Smith"),
    ("mevrouw de Vries belde", "Vries"),
    ("meneer van Dijk.", "Dijk"),
    ("Herr von Weizsäcker", "Weizsäcker"),
    ("Mme de la Tour", "Tour"),
    ("Mr. de Wit-Jansen", "Jansen"),
])
def test_names_are_protected(text, name):
    out = redact_contextually(text)
    assert name not in out and "PERSON_" in out


@pytest.mark.parametrize("text", [
    "Vitamin D. Brown rice",
    "Take Vitamin D. Brown rice is fine",
    "see p. Smith",
])
def test_non_names_stay_readable(text):
    assert redact_contextually(text) == text


@pytest.mark.parametrize("text", ["Q. Brown fox", "A. Green light", "Notre Dame de Paris"])
def test_word_surnames_and_place_names_stay_readable(text):
    assert redact_contextually(text) == text
