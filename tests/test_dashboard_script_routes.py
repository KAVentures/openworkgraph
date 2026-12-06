"""Every same-origin script the dashboard loads must be served."""
import re
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]


def test_every_dashboard_script_tag_is_served():
    from server.secure_app import app

    html = (ROOT / "dashboard" / "index.html").read_text(encoding="utf-8")
    sources = sorted(set(re.findall(r'<script src="(/[^"]+\.js)"', html)))
    assert "/open_work_dependencies.js" in sources
    client = TestClient(app)
    missing = [src for src in sources if client.get(src).status_code != 200]
    assert missing == []
