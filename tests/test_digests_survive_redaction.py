"""A record's fingerprint reaches the AI unchanged, or the record cannot be used."""
import hashlib

import pytest

from server import ai_context
from server.privacy_pipeline import redact_for_display_now

# Real SHA-256 values that contain a run the card or personal-number rules match.
UNLUCKY = [d for d in (hashlib.sha256(str(i).encode()).hexdigest() for i in range(3000))
           if redact_for_display_now({"text": d})["text"] != d]
DIGITS = "4111111111111111"


def test_the_sample_would_be_damaged_as_ordinary_text():
    assert len(UNLUCKY) >= 5


@pytest.mark.parametrize("field", ["content_sha256", "proposal_sha256", "sha256"])
def test_digests_are_unchanged_for_ai_apps_and_the_dashboard(field):
    value = {"workflows": [{field: d, "nested": [{field: d}]} for d in UNLUCKY]}
    assert ai_context.redact_for_ai(value)[0]["workflows"] == value["workflows"]
    assert redact_for_display_now(value) == value


@pytest.mark.parametrize("field,text", [
    ("content_sha256", "card " + DIGITS),       # the field name alone excuses nothing
    ("content_sha256", DIGITS),
    ("content_sha256", DIGITS + "g" * 48),      # 64 characters, but not a digest
    ("title", "paid with " + DIGITS),
])
def test_anything_else_is_still_masked(field, text):
    out = ai_context.redact_for_ai({"rows": [{field: text}]})[0]["rows"][0][field]
    assert DIGITS not in out
