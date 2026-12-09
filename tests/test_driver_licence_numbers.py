import pytest

from server.ai_context import redact_contextually
from shared.core.sensitive_identifiers import redact_sensitive_identifiers


@pytest.mark.parametrize(
    "text,secret",
    [
        ("Driver licence D1234567", "D1234567"),
        ("Driver's license no. S530-4127-8899", "S530-4127-8899"),
        ("Führerschein B072RRE2I55", "B072RRE2I55"),
        ("Rijbewijs 5123456789", "5123456789"),
        ("driving licence MORGA753116SM9IJ", "MORGA753116SM9IJ"),
        ("Førerkort 12345678901", "12345678901"),
    ],
)
def test_labelled_driver_licence_numbers_are_protected(text, secret):
    assert secret not in redact_sensitive_identifiers(text)
    assert secret not in redact_contextually(text)


@pytest.mark.parametrize(
    "text",
    ["Got my driver license yesterday", "Körkort klart, prov på fredag"],
)
def test_licence_words_without_a_number_stay_readable(text):
    assert redact_contextually(text) == text
