import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


@pytest.mark.parametrize(
    "text,name",
    [
        ("Feedback from Yuki", "Yuki"),
        ("Invitation: Sync w/ Olumide @ Thu", "Olumide"),
        ("Call with Anna Kowalski", "Kowalski"),
        ("Kiran Nair joined", "Nair"),
        ("Meera Gupta", "Gupta"),
    ],
)
def test_common_world_names_are_protected(text, name):
    assert name not in redact_contextually(text)


@pytest.mark.parametrize("text", ["LAN party", "Jun 12", "Ask me anything AMA"])
def test_name_like_words_stay_readable(text):
    assert redact_contextually(text) == text


@pytest.mark.parametrize(
    "text,handle",
    [
        ("Reviewer: j.doe", "j.doe"),
        ("Assigned to: anna.berg", "anna.berg"),
        ("Assignee: @k_lund", "k_lund"),
        ("Handläggare: lars.ek", "lars.ek"),
    ],
)
def test_person_handles_after_a_role_label_are_protected(text, handle):
    hosted = PublicRedactor(secret="s" * 32, principal="p").text
    for out in (redact_contextually(text), hosted(text)):
        assert handle not in out and "PERSON_" in out


@pytest.mark.parametrize(
    "text",
    [
        "Owner: package.json",
        "Owner: example.com",
        "Owner: team_platform",
        "Author: github.actions",
        "Created by: system.bot",
        "Reviewers: none",
        "Assigned to: me",
    ],
)
def test_files_domains_and_bots_after_a_role_label_stay_readable(text):
    assert redact_contextually(text) == text


@pytest.mark.parametrize(
    "text,handle",
    [
        ("Assigned to: mkowalski", "mkowalski"),
        ("Reviewer: jsmith", "jsmith"),
        ("Owner: dmiller", "dmiller"),
        ("Handläggare: kandersson", "kandersson"),
    ],
)
def test_initial_and_surname_handles_after_a_role_label_are_protected(text, handle):
    out = redact_contextually(text)
    assert handle not in out and "PERSON_" in out


@pytest.mark.parametrize(
    "text", ["Owner: finance", "Owner: hiring", "Owner: sharding", "Owner: layers", "Owner: platform", "Assignee: unassigned"]
)
def test_role_words_after_a_role_label_stay_readable(text):
    assert redact_contextually(text) == text
