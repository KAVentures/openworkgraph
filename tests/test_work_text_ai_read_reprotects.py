"""Stored work text captured under older detectors is re-protected when an AI reads it."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_legacy_stored_work_text_is_redacted_by_the_real_ai_read_path(tmp_path):
    # Real ASGI app + middleware, isolated in a subprocess like the other
    # work-text HTTP tests (importing secure_app installs global middleware).
    code = r'''
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from server.secure_app import app
import server.browser_signal_routes  # noqa: F401
from server import local_auth, work_text_capture as wt

mcp = local_auth.ensure_api_token()  # what mcp_server.secure_runtime sends
dashboard = {"Authorization": f"OWG-Session {local_auth.create_dashboard_session()}"}
with TestClient(app) as client:
    assert client.post("/v1/ai-access", json={"enabled": True}, headers=dashboard).status_code == 200
    assert client.post("/v1/work-text/policy", json={"capture_enabled": True}, headers=dashboard).status_code == 200
    assert client.post("/v1/work-text/policy", json={"ai_read_enabled": True}, headers=dashboard).status_code == 200
    now = datetime.now(timezone.utc)
    leaked = ("mail lena@firma.se. IBAN SE45 5000 0000 0583 9825 7466. pw: hunter2. "
              "hook https://hooks.sla" "ck.com/services/T00000000/B00000000/XXXXXXXXXXXXXXXXXXXXXXXX "
              "chart https://ehr.example/patients/12345/chart?session=abc123def456")
    with wt._conn() as db:  # a row exactly as an older detector version left it
        db.execute(
            "INSERT INTO work_text (observed_at, expires_at, hostname, page_title, kind, redacted_text, digest)"
            " VALUES (?,?,?,?,?,?,?)",
            (now.isoformat(), (now + timedelta(days=7)).isoformat(), "mail.example", "Inbox", "page", leaked, "d"),
        )
    response = client.get("/v1/work-text/ai", headers={
        "Authorization": f"Bearer {mcp}", "X-OpenWorkGraph-Context": "ai"})
    assert response.status_code == 200, response.text
    text = response.json()["items"][0]["redacted_text"]
    for secret in ("lena@firma.se", "5000 0000", "7466", "hunter2", "XXXXXXXXXXXX", "12345", "abc123def456"):
        assert secret not in text, text
    assert "EMAIL_" in text and "SECRET_" in text, text
    print("OK", text)
'''
    env = os.environ.copy()
    env.update({
        "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"),
        "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth"),
    })
    process = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env,
                             capture_output=True, text=True, timeout=60)
    assert process.returncode == 0, f"stdout={process.stdout}\nstderr={process.stderr}"
    assert process.stdout.startswith("OK")
