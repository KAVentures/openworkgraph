import pytest

from server.ai_context import redact_contextually


@pytest.mark.parametrize(
    "text,secret,kept",
    [
        ("https://x.com/cb?code=4/0AY0e-g7abcdEFGH&state=xyz", "4/0AY0e-g7abcdEFGH", "&state=xyz"),
        ("https://s3.amazonaws.com/b/k?X-Amz-Signature=abcdef0123456789abcdef&a=1", "abcdef0123456789abcdef", "&a=1"),
        ("https://example.com/login?sid=abc123def456ghi789&page=2", "abc123def456ghi789", "&page=2"),
        ("https://example.com/?key=AIzaSyA1234567890abcdefghij", "AIzaSyA1234567890abcdefghij", "https://example.com/?key="),
    ],
)
def test_secrets_in_a_link_query_are_protected(text, secret, kept):
    out = redact_contextually(text)
    assert secret not in out and "SECRET_" in out and kept in out


def test_email_in_a_link_keeps_the_rest_of_the_link():
    out = redact_contextually("https://example.com/?email=anna.berg@firma.se")
    assert out.startswith("https://example.com/?email=EMAIL_") and "anna" not in out


@pytest.mark.parametrize(
    "text",
    ["https://example.com/?page=2&sort=desc", "https://example.com/?code=US", "https://example.com/search?q=a&key=value"],
)
def test_ordinary_query_parameters_stay_readable(text):
    assert redact_contextually(text) == text
