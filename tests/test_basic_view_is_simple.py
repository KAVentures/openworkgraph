"""Basic view leaves operator and review tools to Advanced, and nothing is removed from Advanced."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "dashboard" / "index.html").read_text(encoding="utf-8")
HANDOFF = (ROOT / "dashboard" / "analysis_handoff.js").read_text(encoding="utf-8")


def test_expert_cards_are_present_but_hidden_in_basic():
    assert re.search(r'<section id="owgJourneyGuide" class="card owg-basic-hide"', PAGE)
    assert re.search(r'<div class="card owg-basic-hide">\s*<h2>Native agent shadow testing', PAGE)
    assert re.search(r"className = 'card owg-basic-hide';[^\n]*\n\s*card\.id = 'owgM365OperatorAudit'", PAGE)


def test_period_line_has_a_plain_and_an_exact_form_and_each_view_shows_one():
    assert 'data-period-summary class="owg-basic-hide"' in HANDOFF
    assert 'data-period-plain class="owg-basic-only"' in HANDOFF
    assert "body:not(.mode-basic) .owg-basic-only{display:none!important}" in PAGE
    assert "That does not mean no work was done." in HANDOFF


def test_specialist_tools_on_activity_wait_behind_one_button_in_basic():
    script = (ROOT / "dashboard" / "basic_mode.js").read_text(encoding="utf-8")
    listed = set(re.findall(r"'(\w+)'", script.split("const TOOLS = [", 1)[1].split("];", 1)[0]))
    from server.module_registry import MANIFESTS
    cards = {m.dashboard_card_id for m in MANIFESTS if m.dashboard_panel_id == "panel-evidence" and m.dashboard_card_id}
    assert cards <= listed, f"new Activity cards must join the list: {cards - listed}"
    assert "body.mode-basic:not(.owg-tools-open)" in script and "!event.isTrusted" in script
