"""Gateway-side re-hardening of browser rows synced by older devices.

Ingest is insert-or-ignore, so rows a device re-hardens locally after an
upgrade are never replaced on the gateway. The gateway must mask them itself.
"""
from __future__ import annotations

import json
import sqlite3

import pytest

from gateway.auth import Principal
from gateway.db import GatewayDB
from token_text import plain

LEAKY_TITLE = "acme.atlassian.net/wiki/spaces/HR/pages/123456789/Layoff+Plan?focusedCommentId=9"


def _start(path) -> GatewayDB:
    """Start a gateway as the app does: schema, then the stored-row re-hardening."""
    db = GatewayDB(f"sqlite:///{path}")
    db.init()
    db.reharden_stored_browser_rows()
    return db


def _principal() -> Principal:
    return Principal("t1", "device", "org1", "actor1", "dev1", frozenset({"events:write"}))


def _browser_event(event_id: str, *, locators: bool = False) -> dict:
    return {
        "event_id": event_id,
        "observed_at": "2026-12-01T10:00:00+00:00",
        "source": "browser",
        "app": "Chrome",
        "window_title": LEAKY_TITLE,
        "event_type": "browser_navigation_started",
        "metadata": {
            "page": {
                "hostname": "acme.atlassian.net",
                "pathname": "/wiki/spaces/HR/pages/123456789/Layoff+Plan",
                "title": LEAKY_TITLE,
            },
            "privacy": {"resource_reference_locators": locators},
            "resource_reference": {"provider": "confluence", "token": "owg:r:abc"},
        },
    }


def _rows(path) -> list[tuple]:
    with sqlite3.connect(path) as conn:
        return conn.execute("SELECT event_id, window_title, metadata_json FROM evidence_events ORDER BY event_id").fetchall()


def _assert_clean(title: str, metadata_json: str) -> None:
    blob = title + metadata_json
    for leak in ("Layoff", "123456789", "focusedCommentId", "/HR/"):
        assert leak not in blob, leak
    assert title == "acme.atlassian.net/wiki/spaces/:space/pages/:id/:title"
    meta = json.loads(metadata_json)
    assert meta["resource_reference"] == {"provider": "confluence", "token": "owg:r:abc"}


def test_ingest_masks_url_titles_and_provider_paths(tmp_path):
    path = tmp_path / "gw.db"
    db = GatewayDB(f"sqlite:///{path}")
    db.init()
    inserted, acked = db.insert_events(_principal(), [_browser_event("e1")])
    assert (inserted, acked) == (1, ["e1"])
    [(_, title, meta)] = _rows(path)
    _assert_clean(title, meta)


def test_upgrade_rehardens_rows_synced_by_older_devices_once(tmp_path):
    path = tmp_path / "gw.db"
    db = GatewayDB(f"sqlite:///{path}")
    db.init()
    ev = _browser_event("legacy")
    with sqlite3.connect(path) as conn:  # row stored before this gateway version
        conn.execute("DELETE FROM gateway_migrations")
        conn.execute(
            "INSERT INTO evidence_events(event_id, observed_at, organization_id, source, app, window_title, event_type, metadata_json, ingested_at)"
            " VALUES (?, ?, 'org1', 'browser', 'Chrome', ?, ?, ?, ?)",
            ("legacy", ev["observed_at"], ev["window_title"], ev["event_type"], json.dumps(ev["metadata"]), ev["observed_at"]),
        )
    _start(path)
    [(_, title, meta)] = _rows(path)
    _assert_clean(title, meta)
    with sqlite3.connect(path) as conn:
        keys = [r[0] for r in conn.execute("SELECT migration_key FROM gateway_migrations")]
    assert len(keys) == 1 and keys[0].startswith("browser_hardening:")
    # A second start does not rescan: a row inserted raw afterwards is untouched.
    with sqlite3.connect(path) as conn:
        conn.execute("UPDATE evidence_events SET window_title = ?", (LEAKY_TITLE,))
    _start(path)
    assert _rows(path)[0][1] == LEAKY_TITLE


