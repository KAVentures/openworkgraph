"""Access codes, colon-less passwords, key lists, tracking numbers and DMS coordinates, locally and hosted."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually
from token_text import plain


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,leaks,kind", [
    ("WiFi SSID HomeNet_5G password hunter22", ["hunter22"], "SECRET_"),
    ("door code 4711", ["4711"], "SECRET_"),
    ("Portkod 1234", ["1234"], "SECRET_"),
    ("alarm code: 9876", ["9876"], "SECRET_"),
    ("locker combination 12-34-56", ["12-34-56"], "SECRET_"),
    ("Door code is 4711#", ["4711"], "SECRET_"),
    ("license key ABCDE-FGHIJ-KLMNO-PQRST-UVWXY", ["FGHIJ"], "SECRET_"),
    ("backup codes 12345678 87654321", ["12345678", "87654321"], "SECRET_"),
    ("Recovery codes: 1a2b-3c4d, 5e6f-7g8h, 9i0j-1k2l", ["3c4d", "7g8h", "1k2l"], "SECRET_"),
    ("Tracking number 1Z999AA10123456784", ["1Z999AA"], "SENSITIVE_NUMBER_"),
    ("59°19'46\"N 18°04'07\"E", ["59°", "18°"], "LOCATION_"),
])
def test_protected(text, leaks, kind):
    for out in _both(text):
        assert kind in out and not any(leak in plain(out) for leak in leaks), out


def test_dms_and_decimal_share_a_token():
    for i in (0, 1):
        assert _both("59°19'46\"N 18°04'07\"E")[i] == _both("lat 59.3294 lon 18.0686")[i]


@pytest.mark.parametrize("text", [
    "password reset", "change password 2 times", "import from password 1Password", "door code required",
    "gate code changed 2024", "tracking issue", "tracking pixel 2024", "angle 45°30'N", "Range 12°-15°",
])
def test_lookalikes_stay_readable(text):
    for out in _both(text):
        assert out == text
