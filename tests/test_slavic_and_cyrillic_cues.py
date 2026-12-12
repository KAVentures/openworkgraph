"""Cyrillic/Greek greetings and inflected Polish/Czech names after a meeting cue are protected."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,leak", [
    ("Привет, Ольга!", "Ольга"),
    ("Здравствуйте, Иван Петрович", "Петрович"),
    ("Γεια σου Μαρία", "Μαρία"),
    ("Spotkanie z Łukaszem Wiśniewskim", "Wiśniewskim"),
    ("Schůzka s Petrem Novákem", "Novákem"),
    ("Sastanak s Ivanom Horvatom", "Horvatom"),
    ("Poziv sa Markom Petrovićem", "Petrovićem"),
    ("Sestanek z Anjo Novak", "Anjo"),
    ("Sastanak s Timom Horvatom", "Timom"),
])
def test_greeted_and_inflected_names_are_protected(text, leak):
    for out in _both(text):
        assert leak not in out and "PERSON_" in out, out


@pytest.mark.parametrize("text", ["Rozmowa z Zarządem", "Schůzka s Vedením", "Sastanak s Upravom", "Razgovor s Klijentom", "Spotkanie z klientem", "с PR"])
def test_groups_and_lowercase_nouns_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks", [
    ("Toplantı: Ayşe Yılmaz", ("Ayşe", "Yılmaz")),
    ("Meeting with Łukasz Wiśniewski", ("Łukasz", "Wiśniewski")),
    ("Call with Ștefan Popescu", ("Ștefan", "Popescu")),
    ("Şule Kılıç approved the PR", ("Şule", "Kılıç")),
    ("Attendees: Ayşe, Łukasz", ("Ayşe", "Łukasz")),
    ("Mehmet Yilmaz approved the PR", ("Mehmet", "Yilmaz")),
])
def test_names_with_latin_extended_letters_are_whole_words(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


@pytest.mark.parametrize("text,leaks", [
    ("meeting with ayşe yılmaz", ("ayşe", "yılmaz")),
    ("hej łukasz", ("łukasz",)),
    ("Cc: şule, gökhan", ("şule", "gökhan")),
])
def test_lowercase_names_with_extended_letters_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


def test_capitalised_extended_name_is_one_token_not_a_lowercase_single():
    for out in _both("Meeting with Łukasz Wiśniewski"):
        assert out.count("PERSON_") == 1 and "Wiśniewski" not in out, out


def test_folding_keeps_nordic_words_readable():
    for out in _both("lön och bonus"):
        assert out == "lön och bonus"