def test_rich_locator_rows_keep_provider_path_but_lose_url_title_query(tmp_path):
    path = tmp_path / "gw.db"
    db = GatewayDB(f"sqlite:///{path}")
    db.init()
    db.insert_events(_principal(), [_browser_event("rich", locators=True)])
    [(_, title, meta)] = _rows(path)
    page = json.loads(meta)["page"]
    assert page["pathname"] == "/wiki/spaces/HR/pages/:id/Layoff+Plan"  # rich: no provider minimization
    assert "focusedCommentId" not in title and "focusedCommentId" not in page["title"]


def test_non_browser_events_are_untouched(tmp_path):
    path = tmp_path / "gw.db"
    db = GatewayDB(f"sqlite:///{path}")
    db.init()
    db.insert_events(_principal(), [{"event_id": "d1", "event_type": "app_focus", "app": "Excel", "window_title": "Budget.xlsx", "metadata": {"k": 1}}])
    assert _rows(path)[0][1:] == ("Budget.xlsx", '{"k": 1}')


def test_upgrade_rehardens_every_page_of_stored_rows(tmp_path):
    path = tmp_path / "gw.db"
    _start(path)
    meta = json.dumps(_browser_event("x")["metadata"])
    with sqlite3.connect(path) as conn:
        conn.execute("DELETE FROM gateway_migrations")
        conn.executemany(
            "INSERT INTO evidence_events(event_id, observed_at, organization_id, source, app, window_title, event_type, metadata_json, ingested_at)"
            " VALUES (?, 't', ?, 'browser', 'Chrome', ?, 'browser_navigation', ?, 't')",
            [(f"e{i:05d}", f"org{i % 3}", LEAKY_TITLE, meta) for i in range(1203)],
        )
    _start(path)
    rows = _rows(path)
    assert len(rows) == 1203
    for _, title, metadata_json in rows:
        _assert_clean(title, metadata_json)


LINK = "https://acme.atlassian.net/wiki/spaces/HR/pages/123456789/Layoff+Plan?token=abc#c9"
MASKED_LINK = "https://acme.atlassian.net/wiki/spaces/:space/pages/:id/:title"


def _click_event() -> dict:
    return {
        "event_id": "click", "event_type": "browser_click", "app": "Chrome", "window_title": "Inbox",
        "metadata": {
            "page": {"hostname": "mail.example.com", "pathname": "/", "title": "Inbox"},
            "target": {"label": "Open plan", "href": LINK, "link_url": LINK},
            "frame_url": LINK,
            "links": [LINK],
            "resource_reference": {"provider": "confluence", "token": "owg:r:abc"},
        },
    }


def test_link_urls_get_provider_masking_locally():
    from shared.core.browser_privacy import harden_browser_event
    meta = harden_browser_event(_click_event(), {})["metadata"]
    assert meta["target"]["href"] == meta["target"]["link_url"] == meta["frame_url"] == MASKED_LINK
    assert meta["links"] == [MASKED_LINK]


def test_link_urls_keep_provider_path_when_locators_allowed():
    from shared.core.browser_privacy import harden_browser_event
    meta = harden_browser_event(
        _click_event(), {"business_object_references": True, "resource_reference_locators": True})["metadata"]
    assert meta["target"]["href"] == "https://acme.atlassian.net/wiki/spaces/HR/pages/:id/Layoff+Plan"


def test_gateway_masks_link_urls_synced_by_older_devices(tmp_path):
    path = tmp_path / "gw.db"
    db = GatewayDB(f"sqlite:///{path}")
    db.init()
    db.insert_events(_principal(), [_click_event()])
    meta = json.loads(_rows(path)[0][2])
    assert meta["target"]["href"] == meta["frame_url"] == MASKED_LINK and meta["links"] == [MASKED_LINK]
    assert meta["resource_reference"] == {"provider": "confluence", "token": "owg:r:abc"}
    blob = json.dumps(meta)
    for leak in ("Layoff", "123456789", "token=abc", "c9", "/HR/"):
        assert leak not in blob, leak


