"""Conversation partners in messaging and social app window titles."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,leaks,kept", [
    ("Chat | Ylvi Brennecke | Microsoft Teams", ("Ylvi", "Brennecke"), "| Microsoft Teams"),
    ("WhatsApp - Quirin Habermehl", ("Quirin", "Habermehl"), "WhatsApp - "),
    ("(3) Ylvi Brennecke | LinkedIn", ("Ylvi", "Brennecke"), "(3) "),
    ("Signal - Ottilie Brandauer", ("Ottilie", "Brandauer"), "Signal - "),
    ("Messenger | Ottilie Brandauer", ("Ottilie", "Brandauer"), "Messenger | "),
    ("DM with Ottilie Brandauer — Discord", ("Ottilie", "Brandauer"), "— Discord"),
    ("Quirin Habermehl (Guest) | Microsoft Teams", ("Quirin", "Habermehl"), "(Guest)"),
])
def test_conversation_partner_is_protected(text, leaks, kept):
    for out in _both(text):
        assert not any(leak in out for leak in leaks) and kept in out, out


@pytest.mark.parametrize("text", [
    "Brand Refresh | Microsoft Teams", "Ocean Breeze | Slack", "Product Design | Microsoft Teams",
    "Help Center - Slack", "Office Hours - Slack", "Activity | Microsoft Teams", "Family Group - WhatsApp",
])
def test_channels_and_teams_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks,kept", [
    ("Torvald Kessling's Personal Meeting Room", ("Torvald", "Kessling"), "'s Personal Meeting Room"),
    ("Anna's Personal Room", ("Anna",), "'s Personal Room"),
    ("Quirin Habermehl's Notes", ("Quirin", "Habermehl"), "'s Notes"),
])
def test_possessive_owner_is_protected_and_room_kept(text, leaks, kept):
    for out in _both(text):
        assert not any(leak in out for leak in leaks) and out.endswith(kept), out


def test_organisation_possessive_stays_readable():
    for out in _both("Microsoft's Calendar"):
        assert out == "Microsoft's Calendar"


@pytest.mark.parametrize("text,leaks", [
    ("Ylvi Brennecke / Torvald Kessling 1:1", ("Ylvi", "Brennecke", "Torvald", "Kessling")),
    ("Ottilie & Anna Berg", ("Ottilie", "Anna")),
    ("Anna Berg / Ottilie Brandauer", ("Anna", "Ottilie", "Brandauer")),
    ("Ylvi <> Quirin sync", ("Ylvi", "Quirin")),
])
def test_both_halves_of_a_name_pair_are_protected(text, leaks):
    for out in _both(text):
        assert not any(leak in out for leak in leaks), out


@pytest.mark.parametrize("text", ["Design <> Engineering sync", "Sales / Marketing sync"])
def test_team_pairs_stay_readable(text):
    for out in _both(text):
        assert out == text


def test_project_after_a_person_stays_readable():
    for out in _both("Anna Berg / Q3 Planning"):
        assert out.endswith(" / Q3 Planning") and "Anna" not in out, out


@pytest.mark.parametrize("text,leak", [
    ("@ylvi.b mentioned you in #general", "ylvi"),
    ("assigned to @qhabermehl", "qhabermehl"),
    ("Review requested from @ybrennecke", "ybrennecke"),
    ("@Ottilie Brandauer replied", "Ottilie"),
])
def test_handles_in_a_persons_place_are_protected(text, leak):
    for out in _both(text):
        assert leak not in out, out


@pytest.mark.parametrize("text", [
    "npm install @types/node", "@media (max-width: 600px)", "@Sales Team please", "@channel heads up",
    "@here standup", "by @dependabot", "by @github-actions", "@Microsoft Teams",
])
def test_non_person_handles_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,leaks,kept", [
    ("ybrennecke (Ylvi Brennecke) · GitHub", ("ybrennecke", "Ylvi", "Brennecke"), " · GitHub"),
    ("Ylvi Brennecke (@ybrennecke) / X", ("ybrennecke", "Ylvi", "Brennecke"), " / X"),
    ("Ylvi Brennecke | Profile | Stack Overflow", ("Ylvi", "Brennecke"), " | Profile | Stack Overflow"),
    ("Ottilie Brandauer - Instagram", ("Ottilie", "Brandauer"), " - Instagram"),
])
def test_profile_pages_are_protected(text, leaks, kept):
    for out in _both(text):
        assert not any(leak in out for leak in leaks) and out.endswith(kept), out


@pytest.mark.parametrize("text", [
    "Pull requests · GitHub", "Awesome Lists · GitHub", "Home / X", "Explore - GitLab",
    "Notifications | Stack Overflow", "Ocean Breeze - Medium",
])
def test_site_pages_and_posts_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("url,leak", [
    ("https://calendly.com/ylvi-brennecke/30min", "ylvi"),
    ("https://acme.zoom.us/my/ylvi.brennecke", "ylvi"),
    ("https://cal.com/quirin", "quirin"),
    ("https://whereby.com/ottilie-room", "ottilie"),
])
def test_personal_booking_links_are_protected(url, leak):
    assert leak not in redact_contextually(url)


@pytest.mark.parametrize("url", ["https://calendly.com/pricing", "https://cal.com/docs"])
def test_booking_site_pages_stay_readable(url):
    assert redact_contextually(url) == url
