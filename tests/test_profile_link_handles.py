"""Personal profile and payment link handles are tokenized; site sections stay readable."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually
from shared.core.sensitive_identifiers import redact_sensitive_identifiers


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,leak", [
    ("see linkedin.com/in/jane-doe-123 for details", "jane-doe"),
    ("paypal.me/janedoe", "janedoe"),
    ("venmo.com/u/Jane-Doe-7", "Jane-Doe"),
    ("cash.app/$janedoe", "janedoe"),
    ("t.me/janedoe", "janedoe"),
    ("youtube.com/@janedoe", "janedoe"),
])
def test_profile_handles_are_tokenized(text, leak):
    for out in _both(text):
        assert leak not in out and "USER_" in out, out


def test_same_handle_gets_one_token_across_sites():
    out = redact_sensitive_identifiers("paypal.me/JaneDoe and x.com/janedoe")
    tokens = [w.rsplit("/", 1)[-1] for w in out.split() if "USER_" in w]
    assert len(tokens) == 2 and tokens[0] == tokens[1]


@pytest.mark.parametrize("text", [
    "x.com/home", "instagram.com/explore", "linkedin.com/company/acme", "github.com/janedoe/project",
])
def test_site_sections_and_code_hosts_stay_readable(text):
    assert redact_sensitive_identifiers(text) == text
