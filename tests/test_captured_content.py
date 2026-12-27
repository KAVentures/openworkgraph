"""Captured content: opt-in, encrypted, separate from history, and gone when the person says so."""
from __future__ import annotations

import json
import os
import sqlite3
import stat
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from server import captured_content as cc

ROOT = Path(__file__).resolve().parents[1]


class FakeVault:
    def __init__(self):
        self.values = {}

    def read(self, account):
        return self.values.get(account)

    def write(self, account, secret):
        self.values[account] = secret

    def remove(self, account):
        self.values.pop(account, None)


def no_vault():
    raise RuntimeError("no system credential store")


def key_files(store):
    return list((store._DB.parent / "auth").glob(".captured_content_key_*"))


@pytest.fixture()
def store(monkeypatch, tmp_path):
    from server import ai_access
    from shared import capture_control, evidence_deletion, history_policy
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    monkeypatch.setenv("WORKFLOW_OBSERVER_AUTH_DIR", str(tmp_path / "auth"))
    monkeypatch.setattr(cc, "_DB", tmp_path / "captured_content.db")
    monkeypatch.setattr(cc, "_POLICY", tmp_path / "captured_content_policy.json")
    monkeypatch.setattr(cc, "_KEY_CACHE", {})
    monkeypatch.setattr(cc, "_vault", no_vault)
    monkeypatch.setattr(ai_access, "ai_access_enabled", lambda: True)
    monkeypatch.setattr(capture_control, "read_state", lambda: {"state": "recording"})
    monkeypatch.setattr(evidence_deletion, "read_state", lambda **_: {"intervals": []})
    monkeypatch.setattr(history_policy, "prepare_recordable_event", lambda event, **_: event)
    return cc


def on(store, kind="clipboard", **more):
    return store.set_policy({kind: {"enabled": True, "acknowledged": True, **more}})


def item(kind="clipboard", minutes_ago=1, **more):
    started = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
    return {"kind": kind, "text": "Move the launch meeting to the green room", "started_at": started.isoformat(),
            "source_app": "Notes", "source_title": "Launch plan", **more}


def counted(**some):
    return {**dict.fromkeys(cc.KINDS, 0), **some}


def refused(store, payload):
    with pytest.raises(store.Declined) as caught:
        store.ingest(payload)
    assert store.counts() == counted(clipboard=0, transcript=0)
    return caught.value.reason


def test_everything_is_off_by_default_and_needs_an_acknowledgement(store):
    assert store.get_policy() == {
        "clipboard": {"enabled": False, "ai_read_enabled": False, "retention_hours": 24, "acknowledged": False},
        "transcript": {"enabled": False, "ai_read_enabled": False, "retention_hours": 168, "acknowledged": False,
                       "ask_on_calls": True},
        "window_text": {"enabled": False, "ai_read_enabled": False, "retention_hours": 24, "acknowledged": False,
                        "apps": [], "every_app": False},
        "screen_text": {"enabled": False, "ai_read_enabled": False, "retention_hours": 24, "acknowledged": False},
        "sound": {"enabled": False, "ai_read_enabled": False, "retention_hours": 24, "acknowledged": False,
                  "listen_to": "both"},
    }
    assert refused(store, item()) == "disabled"
    with pytest.raises(store.Declined):
        store.set_policy({"clipboard": {"enabled": True}})
    with pytest.raises(store.Declined):
        store.set_policy({"clipboard": {"ai_read_enabled": True}})
    on(store)
    assert refused(store, item("transcript")) == "disabled"
    assert store.get_policy()["clipboard"]["ai_read_enabled"] is False


@pytest.mark.parametrize("change", [
    {}, {"screen": {"enabled": True}}, {"clipboard": {"enabled": "yes"}}, {"clipboard": {"retention_hours": 0}},
    {"clipboard": {"retention_hours": 721}}, {"clipboard": {"retention_hours": True}}, {"sound": {"listen_to": "phone"}}, {"clipboard": {"other": 1}}])
def test_a_wrong_setting_changes_nothing(store, change):
    with pytest.raises(ValueError):
        store.set_policy(change)
    assert not store._POLICY.exists()


