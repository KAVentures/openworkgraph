"""Dashboard evidence pagination must preserve ordering and date windows."""
import base64
import json
import sqlite3

import pytest

from server import db
from server.evidence_query import query_evidence


def test_evidence_pages_by_utc_instant_and_filters_at_microsecond_precision(tmp_path, monkeypatch):
    path = tmp_path / "evidence.db"
    with sqlite3.connect(path) as con:
        con.execute("CREATE TABLE context_events (id INTEGER PRIMARY KEY, event_id TEXT, observed_at TEXT, "
                    "source TEXT, surface TEXT, action TEXT, resource_title TEXT, resource_locator TEXT, "
                    "target_label TEXT, metadata_json TEXT, context_text TEXT)")
        con.executemany("INSERT INTO context_events VALUES (?,?,?,?,?,?,?,?,?,?,?)", [
            (1, "latest", "2026-10-08T10:00:00.000300Z", "desktop", "App", "Open", "", "", "", "{}", ""),
            (2, "earliest", "2026-10-08T10:00:00.000100Z", "desktop", "App", "Open", "", "", "", "{}", ""),
            (3, "middle", "2026-10-08T12:00:00.000200+02:00", "desktop", "App", "Open", "", "", "", "{}", ""),
            (4, "tied", "2026-10-08T10:00:00.000200Z", "desktop", "App", "Open", "", "", "", "{}", ""),
        ])
    monkeypatch.setattr(db, "DB_PATH", path)
    seen, cursor = [], None
    while True:
        page = query_evidence(scope="all", since=None, limit=1, cursor=cursor)
        seen.extend(row["event_id"] for row in page["items"])
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert seen == ["latest", "tied", "middle", "earliest"]
    narrowed = query_evidence(scope="range", since="2026-10-08T10:00:00.000150Z",
                              until="2026-10-08T10:00:00.000250Z", limit=10)
    assert [row["event_id"] for row in narrowed["items"]] == ["tied", "middle"]
    assert narrowed["total"] == 2 and narrowed["surfaces"][0]["count"] == 2
    legacy = base64.urlsafe_b64encode(json.dumps({"v": 1}).encode()).decode().rstrip("=")
    with pytest.raises(ValueError, match="restart pagination"):
        query_evidence(scope="all", since=None, cursor=legacy)
