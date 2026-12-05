"""Discovery approval grants file reads only for exact, retained observations."""
import json
import sqlite3

from server import db, evidence_paging

REF = "owg:f:" + "a" * 32


def test_discovery_file_requires_exact_nonexcluded_scoped_observation(tmp_path, monkeypatch):
    path = tmp_path / "events.db"
    with sqlite3.connect(path) as con:
        con.execute("CREATE TABLE events (event_id TEXT, observed_at TEXT, app TEXT, window_title TEXT, metadata_json TEXT)")
        con.executemany("INSERT INTO events VALUES (?,?,?,?,?)", [
            ("unrelated", "2026-10-08T09:00:00Z", "Excel", "Work", json.dumps({"note": REF})),
            ("excluded", "2026-10-08T09:01:00Z", "Excel", "Work", json.dumps({"file_reference": {"file_ref": REF}})),
            ("wrong_app", "2026-10-08T09:02:00Z", "Other", "Work", json.dumps({"file_reference": {"file_ref": REF}})),
            ("private", "2026-10-08T09:03:00Z", "Chrome", "Private (Incognito)", json.dumps({"file_reference": {"file_ref": REF}})),
            ("too_old", "2026-10-08T08:00:00.000100Z", "Excel", "Work", json.dumps({"file_reference": {"file_ref": REF}})),
        ])
    monkeypatch.setattr(db, "DB_PATH", path)
    state = {"enabled": True, "share_approved_at": "2026-10-09T00:00:00Z", "status": "review",
             "starts_at": "2026-10-08T08:00:00.000150Z", "ends_at": "2026-10-08T10:00:00Z",
             "allowed_apps": ["Excel", "Chrome"], "allow_unresolved_browser_container": True,
             "excluded_event_ids": ["excluded"]}
    monkeypatch.setattr(evidence_paging, "read_discovery_state", lambda: state)
    assert not evidence_paging._discovery_observed(REF)
    with sqlite3.connect(path) as con:
        con.execute("INSERT INTO events VALUES (?,?,?,?,?)", ("approved", "2026-10-08T11:04:00+02:00",
                    "Excel", "Work", json.dumps({"file_reference": {"file_ref": REF}})))
    assert evidence_paging._discovery_observed(REF)
    state["excluded_event_ids"].append("approved")
    assert not evidence_paging._discovery_observed(REF)
    state["excluded_event_ids"].clear()
    state["share_approved_at"] = None
    assert not evidence_paging._discovery_observed(REF)
    assert not evidence_paging._discovery_observed("owg:f:%")


def test_file_read_rechecks_authorization_after_decoding(tmp_path, monkeypatch):
    import asyncio
    import hashlib
    import pytest
    from fastapi import HTTPException

    path = tmp_path / "document.txt"
    path.write_text("work evidence")
    observed = {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    states = iter([(True, "approved_discovery"), (False, "revoked")])
    monkeypatch.setattr(evidence_paging, "_authorized_file_read", lambda *_: next(states))
    monkeypatch.setattr(evidence_paging, "resolve_file_reference", lambda _ref: observed)

    class Request:
        async def json(self):
            return {"file_ref": REF}

    with pytest.raises(HTTPException) as error:
        asyncio.run(evidence_paging.read_evidence_file(Request()))
    assert error.value.status_code == 403
