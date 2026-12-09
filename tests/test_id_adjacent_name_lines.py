"""The name tokenized next to a personnummer stays on its own line and never swallows a field label."""
import pytest

from server.ai_context import redact_contextually
from token_text import plain


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


@pytest.mark.parametrize("text,label", [
    ("Patient\nUlla Berg\n19450312-1234", "Patient\n"),
    ("Patient Ulla Berg 19450312-1234", "Patient "),
    ("Patient Berg 19450312-1234", "Patient "),
    ("Kund Anna Lind 19450312-1234", "Kund "),
])
def test_label_survives_and_name_is_protected(text, label):
    out = redact_contextually(text)
    assert out.startswith(label) and "PERSON_" in out and "PERSONNUMMER_" in out
    assert "Berg" not in out and "Lind" not in out and "1234" not in plain(out)


def test_name_directly_before_id_is_still_protected():
    out = redact_contextually("Ulla Berg 19450312-1234")
    assert out.startswith("PERSON_") and "Berg" not in out


def test_patient_label_name_stops_at_the_line_end():
    assert redact_contextually("Patient: Ulla Berg\nSubject").endswith("\nSubject")
