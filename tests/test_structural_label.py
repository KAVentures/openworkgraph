"""Structural labels accept every script but stay short and inert."""
from __future__ import annotations

from io import BytesIO
import json
from pathlib import Path
import shutil
import subprocess
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest

from shared.structural_label import is_structural_label, structural_text

ROOT = Path(__file__).resolve().parents[1]

ACCEPTED = (
    "Check invoice", "Rechnung prüfen", "Vérifier la facture", "請求書を確認", "जाँच करें",
    "مراجعة الفاتورة", "Проверить счёт", "Step 2", "Ré-view_draft", "x" * 64,
)
REFUSED = (
    "", " Check", "2nd review", "-draft", "Check: invoice", "<b>Check</b>", "Check\ninvoice",
    "Check\tinvoice", "Pay\u202eevil", "Rechnung pr\u200bfen", "Ok\u200d", "Ship it 🚀", "x" * 65,
    "Check invoice.", "Review & approve",
)
DASHBOARD_FILES = ("process_catalog.js", "process_designer.js", "process_csv_mapping.js")
JS_PATTERN = r"/^\p{L}[\p{L}\p{M}\p{N} _-]{0,63}$/u"


@pytest.mark.parametrize("label", ACCEPTED)
def test_labels_in_any_script_are_accepted(label):
    assert is_structural_label(label)


@pytest.mark.parametrize("label", REFUSED)
def test_punctuation_markup_whitespace_and_invisible_formatting_are_refused(label):
    assert not is_structural_label(label)


def test_non_strings_and_custom_lengths():
    assert not is_structural_label(None) and not is_structural_label(5)
    assert is_structural_label("x" * 48, max_length=48) and not is_structural_label("x" * 49, max_length=48)


def test_structural_text_keeps_letters_from_every_script():
    assert structural_text("Rechnung prüfen!") == "Rechnung prüfen "
    assert structural_text("請求書を確認") == "請求書を確認"
    assert structural_text("Pay\u202eevil <x>") == "Pay evil  x "


def test_every_dashboard_copy_uses_the_shared_pattern():
    for name in DASHBOARD_FILES:
        source = (ROOT / "dashboard" / name).read_text(encoding="utf-8")
        assert "[A-Za-z][A-Za-z0-9 _-]" not in source, name
        assert JS_PATTERN in source, name


@pytest.mark.skipif(shutil.which("node") is None, reason="node is required for the parity check")
def test_dashboard_pattern_agrees_with_python_on_every_sample():
    samples = list(ACCEPTED + REFUSED)
    script = f"const re={JS_PATTERN};process.stdout.write(JSON.stringify(JSON.parse(process.argv[1]).map(s=>re.test(s))))"
    out = subprocess.run([shutil.which("node"), "-e", script, json.dumps(samples)],
                         capture_output=True, text=True, check=True, encoding="utf-8").stdout
    assert json.loads(out) == [is_structural_label(s) for s in samples]


def test_csv_import_keeps_german_and_japanese_activity_names():
    from server.process_mining_csv import mine_csv_events

    raw = ("case_id,activity,timestamp\n"
           "1,Rechnung prüfen,2026-01-01T09:00:00Z\n1,請求書を確認,2026-01-01T10:00:00Z\n"
           "2,Rechnung prüfen,2026-01-02T09:00:00Z\n2,請求書を確認,2026-01-02T10:00:00Z\n").encode("utf-8")
    text = json.dumps(mine_csv_events(raw), ensure_ascii=False)
    assert "Rechnung prüfen" in text and "請求書を確認" in text


def test_discovery_label_cleaning_keeps_accented_names():
    from server.event_log_model_discovery import _label

    assert _label("Rechnung prüfen", "Activity 1") == "Rechnung prüfen"
    assert _label("Rechnung prüfen (2)", "Activity 1") == "Rechnung prüfen 2"
    assert _label("!!!", "Activity 1") == "Activity 1"


def test_agent_starter_exports_international_steps_as_valid_bpmn_and_json():
    from server.process_agent_starter import build_agent_starter
    from test_process_agent_starter_v0139 import _packet

    packet = _packet()
    packet["to_be"]["proposed_path"] = ["Rechnung prüfen", "請求書を確認", "Freigabe erteilen"]
    with ZipFile(BytesIO(build_agent_starter(packet))) as archive:
        spec = json.loads(archive.read("workflow.spec.json").decode("utf-8"))
        bpmn = ET.fromstring(archive.read("process.bpmn").decode("utf-8"))
    assert [step["activity"] for step in spec["to_be"]["steps"]] == packet["to_be"]["proposed_path"]
    names = [node.get("name") for node in bpmn.iter() if node.tag.endswith("}task")]
    assert names == packet["to_be"]["proposed_path"]


def test_agent_starter_still_refuses_markup_and_invisible_formatting():
    from server.process_agent_starter import AgentStarterError, build_agent_starter
    from test_process_agent_starter_v0139 import _packet

    for label in ("Pay\u202eevil", "Check: now", "<b>Check</b>"):
        packet = _packet()
        packet["to_be"]["proposed_path"] = ["Receive", label]
        with pytest.raises(AgentStarterError):
            build_agent_starter(packet)
