"""Forms of address, regional name lists and reply-author lines protect the person."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,title,leak", [
    ("Termin mit Frau Dr. Schmidt-Weber", "Frau Dr. PERSON_", "Schmidt"),
    ("Mrs Prof. Lind", "Mrs Prof. PERSON_", "Lind"),
    ("Rendez-vous avec M. Vautrin", "M. PERSON_", "Vautrin"),
    ("Møde med fru Nielsen", "fru PERSON_", "Nielsen"),
    ("möte med herr Andersson", "herr PERSON_", "Andersson"),
    ("hr. Hansen ringede", "hr. PERSON_", "Hansen"),
])
def test_surname_after_form_of_address_is_protected(text, title, leak):
    for out in _both(text):
        assert leak not in out and title in out, out


@pytest.mark.parametrize("text", ["Size M Blue shirt", "Plan M. Budget review", "the hr team"])
def test_letters_and_words_that_look_like_titles_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks", [
    ("Mail de Thierry Fournier", ("Thierry", "Fournier")),
    ("Réunion avec Sébastien Moreau", ("Sébastien", "Moreau")),
    ("Hervé Lefèvre a écrit :", ("Hervé", "Lefèvre")),
    ("Rendez-vous avec M. Dupont", ("Dupont",)),
])
def test_french_names_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


def test_french_everyday_word_stays_readable():
    for out in _both("le Bonnet rouge"):
        assert out == "le Bonnet rouge"


@pytest.mark.parametrize("text,leaks", [
    ("Kovács Péter: jelentés", ("Kovács", "Péter")),
    ("Varga Zsófia írta", ("Varga", "Zsófia")),
    ("Molnár Eszter", ("Molnár", "Eszter")),
])
def test_hungarian_surname_first_names_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


@pytest.mark.parametrize("text,leaks", [
    ("Иван Петров написал:", ("Иван", "Петров")),
    ("Γιώργος Παπαδόπουλος έγραψε:", ("Γιώργος", "Παπαδόπουλος")),
    ("> Ольга ответила", ("Ольга",)),
])
def test_other_script_reply_authors_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


@pytest.mark.parametrize("text", ["Компания написала", "Η Εταιρεία έγραψε", "Банк написал", "Отдел продаж написал"])
def test_other_script_organisations_before_reply_verbs_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,title,leak", [
    ("Ing. Bianchetti ha scritto", "Ing.", "Bianchetti"),
    ("Avv. Verdone", "Avv.", "Verdone"),
    ("Sig.ra Russello", "Sig.ra", "Russello"),
    ("Prof.ssa Galli", "Prof.ssa", "Galli"),
    ("Lic. Zavala", "Lic.", "Zavala"),
    ("Dra. Figueiredo", "Dra.", "Figueiredo"),
    ("Mag. Huber", "Mag.", "Huber"),
    ("Dipl.-Ing. Brandstätter", "Dipl.-Ing.", "Brandstätter"),
    ("Mgr. Novotná", "Mgr.", "Novotná"),
])
def test_professional_titles_with_dot_protect_the_surname(text, title, leak):
    for out in _both(text):
        assert leak not in out and title in out, out


@pytest.mark.parametrize("text", ["Arch Linux setup", "Ing Bank app", "Arch. Review notes"])
def test_title_words_without_a_dot_stay_readable(text):
    for out in _both(text):
        assert out == text
