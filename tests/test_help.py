"""The help text is plain, complete enough to use, and the same for people and their AI apps."""
import json
import os
import subprocess
import sys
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


def test_ai_apps_read_the_same_text_also_while_ai_access_is_off(tmp_path):
    # In its own process, because these routes join the shared app, which may already be running in another test.
    code = """
import json
from fastapi.testclient import TestClient
import server.basic_mode_routes
from server.ai_access import ai_access_enabled
from server.local_auth import ensure_api_token
from server.secure_app import app
client = TestClient(app, base_url="http://127.0.0.1:8787")
found = client.get("/v1/help", headers={"Authorization": "Bearer " + ensure_api_token()})
print(json.dumps({"ai_on": ai_access_enabled(), "status": found.status_code, "help": found.json(),
                  "anonymous": client.get("/v1/help").status_code, "script": client.get("/help.js").status_code}))
"""
    env = {**os.environ, "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"),
           "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth")}
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout.splitlines()[-1]) == {
        "ai_on": False, "status": 200, "help": {"sections": SECTIONS}, "anonymous": 401, "script": 200}