def test_gateway_strips_query_from_desktop_browser_url_titles(tmp_path):
    path = tmp_path / "gw.db"
    _start(path)
    leaky = "app.example.com/reset/8f3a9c2e1b7d4f6a0c5e9d1b?token=abc#x - Google Chrome"
    with sqlite3.connect(path) as conn:
        conn.execute("DELETE FROM gateway_migrations")
        conn.executemany(
            "INSERT INTO evidence_events(event_id, observed_at, organization_id, source, app, window_title, event_type, metadata_json, ingested_at)"
            " VALUES (?, 't', 'org1', 'desktop', ?, ?, 'app_focus', '{}', 't')",
            [("chrome", "Google Chrome", leaky), ("notes", "Notepad", "a.com/x?y=1 - Notepad"),
             ("query", "Google Chrome", "acme.zendesk.com?token=abc123 - Google Chrome"),
             ("docs", "Google Chrome", "Q4 plan - Google Docs - Google Chrome")],
        )
    _start(path)
    titles = {r[0]: r[1] for r in _rows(path)}
    assert titles["chrome"] == "app.example.com/reset/:token - Google Chrome", titles["chrome"]
    assert titles["notes"] == "a.com/x?y=1 - Notepad"
    assert titles["query"] == "acme.zendesk.com - Google Chrome", titles["query"]
    assert titles["docs"] == "Q4 plan - Google Docs - Google Chrome"


def test_init_does_not_scan_stored_rows_and_rehardening_resumes_from_checkpoint(tmp_path):
    path = tmp_path / "gw.db"
    _start(path)
    meta = json.dumps(_browser_event("x")["metadata"])
    with sqlite3.connect(path) as conn:
        conn.execute("DELETE FROM gateway_migrations")
        conn.executemany(
            "INSERT INTO evidence_events(event_id, observed_at, organization_id, source, app, window_title, event_type, metadata_json, ingested_at)"
            " VALUES (?, 't', 'org1', 'browser', 'Chrome', ?, 'browser_navigation', ?, 't')",
            [(f"e{i:03d}", LEAKY_TITLE, meta) for i in range(30)],
        )
    db = GatewayDB(f"sqlite:///{path}")
    db.init()
    assert all(r[1] == LEAKY_TITLE for r in _rows(path))  # startup path no longer scans

    calls = {"n": 0}
    real = db._reharden_rows

    def crash_after_first_batch(conn, rows):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("restart")
        return real(conn, rows)

    db._reharden_rows = crash_after_first_batch
    try:
        db.reharden_stored_browser_rows(batch_size=10)
    except RuntimeError:
        pass
    db._reharden_rows = real
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT last_event_id FROM gateway_migration_progress").fetchone()[0] == "e009"
    assert db.reharden_stored_browser_rows(batch_size=10) == 20  # resumes; does not redo the first batch
    for _, title, metadata_json in _rows(path):
        _assert_clean(title, metadata_json)
    with sqlite3.connect(path) as conn:
        assert not conn.execute("SELECT 1 FROM gateway_migration_progress").fetchone()


def test_app_startup_rehardens_in_background(tmp_path):
    import time
    from fastapi.testclient import TestClient
    from gateway.app import create_app
    path = tmp_path / "gw.db"
    db = GatewayDB(f"sqlite:///{path}")
    db.init()
    ev = _browser_event("legacy")
    with sqlite3.connect(path) as conn:
        conn.execute(
            "INSERT INTO evidence_events(event_id, observed_at, organization_id, source, app, window_title, event_type, metadata_json, ingested_at)"
            " VALUES ('legacy', 't', 'org1', 'browser', 'Chrome', ?, 'browser_navigation', ?, 't')",
            (LEAKY_TITLE, json.dumps(ev["metadata"])),
        )
    with TestClient(create_app(db=db)):
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and _rows(path)[0][1] == LEAKY_TITLE:
            time.sleep(0.05)
    _assert_clean(*_rows(path)[0][1:])


