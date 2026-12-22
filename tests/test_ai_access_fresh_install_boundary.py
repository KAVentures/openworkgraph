"""A fresh install keeps AI access OFF at the HTTP boundary, independently of capture.

Runs the shipped runner's module composition in a clean data directory: capture is
recording, yet a connected agent is refused until the person turns AI access on.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SCRIPT = r'''
import importlib, json, re, sys
from pathlib import Path
root = Path(sys.argv[1])
sys.path.insert(0, str(root))
from fastapi.testclient import TestClient
from server.secure_app import app
runner = (root / "server" / "enterprise_runner.py").read_text(encoding="utf-8")
for module in re.findall(r"^\s+import (server\.\w+)(?:\s+as\s+\w+)?\s*(?:#.*)?$", runner, re.M):
    importlib.import_module(module)
from server.local_auth import create_dashboard_session, ensure_api_token
from shared.capture_control import read_state
out = {}
with TestClient(app) as client:
    agent = {"Authorization": "Bearer " + ensure_api_token()}
    person = {"Authorization": "OWG-Session " + create_dashboard_session()}
    out["capture_state"] = read_state().get("state")
    out["initial"] = client.get("/v1/ai-access", headers=person).json().get("enabled")
    out["agent_before"] = client.get("/v1/process-intelligence/logs", headers=agent).status_code
    out["agent_cannot_enable"] = client.post("/v1/ai-access", headers=agent, json={"enabled": True}).status_code
    from unittest.mock import patch
    path = "/v1/connections/local-model"
    with patch("shared.local_model_readiness.discover", return_value=["example"]) as discover:
        assert client.post(path, headers=agent, json={"runtime": "ollama"}).status_code == 403
        for invalid in ({"port": "5555"}, {"port": 0}, {"model": "example"}, {"model": "example", "confirm_synthetic_probe": 1},
                        {"model": "example", "confirm_synthetic_probe": True, "prompt": "custom"}):
            assert client.post(path, headers=person, json={"runtime": "ollama", **invalid}).status_code == 400
        discover.assert_not_called()
        catalog = client.post(path, headers=person, json={"runtime": "ollama"})
        assert catalog.json()["models"] == ["example"]
        assert catalog.headers["cache-control"] == "no-store"
        discover.assert_called_once_with(port=11434, timeout=3)
    out["still_off"] = client.get("/v1/ai-access", headers=person).json().get("enabled")
    out["person_enables"] = client.post("/v1/ai-access", headers=person, json={"enabled": True}).status_code
    assert client.post(path, headers=agent, json={"runtime": "llama.cpp"}).status_code == 403
    out["agent_after"] = client.get("/v1/process-intelligence/logs", headers=agent).status_code
print("RESULT " + json.dumps(out))
'''


def test_fresh_install_refuses_agents_until_the_person_turns_ai_access_on(tmp_path):
    env = {**os.environ,
           "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"),
           "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth"),
           "WORKFLOW_OBSERVER_CONFIG": str(tmp_path / "config.json")}
    done = subprocess.run([sys.executable, "-c", SCRIPT, str(ROOT)], cwd=ROOT, env=env,
                          capture_output=True, text=True, timeout=300)
    lines = [line for line in done.stdout.splitlines() if line.startswith("RESULT ")]
    assert done.returncode == 0 and lines, done.stdout[-2000:] + done.stderr[-4000:]
    result = json.loads(lines[-1][len("RESULT "):])
    assert result["capture_state"] == "recording"      # capture authorized and running
    assert result["initial"] is False                  # ...while AI access is OFF
    assert result["agent_before"] == 403
    assert result["agent_cannot_enable"] in {401, 403}  # an agent cannot switch itself on
    assert result["still_off"] is False
    assert result["person_enables"] == 200
    assert result["agent_after"] == 200
