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


def test_file_handoff_decodes_the_same_bytes_it_verified(tmp_path, monkeypatch):
    import asyncio
    import hashlib
    from server.evidence_file_reader import extract_file_bytes

    path = tmp_path / "document.txt"
    path.write_text("verified evidence")
    observed = {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    monkeypatch.setattr(evidence_paging, "_authorized_file_read", lambda *_: (True, "approved_discovery"))
    monkeypatch.setattr(evidence_paging, "resolve_file_reference", lambda _ref: observed)

    def replace_before_decode(data, suffix):
        path.write_text("different unverified contents")
        return extract_file_bytes(data, suffix)

    monkeypatch.setattr(evidence_paging, "extract_file_bytes", replace_before_decode)

    class Request:
        async def json(self):
            return {"file_ref": REF}

    result = asyncio.run(evidence_paging.read_evidence_file(Request()))
    assert result["content"] == "verified evidence"
    assert result["sha256"] == observed["sha256"]


def test_file_archive_expansion_is_bounded():
    import io
    import zipfile
    import pytest
    from server.evidence_file_reader import MAX_ARCHIVE_BYTES, extract_file_bytes

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", b"x" * (MAX_ARCHIVE_BYTES + 1))
    with pytest.raises(ValueError, match="extraction limits"):
        extract_file_bytes(buffer.getvalue(), ".docx")


def test_file_snapshot_rejects_fifo_without_blocking(tmp_path):
    import os
    import pytest
    from server.evidence_file_reader import read_file_snapshot

    if not hasattr(os, "mkfifo") or not hasattr(os, "O_NONBLOCK"):
        pytest.skip("platform does not expose POSIX FIFOs")
    path = tmp_path / "not-a-regular-file"
    os.mkfifo(path)
    with pytest.raises(ValueError, match="not a regular file"):
        read_file_snapshot(path)