def test_gateway_tokenizes_personal_details_synced_by_older_devices(tmp_path):
    path = tmp_path / "gw.db"
    _start(path)
    meta = {"page": {"hostname": "example.com", "pathname": "/inbox/jane.doe@acme.com/ssn/123-45-6789",
                     "title": "W-2 for SSN 123-45-6789"},
            "target": {"href": "https://example.com/u/jane@acme.com"}}
    with sqlite3.connect(path) as conn:
        conn.execute("DELETE FROM gateway_migrations")
        conn.executemany(
            "INSERT INTO evidence_events(event_id, observed_at, organization_id, source, app, window_title, event_type, metadata_json, ingested_at)"
            " VALUES (?, 't', 'org1', ?, ?, ?, 'e', ?, 't')",
            [("page", "browser", "Chrome", "Inbox jane.doe@acme.com", json.dumps(meta)),
             ("desk", "desktop", "Google Chrome", "SSN 123-45-6789 - Google Chrome", "{}"),
             ("code", "desktop", "Code", "SSN 123-45-6789 - notes.txt", "{}")],
        )
    _start(path)
    rows = {r[0]: r for r in _rows(path)}
    blob = rows["page"][1] + rows["page"][2] + rows["desk"][1]
    for leak in ("jane", "123-45-6789"):
        assert leak not in blob, leak
    assert "EMAIL_" in blob and "SENSITIVE_NUMBER_" in blob
    # Desktop titles are re-tokenized too (devices tokenize them in every
    # profile); their metadata is left exactly as the device sent it.
    assert rows["code"][1].startswith("SSN SENSITIVE_NUMBER_") and rows["code"][2] == "{}"
    before = _rows(path)
    _start(path)
    assert _rows(path) == before


def test_urls_embedded_in_link_text_are_masked_locally_and_on_gateway():
    from shared.core.browser_privacy import harden_browser_event, reharden_synced_browser_event
    event = {"app": "Google Chrome", "window_title": "Docs", "metadata": {
        "page": {"hostname": "example.com", "pathname": "/"},
        "target": {"text": "see https://acme.atlassian.net/wiki/spaces/HR/pages/123456789/Layoff-Plan",
                   "aria_label": "Open https://app.hubspot.com/contacts/1234567/record/0-1/987"}}}
    for out in (harden_browser_event(event, {}), reharden_synced_browser_event(event)):
        blob = json.dumps(out["metadata"]["target"])
        for leak in ("Layoff", "123456789", "/HR/", "1234567", "987"):
            assert leak not in blob, leak
        assert out["metadata"]["target"]["text"].startswith("see https://acme.atlassian.net/wiki/spaces/:space")


