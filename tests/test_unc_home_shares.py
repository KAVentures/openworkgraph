"""Account names in network home-share paths are tokenized like local home folders."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually
from shared.core.sensitive_identifiers import redact_sensitive_identifiers


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,user", [
    ("\\\\fileserver\\home$\\pshah\\budget.xlsx", "pshah"),
    ("\\\\nas\\users\\anna.berg\\docs", "anna.berg"),
])
def test_home_share_account_is_tokenized(text, user):
    for out in _both(text):
        assert user not in out and "USER_" in out, out


def test_home_share_and_home_folder_share_a_token():
    share = redact_sensitive_identifiers("\\\\fileserver\\home$\\pshah\\x").split("\\")[4]
    assert redact_sensitive_identifiers("/Users/pshah/x").split("/")[2] == share


@pytest.mark.parametrize("text", ["\\\\nas\\shared\\finance\\q3.xlsx", "\\\\nas\\home$\\public\\x"])
def test_team_shares_and_generic_accounts_stay_readable(text):
    for out in _both(text):
        assert out == text