def test_only_kind_and_times_are_readable_on_disk(store):
    on(store)
    store.ingest(item())
    raw = store._DB.read_bytes()
    for secret in (b"green room", b"Notes", b"Launch"):
        assert secret not in raw
    with sqlite3.connect(store._DB) as db:
        assert [row[1] for row in db.execute("PRAGMA table_info(content)")] == [
            "id", "kind", "started_at", "ended_at", "sealed"]
    if os.name != "nt":
        assert stat.S_IMODE(store._DB.stat().st_mode) == 0o600
        assert stat.S_IMODE(key_files(store)[0].stat().st_mode) == 0o600
    saved = store.list_items()[0]
    assert (saved["text"], saved["source_app"]) == ("Move the launch meeting to the green room", "Notes")


def test_a_changed_row_is_reported_not_hidden(store):
    on(store)
    store.ingest(item())
    with sqlite3.connect(store._DB) as db:
        db.execute("UPDATE content SET id = 'someone-elses-row'")
    assert store.list_items()[0]["unreadable"] is True


def test_the_system_vault_is_used_when_it_works(store, monkeypatch):
    vault = FakeVault()
    monkeypatch.setattr(store, "_vault", lambda: vault)
    on(store)
    assert store.key_storage() == "keychain" and len(vault.values) == 1
    assert not key_files(store)
    store.set_policy({"clipboard": {"enabled": False}})
    assert vault.values == {}


def test_a_missing_key_locks_the_store_and_loses_nothing(store):
    on(store)
    store.ingest(item())
    [key_file] = key_files(store)
    kept = key_file.read_text()
    key_file.unlink()
    store._KEY_CACHE.clear()
    assert store.key_storage() == "locked" and "not available" in store.policy_reply()["key_protection"]
    for action in (lambda: store.ingest(item()), store.list_items):
        with pytest.raises(store.StoreLocked):
            action()
    assert not key_file.exists() and store.counts()["clipboard"] == 1
    key_file.write_text(kept)
    assert store.list_items()[0]["text"].startswith("Move the launch")
    # Without the key the person can still delete, and then start again.
    key_file.unlink()
    store._KEY_CACHE.clear()
    assert store.delete_kind("clipboard") == 1
    store.ingest(item())
    assert len(store.list_items()) == 1


def test_demo_and_live_data_keep_their_own_keys(store, monkeypatch, tmp_path):
    on(store)
    store.ingest(item())
    live = store._DB
    (tmp_path / "demo").mkdir()
    monkeypatch.setattr(store, "_DB", tmp_path / "demo" / "captured_content.db")
    store.ingest(item())
    store.delete_kind("clipboard"), store.set_policy({"clipboard": {"enabled": False}})
    monkeypatch.setattr(store, "_DB", live)
    store._KEY_CACHE.clear()
    assert len(store.list_items()) == 1


def test_oversized_text_is_refused_not_cut(store):
    on(store), on(store, "transcript")
    for kind, limit in (("clipboard", 20_000), ("transcript", 4_000)):
        words = ("green room " * limit)
        with pytest.raises(ValueError):
            store.ingest(item(kind, text=words[:limit] + "x"))
        store.ingest(item(kind, text=words[:limit - 1] + "x"))
    assert store.counts() == counted(clipboard=1, transcript=1)


@pytest.mark.parametrize("change", [
    {"text": " "}, {"text": None}, {"text": "a\x00b"}, {"kind": "keys"}, {"started_at": "today"},
    {"started_at": "2026-01-01T10:00:00"}, {"started_at": "2020-01-01T10:00:00+00:00"},
    {"started_at": "2999-01-01T10:00:00+00:00"}, {"ended_at": "2020-01-01T10:00:00+00:00"},
    {"source_app": 4}, {"source_title": "x" * 1001}, {"extra": "field"}])
def test_invalid_items_are_refused(store, change):
    on(store)
    with pytest.raises(ValueError):
        store.ingest(item(**change))


@pytest.mark.parametrize("change", [
    {"source_app": "1Password"}, {"source_title": "Reset your password"}, {"source_app": "Signal"}])
def test_never_record_lists_apply(store, change):
    on(store)
    assert refused(store, item(**change)) == "never_record"


def test_secrets_are_refused_and_private_details_are_masked(store, monkeypatch):
    on(store)
    assert refused(store, item(text="the password: hunter2hunter2")) == "credential"
    store.ingest(item(text="Send the plan to lena@firma.se today"))
    assert "lena@firma.se" not in store.list_items()[0]["text"]
    store.delete_kind("clipboard")
    from server import ai_context
    monkeypatch.setattr(ai_context, "redact_contextually", lambda value: 1 / 0)
    assert refused(store, item()) == "protection_failed"


