"""Webhook URLs keep their host but lose the credential path; hosted keeps connection-string hosts."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually
from token_text import plain


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,leak", [
    ("hooks.slack.com/services/T000/B000/XXXXXXXXXXXXXXXX", "XXXXXXXX"),
    ("discord.com/api/webhooks/123456789/abcDEFghiJKL", "abcDEF"),
])
def test_webhook_path_is_a_secret(text, leak):
    for out in _both(text):
        assert leak not in plain(out) and "SECRET_" in out and out.split("/")[0] == text.split("/")[0], out


def test_local_full_webhook_url_keeps_host():
    out = redact_contextually("https://hooks.slack.com/services/T000/B000/XXXXXXXXXXXXXXXX")
    assert out.startswith("https://hooks.slack.com/services/SECRET_")


def test_connection_string_host_survives_in_both_paths():
    for out in _both("postgres://admin:hunter2@db.internal:5432/app"):
        assert "hunter2" not in out and "@db.internal:5432/app" in out and "EMAIL_" not in out, out


def test_docs_mention_stays_readable():
    assert redact_contextually("see hooks.slack.com docs") == "see hooks.slack.com docs"
