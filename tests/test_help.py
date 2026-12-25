"""The help text is plain, complete enough to use, and the same for people and their AI apps."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECTIONS = json.loads((ROOT / "dashboard" / "help.json").read_text(encoding="utf-8"))
ITEMS = [item for section in SECTIONS for item in section["items"]]


def test_every_question_has_a_short_answer():
    assert len({item["q"] for item in ITEMS}) == len(ITEMS)
    for item in ITEMS:
        assert item["q"].endswith(("?", ".")) and item["a"]
        assert len(" ".join(item["a"]).split()) <= 90, item["q"]


def test_help_names_buttons_and_headings_that_exist():
    page = "".join((ROOT / "dashboard" / name).read_text(encoding="utf-8")
                   for name in ("basic_mode.js", "index.html", "org_join.js")) + (
                       ROOT / "server" / "secure_app.py").read_text(encoding="utf-8")
    text = json.dumps(SECTIONS)
    for label in ("Turn on AI", "Yes, set it up", "Other MCP app", "AI apps can read my work", "Never record",
                  "Keep my history", "Delete recorded activity", "Add the browser sensor", "Browser sensor not connected"):
        assert label in text and label in page, label


def test_help_agrees_with_the_defaults():
    from server.learning_access import DAYS
    from shared.history_policy import UNDECIDED_RETENTION_GRACE_DAYS
    kept = next(item for item in ITEMS if item["q"].startswith("How long is it kept"))
    assert UNDECIDED_RETENTION_GRACE_DAYS == 7 and kept["a"][0].startswith(f"Seven days until you choose, or {DAYS} ")


def test_ai_apps_read_the_same_text_also_while_ai_access_is_off(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    from server import ai_access
    import server.basic_mode_routes  # noqa: F401
    from server.secure_app import app
    from server.local_auth import ensure_api_token
    monkeypatch.setenv("WORKFLOW_OBSERVER_AUTH_DIR", str(tmp_path))
    ai_access.reset_for_tests()
    client = TestClient(app, base_url="http://127.0.0.1:8787")
    assert not ai_access.ai_access_enabled()
    found = client.get("/v1/help", headers={"Authorization": "Bearer " + ensure_api_token()})
    assert found.status_code == 200 and found.json() == {"sections": SECTIONS}
    assert client.get("/v1/help").status_code == 401
    assert "openHelp" in client.get("/help.js").text