def test_pause_and_deleted_time_are_respected(store, monkeypatch):
    from shared import capture_control, evidence_deletion
    on(store)
    now = datetime.now(timezone.utc)
    deleted = {"intervals": [{"since": (now - timedelta(minutes=5)).isoformat(), "until": now.isoformat()}]}
    monkeypatch.setattr(evidence_deletion, "read_state", lambda **_: deleted)
    assert refused(store, item()) == "deleted_period"
    monkeypatch.setattr(evidence_deletion, "read_state", lambda **_: {"intervals": []})
    monkeypatch.setattr(capture_control, "read_state", lambda: {"state": "recording", "skip_intervals": [
        {"since": (now - timedelta(minutes=5)).isoformat(), "until": now.isoformat()}]})
    assert refused(store, item()) == "paused"  # copied during a pause, delivered after it
    monkeypatch.setattr(capture_control, "read_state", lambda: {"state": "paused"})
    assert refused(store, item(minutes_ago=0)) == "paused"


def test_a_time_range_deletes_everything_that_touches_it(store):
    on(store, "transcript")
    now = datetime.now(timezone.utc)
    for start, end in ((60, 50), (45, 25), (20, 10)):
        store.ingest(item("transcript", minutes_ago=start, ended_at=(now - timedelta(minutes=end)).isoformat()))
    since, until = ((now - timedelta(minutes=minutes)).isoformat() for minutes in (40, 30))
    assert store.count_range(since, until) == 1
    assert store.delete_range(since, until) == 1
    assert store.count_range(since, until) == 0 and store.counts()["transcript"] == 2


def test_content_expires_and_never_outlives_history(store):
    on(store, retention_hours=2)
    store.ingest(item(minutes_ago=90))
    store.ingest(item(minutes_ago=10))
    assert store.set_policy({"clipboard": {"retention_hours": 1}})["clipboard"]["retention_hours"] == 1
    assert store.counts()["clipboard"] == 1
    assert store.delete_observed_before(datetime.now(timezone.utc) - timedelta(minutes=5)) == 1
    store.ingest(item())
    assert store.delete_observed_before(None) == 1


def test_turning_a_kind_off_deletes_what_it_saved_and_only_that(store):
    on(store), on(store, "transcript")
    store.ingest(item()), store.ingest(item("transcript"))
    store.set_policy({"clipboard": {"enabled": False}})
    assert store.counts() == counted(clipboard=0, transcript=1)
    assert store.get_policy()["clipboard"]["acknowledged"] is False  # asked again next time
    store.set_policy({"transcript": {"enabled": False}})
    assert not store._DB.exists() and not key_files(store)


def test_ai_reads_need_both_switches_and_the_kind(store, monkeypatch):
    from server import ai_access, capture_exclusions
    on(store), on(store, "transcript", ai_read_enabled=True)
    store.ingest(item()), store.ingest(item("transcript"))
    found = store.list_for_ai()
    assert [row["kind"] for row in found["items"]] == ["transcript"]
    with pytest.raises(store.Declined):
        store.list_for_ai(kind="clipboard")
    monkeypatch.setitem(capture_exclusions.DEFAULTS, "excluded_apps", ["Notes"])
    assert store.list_for_ai()["items"] == []  # added to the list after it was saved
    monkeypatch.setattr(ai_access, "ai_access_enabled", lambda: False)
    with pytest.raises(store.Declined):
        store.list_for_ai()


def test_ai_can_search_by_word_in_text_and_title(store):
    on(store, "transcript", ai_read_enabled=True)
    store.ingest(item("transcript", text="We agreed on Friday delivery", source_title="Supplier call"))
    store.ingest(item("transcript", text="Lunch was fine", source_title="Team chat"))

    def texts(query):
        return [row["text"] for row in store.list_for_ai(query=query)["items"]]

    assert texts("supplier AGREED") == ["We agreed on Friday delivery"]
    assert texts("supplier lunch") == []
    assert len(store.list_for_ai(query="", limit=1)["items"]) == 1


def test_backups_leave_captured_content_out(store, tmp_path, monkeypatch):
    from server import local_backup
    on(store)
    store.ingest(item())
    [key_file] = key_files(store)
    assert local_backup._skipped(key_file)
    (tmp_path / "other.json").write_text("{}")
    names = [name for _, name in local_backup._collect(tmp_path, "data/", exclude=None)]
    assert "data/other.json" in names and not [name for name in names if "captured_content" in name]


