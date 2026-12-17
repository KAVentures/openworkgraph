"""Arabic, Hebrew, Thai and Hindi forms of address protect the name."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,leaks,kept", [
    ("السيد أحمد علي", ("أحمد", "علي"), "السيد"),
    ("د. خالد", ("خالد",), "د."),
    ("الأستاذة فاطمة", ("فاطمة",), "الأستاذة"),
    ("מר דוד כהן", ("דוד", "כהן"), "מר"),
    ("פגישה עם יוסי לוי", ("יוסי", "לוי"), "פגישה עם"),
    ("คุณสมชาย ใจดี - Inbox", ("สมชาย", "ใจดี"), "คุณ"),
    ("ประชุมกับ คุณสมศรี", ("สมศรี",), "ประชุมกับ"),
    ("श्री राजेश कुमार", ("राजेश", "कुमार"), "श्री"),
    ("राहुल जी से मीटिंग", ("राहुल",), "जी से मीटिंग"),
    ("Meeting with राहुल शर्मा", ("राहुल", "शर्मा"), "Meeting with"),
])
def test_forms_of_address_protect_the_name(text, leaks, kept):
    for out in _both(text):
        assert not any(leak in out for leak in leaks) and kept in out, out


@pytest.mark.parametrize("text", ["עם הצוות", "ขอบคุณครับ", "คุณภาพสินค้า", "คุณสมบัติ", "हाँ जी"])
def test_ordinary_words_stay_readable(text):
    for out in _both(text):
        assert out == text
