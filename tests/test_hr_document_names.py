"""Names next to HR and recruiting document types, in titles and file names."""
import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,leaks,kept", [
    ("Re: Offer letter - Ylvi Brennecke", ("Ylvi", "Brennecke"), "Re: Offer letter - "),
    ("Onboarding: Quirin Habermehl", ("Quirin", "Habermehl"), "Onboarding: "),
    ("Ylvi Brennecke - Performance Review 2026", ("Ylvi", "Brennecke"), " - Performance Review 2026"),
    ("Reference check - Ottilie Brandauer", ("Ottilie", "Brandauer"), "Reference check - "),
    ("Invoice for Ylvi Brennecke", ("Ylvi", "Brennecke"), "Invoice for "),
    ("Lebenslauf Quirin Habermehl.docx", ("Quirin", "Habermehl"), ".docx"),
    ("CV_Ylvi_Brennecke.pdf", ("Ylvi", "Brennecke"), "CV_"),
    ("Ylvi_Brennecke_CV.pdf", ("Ylvi", "Brennecke"), "_CV.pdf"),
    ("Payslip_Quirin_Habermehl_Nov2026.pdf", ("Quirin", "Habermehl"), "_Nov2026.pdf"),
])
def test_person_in_hr_document_is_protected(text, leaks, kept):
    for out in _both(text):
        assert not any(leak in out for leak in leaks) and kept in out, out


@pytest.mark.parametrize("text", [
    "Onboarding: New Hire Checklist", "Contract Management - SAP", "Performance Review Template",
    "Offer Accepted - Greenhouse", "Invoice for Acme Corp", "Onboarding Process Overview",
])
def test_templates_and_processes_stay_readable(text):
    for out in _both(text):
        assert out == text


def test_file_name_tokens_are_stable_on_a_second_pass():
    once = redact_contextually("Ylvi_Brennecke_CV.pdf")
    assert redact_contextually(once) == once