def test_retained_exclusions_reharden_app_and_metadata_without_losing_event_identity(tmp_path):
    path = tmp_path / "gw.db"
    db = GatewayDB(f"sqlite:///{path}")
    db.init()
    rows = [
        ("org1", "same", "msedge.exe", "SECRET (InPrivate)", {}),
        ("org1", "chat", "Signal.exe", "SECRET", {}),
        ("org1", "page", "Chrome", "Work", {"page": {"hostname": "web.whatsapp.com"}}),
        ("org1", "dash", "Firefox", "SECRET — Private Browsing", {}),
        ("org2", "same", "Slack", "Work messages", {"time": 17}),
    ]
    with sqlite3.connect(path) as conn:
        conn.executemany(
            "INSERT INTO evidence_events(event_id, observed_at, organization_id, source, app, window_title, event_type, metadata_json, ingested_at)"
            " VALUES (?, 't', ?, 'browser', ?, ?, 'browser_click', ?, 't')",
            [(event_id, org, app, title, json.dumps(dict(meta, target={"label": "SECRET"}) if org == "org1" else meta))
             for org, event_id, app, title, meta in rows],
        )
    assert db.reharden_stored_browser_rows(batch_size=2) == 4
    with sqlite3.connect(path) as conn:
        actual = conn.execute(
            "SELECT organization_id, event_id, app, window_title, metadata_json FROM evidence_events ORDER BY organization_id, event_id"
        ).fetchall()
    assert len(actual) == 5
    for org, event_id, app, title, metadata_json in actual:
        if org == "org1":
            assert app == "Excluded"
            assert title == ""
            assert "SECRET" not in metadata_json
            assert json.loads(metadata_json)["excluded"] is True
        else:
            assert event_id == "same"
            assert (app, title, json.loads(metadata_json)) == ("Slack", "Work messages", {"time": 17})
    assert db.reharden_stored_browser_rows(batch_size=2) == 0


def test_new_gateway_ingest_excludes_before_persisting_legacy_payload(tmp_path):
    path = tmp_path / "gw.db"
    db = GatewayDB(f"sqlite:///{path}")
    db.init()
    raw = {"event_id": "chat", "source": "browser_extension", "event_type": "browser_click",
           "app": "Chrome", "window_title": "Work", "metadata": {
               "page": {"hostname": "web.whatsapp.com", "title": "SECRET"},
               "target": {"label": "SECRET"},
               "resource_reference": {"locator": "SECRET"},
           }}
    assert db.insert_events(_principal(), [raw]) == (1, ["chat"])
    with sqlite3.connect(path) as conn:
        app, title, meta = conn.execute(
            "SELECT app, window_title, metadata_json FROM evidence_events WHERE event_id = 'chat'"
        ).fetchone()
    assert (app, title) == ("Excluded", "")
    assert json.loads(meta)["excluded_by"] == "personal_chat_default"
    assert "SECRET" not in meta


