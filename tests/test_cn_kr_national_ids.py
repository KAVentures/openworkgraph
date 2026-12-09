"""Chinese resident identity numbers and Korean resident registration numbers."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,value", [
    ("身份证号 11010519491231002X", "11010519491231002X"),
    ("身份证号11010519491231002X", "11010519491231002X"),
    ("ID 11010519491231002x", "11010519491231002x"),
    ("주민등록번호 901010-1234567", "901010-1234567"),
    ("RRN 901010-1234567", "901010-1234567"),
])
def test_national_ids_are_protected(text, value):
    for out in _both(text):
        assert value not in out, out


def test_order_number_of_the_same_shape_stays_readable_locally():
    assert redact_contextually("Order 240115-1234567") == "Order 240115-1234567"