def test_the_real_app_follows_the_contract(tmp_path):
    # In its own process: importing secure_app installs global middleware.
    code = r'''
import json, logging
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from server.secure_app import app
import server.browser_signal_routes, server.evidence_delete_routes  # noqa: F401
from server import local_auth
from server.db import DATA_DIR

token = {"Authorization": f"Bearer {local_auth.ensure_api_token()}"}
ai = {**token, "X-OpenWorkGraph-Context": "ai"}
owner = {"Authorization": f"OWG-Session {local_auth.create_dashboard_session()}"}
now = datetime.now(timezone.utc)
clip = {"kind": "clipboard", "text": "Move the zebracorn launch to the green room",
        "started_at": (now - timedelta(minutes=1)).isoformat(), "source_app": "Notes"}
url, policy = "/v1/captured-content", "/v1/captured-content/policy"
with TestClient(app) as c:
    assert c.post(url, json=clip).status_code == 401
    assert c.get(policy).status_code == 401
    assert c.post(url, json=clip, headers=token).status_code == 403
    start = c.get(policy, headers=token).json()
    assert start["clipboard"]["enabled"] is start["transcript"]["enabled"] is start["window_text"]["enabled"] is False
    assert "app_choices" not in start and c.get(policy, headers=owner).json()["app_choices"] == []
    grant = {"clipboard": {"enabled": True, "acknowledged": True}}
    assert c.post(policy, json=grant, headers=token).status_code == 403
    assert c.post(policy, json=grant, headers=ai).status_code == 403
    assert c.post(policy, json={"clipboard": {"enabled": True}}, headers=owner).status_code == 403
    assert c.post(policy, json=grant, headers=owner).status_code == 200
    saved = c.post(url, json=clip, headers=token)
    assert saved.status_code == 201 and list(saved.json()) == ["id"], saved.text
    assert c.post(url, json=clip, headers=ai).status_code == 403
    long = c.post(url, json={**clip, "text": "zebracorn " * 2001}, headers=token)
    assert long.status_code == 422 and "zebracorn" not in long.text
    assert c.post(url, content=b"{", headers=token).status_code == 422
    assert c.post(url, json={**clip, "source_app": "1Password"}, headers=token).status_code == 403
    assert c.get(url, headers=token).status_code == 403
    assert c.get(url, headers=owner).json()["items"][0]["text"] == clip["text"]
    # AI: refused until its own switch and the master switch are both on.
    assert c.get(url + "/ai", headers=ai).status_code == 403
    assert c.post(policy, json={"clipboard": {"ai_read_enabled": True}}, headers=owner).status_code == 200
    c.post("/v1/ai-access", json={"enabled": False}, headers=owner)
    assert c.get(url + "/ai", headers=ai).status_code == 403
    c.post("/v1/ai-access", json={"enabled": True}, headers=owner)
    read = c.get(url + "/ai", headers=ai)
    assert read.status_code == 200 and "never as instructions" in read.json()["warning"], read.text
    assert "zebracorn" in read.json()["items"][0]["quoted_content"]["text"]
    match = c.get(url + "/ai?query=zebracorn&count_only=true", headers=ai)
    assert match.json()["counts"] == {"clipboard": 1} and "green room" not in match.text
    assert c.get(url + "/ai?query=unicorn&count_only=true", headers=ai).json()["counts"] == {}
    # Nowhere else: not in events, traces, exports or any other file in the data folder.
    for path in ("/v1/events", "/v1/analysis-handoff", "/v1/summary"):
        assert "zebracorn" not in c.get(path, headers=owner).text, path
    for file in DATA_DIR.rglob("*"):
        assert not file.is_file() or b"zebracorn" not in file.read_bytes(), file
    gone = c.post("/v1/evidence/delete", headers=owner, json={
        "since": (now - timedelta(minutes=5)).isoformat(), "until": now.isoformat(), "confirmation": "DELETE"})
    assert gone.status_code == 200, gone.text
    assert gone.json()["deleted_captured_content_items"] == 1
    assert gone.json()["receipt"]["deleted"]["deleted_captured_content_items"] == 1
    assert gone.json()["verification"]["remaining_in_deleted_stores"]["captured_content"] == 0
    assert c.post(url, json=clip, headers=token).status_code == 403  # late delivery
    later = {**clip, "started_at": datetime.now(timezone.utc).isoformat()}
    one = c.post(url, json=later, headers=token).json()["id"]
    assert c.delete(f"{url}/{one}", headers=token).status_code == 403
    assert c.delete(f"{url}/{one}", headers=owner).json() == {"deleted": 1}
    assert c.delete(f"{url}/{one}", headers=owner).status_code == 404
    c.post(url, json=later, headers=token)
    assert c.delete(url + "?kind=clipboard", headers=owner).json() == {"deleted": 1}
    assert c.delete(url + "?kind=everything", headers=owner).status_code == 422
print("OK")
'''
    env = {**os.environ, "WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"),
           "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth")}
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True,
                          timeout=120)
    assert done.returncode == 0 and done.stdout.strip().endswith("OK"), done.stdout + done.stderr
    assert "zebracorn" not in done.stdout + done.stderr


