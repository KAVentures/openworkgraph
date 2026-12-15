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


def test_every_script_on_every_dashboard_page_is_served():
    """Standalone pages are served at root paths, so ./x.js resolves to /x.js."""
    from server.secure_app import app

    client = TestClient(app)
    missing = {}
    for page in sorted((ROOT / "dashboard").glob("*.html")):
        html = page.read_text(encoding="utf-8")
        sources = {"/" + src.removeprefix("./").lstrip("/")
                   for src in re.findall(r'<script[^>]*\bsrc="((?:\./|/)[^"]+\.js)"', html)}
        bad = sorted(src for src in sources if client.get(src).status_code != 200)
        if bad:
            missing[page.name] = bad
    assert missing == {}