@pytest.mark.parametrize("batch_size,interrupt", [
    (1, False), (2, False), (3, False), (7, False), (500, False),
    (1, True), (2, True), (3, True),
])
def test_gateway_migration_keeps_canonical_source_and_aliases_on_legacy_rows(tmp_path, batch_size, interrupt):
    path = tmp_path / "gw.db"
    db = GatewayDB(f"sqlite:///{path}")
    db.init()
    rows = [
        ("org1", "same", "Excluded", "browser_extension", "app_focus", "SYNTHETIC_SECRET", "{}"),
        ("org1", "alias", "Editor", "desktop", "app_focus", "SYNTHETIC_SECRET",
         json.dumps({"container_app": "Signal.exe", "target": {"label": "SYNTHETIC_SECRET"}})),
        ("org1", "whitespace", "\tSignal.exe\n", "desktop", "focus_span", "SYNTHETIC_SECRET", "{}"),
        ("org1", "corrupt", "msedge.exe", "desktop", "focus_span", "SYNTHETIC_SECRET (InPrivate)", "not-json"),
        ("org1", "scalar", "Signal", "desktop", "focus_span", "SYNTHETIC_SECRET", '"SYNTHETIC_SECRET"'),
        ("org1", "bad-excluded", "Excluded", "browser_extension", "app_focus", "SYNTHETIC_SECRET", "[]"),
        ("org2", "same", "Excluded", "desktop", "focus_span", "", '{"time": 17, "excluded": true}'),
        ("org2", "corrupt", "Editor", "desktop", "focus_span", "Work", "not-json"),
        ("org2", "whitespace", "Signal Desktop Helper", "desktop", "focus_span", "Work", "{}"),
        ("org2", "alias", "Editor", "desktop", "focus_span", "Work", '{"container_app": "Editor"}'),
    ]
    with sqlite3.connect(path) as conn:
        conn.executemany(
            "INSERT INTO evidence_events(organization_id, event_id, app, source, event_type, window_title, metadata_json, observed_at, ingested_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, 't', 't')", rows,
        )
    if interrupt:
        original_reharden = db._reharden_rows
        calls = 0

        def interrupt_after_first_batch(conn, rows):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise RuntimeError("interrupted")
            return original_reharden(conn, rows)

        db._reharden_rows = interrupt_after_first_batch
        with pytest.raises(RuntimeError, match="interrupted"):
            db.reharden_stored_browser_rows(batch_size=batch_size)
        db._reharden_rows = original_reharden
        with sqlite3.connect(path) as conn:
            assert conn.execute("SELECT COUNT(*) FROM gateway_migration_progress").fetchone()[0] == 1
        assert db.reharden_stored_browser_rows(batch_size=batch_size) == 6 - batch_size
    else:
        assert db.reharden_stored_browser_rows(batch_size=batch_size) == 6
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM gateway_migration_progress").fetchone()[0] == 0
        actual = conn.execute(
            "SELECT organization_id, event_id, app, source, event_type, window_title, metadata_json "
            "FROM evidence_events ORDER BY organization_id, event_id"
        ).fetchall()
    assert len(actual) == len(rows)
    original = {(row[0], row[1]): row for row in rows}
    for row in actual:
        if row[0] == "org1":
            assert row[2] == "Excluded"
            assert row[3:5] == original[row[:2]][3:5]
            assert row[5] == ""
            assert json.loads(row[6])["excluded"] is True
            assert "SYNTHETIC_SECRET" not in row[6]
        else:
            assert row == original[row[:2]]
    assert db.reharden_stored_browser_rows(batch_size=batch_size) == 0


@pytest.mark.parametrize("batch_size", [0, -1, True, 1.5, "2", None])
def test_gateway_migration_rejects_invalid_batch_size_without_marking_complete(tmp_path, batch_size):
    db = GatewayDB(f"sqlite:///{tmp_path / 'gw.db'}")
    db.init()
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO evidence_events(event_id, observed_at, organization_id, source, app, window_title, event_type, metadata_json, ingested_at)"
            " VALUES ('legacy', 't', 'org1', 'desktop', 'Signal.exe', 'SYNTHETIC_SECRET', 'focus_span', '{}', 't')"
        )
    with pytest.raises(ValueError, match="positive integer"):
        db.reharden_stored_browser_rows(batch_size=batch_size)
    with db.connect() as conn:
        assert not conn.execute("SELECT 1 FROM gateway_migrations").fetchone()
        assert not conn.execute("SELECT 1 FROM gateway_migration_progress").fetchone()
        assert conn.execute("SELECT window_title FROM evidence_events").fetchone()[0] == "SYNTHETIC_SECRET"
    assert db.reharden_stored_browser_rows(batch_size=1) == 1


