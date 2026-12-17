"""UUIDs stay whole as record references; surnames after weak cues are protected at the end and in pairs."""
import uuid

import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually
from shared.core.browser_title_privacy import protect_titles_at_rest
from token_text import plain


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("value", [
    "11111111-2222-3333-4444-555555555555",
    "00000000-0000-0000-0000-000000000000",
    "55721795-8346-4879-b6ee-b42522400a1c",  # once read as a payment card
    "0fc8eedf-0292-4205-9376-c76db9db163d",  # once read as a phone number
    "12345678-1234-5678-1234-567812345678",
])
def test_known_uuid_shapes_stay_whole(value):
    for out in _both(f"tenant {value} owner"):
        assert value in out, out


def test_random_uuids_stay_whole_and_neighbours_are_still_protected():
    for _ in range(300):
        value = str(uuid.uuid4())
        for out in _both(f"ticket {value} card 4111 1111 1111 1111"):
            assert value in out and "4111 1111" not in out, out
        title = protect_titles_at_rest({"app": "Chrome", "title": f"Ticket {value}"})["title"]
        assert value in title


@pytest.mark.parametrize("text,leak", [
    ("Invoice from Lindqvist", "Lindqvist"),
    ("Invoice from Lindqvist.", "Lindqvist"),
    ("sync with Bartholomew Quist", "Quist"),
])
def test_surnames_after_weak_cues(text, leak):
    for out in _both(text):
        assert leak not in plain(out) and "PERSON_" in out, out
