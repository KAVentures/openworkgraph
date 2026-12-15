from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually
from shared.core.sensitive_identifiers import redact_sensitive_identifiers

KEY = "PRIVATE " + "KEY"
BODY = "b3BlbnNzaC1yZXktdjEAAAAABG5vbmUAAAAEbm9uZQ"


def _all(text):
    hosted = PublicRedactor(secret="s" * 32, principal="p").text
    return redact_sensitive_identifiers(text), redact_contextually(text), hosted(text)


def test_key_block_without_its_end_line_is_protected():
    text = "-----BEGIN OPENSSH " + KEY + "-----\n" + BODY + "\nQyNTUxOQAAACDx"
    for out in _all(text):
        assert BODY not in out and "QyNTUxOQAAACDx" not in out and "SECRET_" in out


def test_one_line_key_keeps_the_following_prose():
    for out in _all("-----BEGIN OPENSSH " + KEY + "----- " + BODY + " then"):
        assert BODY not in out and out.endswith(" then")


def test_encrypted_key_headers_and_body_after_a_blank_line_are_protected():
    text = (
        "-----BEGIN RSA " + KEY + "-----\nProc-Type: 4,ENCRYPTED\n"
        "DEK-Info: AES-128-CBC,ABCDEF0123456789\n\nMIIEpAIBAAKCAQEA7abcdefghijklmn"
    )
    for out in _all(text):
        assert "MIIEpAIBAAKCAQEA7" not in out and "ABCDEF0123456789" not in out


def test_complete_block_and_bare_header_behave_as_before():
    full = "a\n-----BEGIN EC " + KEY + "-----\nMHcCAQEEI\n-----END EC " + KEY + "-----\nafter"
    out = redact_sensitive_identifiers(full)
    assert out.startswith("a\nSECRET_") and out.endswith("\nafter")
    prose = "Docs: never paste -----BEGIN " + KEY + "----- into chat."
    assert redact_contextually(prose) == prose