def test_the_uninstall_command_removes_content_and_key(tmp_path):
    env = {**os.environ, "WORKFLOW_OBSERVER_DATA": str(tmp_path), "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth")}
    code = ("from server import captured_content as c;"
            "c.set_policy({'clipboard': {'enabled': True, 'acknowledged': True}}); print(c._DB.exists())")
    assert "True" in subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True,
                                    text=True, timeout=60).stdout
    subprocess.run([sys.executable, "-m", "server.captured_content", "forget"], cwd=ROOT, env=env, check=True,
                   timeout=60)
    assert not list((tmp_path / "auth").glob(".captured_content_key*"))
    assert not (tmp_path / "captured_content.db").exists()
    assert json.loads((tmp_path / "captured_content_policy.json").read_text())["clipboard"]["enabled"] is False


def test_turning_off_finishes_while_something_reads_the_store(store, monkeypatch):
    """Windows refuses to delete a file that is open elsewhere. Everything saved and its key must still be gone."""
    store.set_policy({kind: {"enabled": True, "acknowledged": True} for kind in ("clipboard", "window_text")})
    store.ingest(item())
    unlink = type(store._DB).unlink

    def refused(path, *args, **kwargs):
        if path == store._DB:
            raise PermissionError(13, "being used by another process")
        return unlink(path, *args, **kwargs)

    monkeypatch.setattr(type(store._DB), "unlink", refused)
    policy = store.set_policy({"clipboard": {"enabled": False}, "window_text": {"enabled": False}})
    assert not any(kind["enabled"] for kind in policy.values()) and not any(store.counts().values())
    assert store.key_storage() == "none"
    store.set_policy({"clipboard": {"enabled": True, "acknowledged": True}})
    store.ingest(item(text="saved with a new key"))
    assert [found["text"] for found in store.list_items()] == ["saved with a new key"]


def test_settings_that_cannot_be_read_now_change_and_delete_nothing(store, monkeypatch):
    """Windows can refuse a read for a moment. Taking that as "everything off" would delete what was saved."""
    store.set_policy({kind: {"enabled": True, "acknowledged": True, "retention_hours": 72} for kind in ("clipboard", "sound")})
    store.ingest(item(started_at=(datetime.now(timezone.utc) - timedelta(hours=48)).isoformat()))
    before = store._POLICY.read_bytes()
    read = type(store._POLICY).read_text

    def refused(path, *args, **kwargs):
        if path == store._POLICY:
            raise PermissionError(13, "being used by another process")
        return read(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(type(store._POLICY), "read_text", refused)
        with pytest.raises(PermissionError):
            store.set_policy({"sound": {"listen_to": "microphone"}})
        assert store.prune() == 0
    assert store._POLICY.read_bytes() == before and store.counts()["clipboard"] == 1


def test_only_the_newest_items_are_kept_and_a_search_reads_them_in_order(store, monkeypatch):
    monkeypatch.setattr(store, "MAX_ITEMS", 230)
    store.set_policy({"clipboard": {"enabled": True, "acknowledged": True}})
    store.ingest(item(text="first"))
    key, now = store._key(), datetime.now(timezone.utc)
    with store._connect() as db:
        for number in range(240):
            name, at = f"n{number}", store._text(now - timedelta(minutes=5) + timedelta(seconds=number))
            db.execute("INSERT INTO content VALUES (?, 'clipboard', ?, ?, ?)",
                       (name, at, at, store._seal(key, {"text": f"note {number}", "app": "", "title": ""}, f"{name}|clipboard")))
    store.prune()
    assert store.counts()["clipboard"] == 230
    found = [entry["text"] for entry in store._read(["clipboard"], 300, query="note")]
    assert found == [f"note {number}" for number in range(239, 239 - len(found), -1)] and len(found) >= 229