@pytest.mark.parametrize("sizes", [(1, 3, 5, 7), (2, 2, 2, 2), (40, 5, 10, 1)])
def test_concurrent_gateway_migration_replicas_share_checkpoint(tmp_path, sizes):
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor

    path = tmp_path / "gw.db"
    db = GatewayDB(f"sqlite:///{path}")
    db.init()
    with db.connect() as conn:
        conn.executemany(
            "INSERT INTO evidence_events(event_id, observed_at, organization_id, source, app, window_title, event_type, metadata_json, ingested_at)"
            " VALUES (?, 't', ?, 'desktop', 'Signal.exe', 'SYNTHETIC_SECRET', 'focus_span', '{}', 't')",
            [(f"e{i:03d}", org) for org in ("org1", "org2") for i in range(40)],
        )
    ready = threading.Barrier(4)

    def run(batch_size):
        replica = GatewayDB(f"sqlite:///{path}")
        original = replica._reharden_rows

        def slow_batch(conn, rows):
            # Widen the race window between selecting and writing a batch.
            time.sleep(0.005)
            return original(conn, rows)

        replica._reharden_rows = slow_batch
        ready.wait(timeout=10)
        return replica.reharden_stored_browser_rows(batch_size=batch_size)

    with ThreadPoolExecutor(max_workers=4) as pool:
        counts = list(pool.map(run, sizes))
    assert sum(counts) == 80
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM gateway_migrations").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM gateway_migration_progress").fetchone()[0] == 0
        actual = conn.execute("SELECT organization_id, event_id, app, window_title, metadata_json FROM evidence_events").fetchall()
    assert len(actual) == 80
    assert len({(row[0], row[1]) for row in actual}) == 80
    assert all(row[2] == "Excluded" and row[3] == "" and json.loads(row[4])["excluded"] for row in actual)
    assert db.reharden_stored_browser_rows(batch_size=1) == 0


def test_gateway_migration_batch_rewrite_rolls_back_without_advancing_checkpoint(tmp_path):
    db = GatewayDB(f"sqlite:///{tmp_path / 'gw.db'}")
    db.init()
    with db.connect() as conn:
        conn.executemany(
            "INSERT INTO evidence_events(event_id, observed_at, organization_id, source, app, window_title, event_type, metadata_json, ingested_at)"
            " VALUES (?, 't', 'org1', 'desktop', 'Signal.exe', 'SYNTHETIC_SECRET', 'focus_span', '{}', 't')",
            [(f"e{i}",) for i in range(8)],
        )
    original = db._reharden_rows

    def fail_after_rewrite(conn, rows):
        original(conn, rows)
        raise RuntimeError("interrupted after rewrite")

    db._reharden_rows = fail_after_rewrite
    with pytest.raises(RuntimeError, match="interrupted after rewrite"):
        db.reharden_stored_browser_rows(batch_size=2)
    db._reharden_rows = original
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM evidence_events WHERE window_title = 'SYNTHETIC_SECRET'").fetchone()[0] == 8
        assert not conn.execute("SELECT 1 FROM gateway_migration_progress").fetchone()
        assert not conn.execute("SELECT 1 FROM gateway_migrations").fetchone()
    assert db.reharden_stored_browser_rows(batch_size=2) == 8
    assert db.reharden_stored_browser_rows(batch_size=2) == 0


def test_gateway_retokenizes_desktop_titles_missed_by_older_devices(tmp_path):
    path = tmp_path / "gw.db"
    _start(path)
    titles = {"ru": ("Slack", "Chat with Иван Петров"), "ip": ("Terminal", "ssh 203.0.113.42"),
              "med": ("Adobe Acrobat", "Medicare 2123 45670 1"), "home": ("Finder", "/Users/priya.raman/Documents"),
              "plain": ("Excel", "Budget.xlsx")}
    with sqlite3.connect(path) as conn:
        conn.execute("DELETE FROM gateway_migrations")
        conn.executemany(
            "INSERT INTO evidence_events(event_id, observed_at, organization_id, source, app, window_title, event_type, metadata_json, ingested_at)"
            " VALUES (?, 't', 'org1', 'desktop', ?, ?, 'app_focus', '{\"k\": 1}', 't')",
            [(k, app, title) for k, (app, title) in titles.items()],
        )
    _start(path)
    rows = {r[0]: r for r in _rows(path)}
    for leak in ("Иван", "203.0.113.42", "45670", "priya"):
        assert leak not in plain("".join(f"{r[1]}\n" for r in rows.values())), leak
    assert rows["plain"][1] == "Budget.xlsx"
    assert all(r[2] == '{"k": 1}' for r in rows.values())  # device metadata untouched
    before = _rows(path)
    _start(path)
    assert _rows(path) == before
