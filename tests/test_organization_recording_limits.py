"""What an organization lets its computers record. It can only take away, and the person always sees it."""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from collector import main as recorder
from collector import screen_capture
from connector import sync
from connector.policy import merge_policies
from connector.state import SyncState
from gateway.policy import DEFAULT_ORGANIZATION_POLICY, PRIVACY_FIRST, normalize_policy
from server import history_retention, history_routes, organization_limits, work_text_capture
from server import recording_level as level
from server import screen_capture_settings as screens
from shared import recording_limits as limits
from tests.gateway_identity_helpers import make_app
from tests.test_captured_content import item, store  # noqa: F401  (store is a fixture)
from tests.test_recording_level import config, pick  # noqa: F401  (config is a fixture)

STRICT = {key: PRIVACY_FIRST[key] for key in limits.OPEN}


@pytest.fixture()
def computer(config, monkeypatch, tmp_path):  # noqa: F811
    """An enrolled computer. Call it with the limits its organization set."""
    monkeypatch.setenv("WORKFLOW_OBSERVER_CONFIG", str(config))
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))
    config.write_text(json.dumps({"gateway": {"enabled": True, "url": "https://gw.test"}}))
    return lambda **chosen: limits.save(tmp_path, chosen)


def test_nothing_is_limited_until_an_organization_says_so(computer, tmp_path):
    assert limits.current() == limits.OPEN and not organization_limits.describe()["limited"]
    assert {key: DEFAULT_ORGANIZATION_POLICY[key] for key in limits.OPEN} == limits.OPEN
    computer()
    assert limits.current() == limits.OPEN
    assert pick("everything")["level"] == "everything"


def test_limits_stop_what_is_on_and_refuse_to_turn_it_on_again(computer, store):  # noqa: F811
    pick("everything")
    store.set_policy({"sound": {"enabled": True, "acknowledged": True}, "transcript": {"enabled": True, "acknowledged": True}})
    store.ingest(item())
    computer(**STRICT)
    now = level.current()
    assert now["level"] == "standard" and not any(now["parts"].values()) and not now["always_sound"]
    assert now["organization"]["limited"] and set(now["organization"]["blocked"]) >= {"screens", "sound", "transcript", "clipboard"}
    with pytest.raises(store.Declined):
        store.ingest(item(text="copied after the limit"))
    for wish in ("detailed", "everything"):
        with pytest.raises(store.Declined) as refused:
            pick(wish)
        assert refused.value.reason == "organization"
    for kind in store.KINDS:
        with pytest.raises(store.Declined):
            store.set_policy({kind: {"enabled": True, "acknowledged": True}})
    with pytest.raises(PermissionError):
        work_text_capture.set_policy({"capture_enabled": True})
    for change in ({"mode": "full", "acknowledge": screens.ACK_VERSION}, {"ocr_enabled": True}):
        with pytest.raises(PermissionError):
            screens.update(change)
    assert pick("standard")["level"] == "standard"


def test_lifting_a_limit_never_turns_recording_on_by_itself(computer, store, config):  # noqa: F811
    pick("everything")
    store.set_policy({"sound": {"enabled": True, "acknowledged": True}})
    store.ingest(item())
    computer(**STRICT)
    organization_limits.settle()
    assert store.counts()["clipboard"] == 1, "what was saved stays until its own time is up"
    computer()
    now = level.current()
    assert not any(now["parts"].values()) and not now["always_sound"]
    assert json.loads(config.read_text())["screen_capture_mode"] == "off"
    assert pick("everything")["level"] == "everything", "the person can choose it again"


def test_limits_are_written_down_right_away_and_a_failure_does_not_end_it(monkeypatch):
    calls = []

    def settle():
        calls.append("settled")
        raise OSError("busy")

    class Twice:
        def wait(self, seconds):
            assert seconds == 60
            return len(calls) == 2

    monkeypatch.setattr(history_routes, "settle_organization_limits", settle)
    monkeypatch.setattr(history_routes, "_retention_stop", Twice())
    history_routes._limits_loop()
    assert len(calls) == 2


def test_settling_changes_nothing_without_a_limit(computer, store, config):  # noqa: F811
    pick("everything")
    before = store._POLICY.read_text(), work_text_capture._POLICY.read_text(), config.read_text()
    organization_limits.settle()
    assert before == (store._POLICY.read_text(), work_text_capture._POLICY.read_text(), config.read_text())


def test_each_limit_takes_away_only_its_own_part(computer, store):  # noqa: F811
    computer(recording_max_level="detailed")
    assert pick("detailed")["level"] == "detailed"
    with pytest.raises(store.Declined):
        store.set_policy({"window_text": {"every_app": True}})
    store.set_policy({"sound": {"enabled": True, "acknowledged": True}})
    computer(recording_block_screens=True, recording_block_sound=True)
    now = pick("everything")
    assert now["level"] == "everything" and now["parts"]["clipboard"] and now["parts"]["every_app"]
    assert not now["parts"]["screens"] and not now["parts"]["screen_text"] and not now["always_sound"]


def test_the_recorder_itself_takes_no_picture(computer, monkeypatch):
    chosen = {"screen_capture_mode": "full"}
    assert screen_capture.full_mode(chosen)
    computer(recording_block_screens=True)
    assert not screen_capture.full_mode(chosen)
    monkeypatch.setattr(recorder, "_never_record_masks", lambda _cfg: pytest.fail("a picture was about to be taken"))
    monkeypatch.setattr(recorder, "foreground_capture_status", lambda: {})
    assert recorder.screenshot("event", {"screenshots_enabled": True}) is None, "also not the older single picture"


def test_text_and_pictures_are_kept_no_longer_than_allowed(computer, store, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(history_retention, "DATA_DIR", tmp_path)
    folder = tmp_path / "screenshots"
    folder.mkdir()
    for name, days in (("old", 3), ("new", 1)):
        (folder / f"{name}.jpg").write_bytes(b"x")
        when = time.time() - days * 86400
        os.utime(folder / f"{name}.jpg", (when, when))
    store.set_policy({"transcript": {"enabled": True, "acknowledged": True}})
    start = datetime.now(timezone.utc) - timedelta(days=3)
    store.ingest(item(kind="transcript", started_at=start.isoformat(), ended_at=start.isoformat()))
    computer(recording_max_days=2)
    assert store.get_policy()["transcript"]["retention_hours"] == 48 and work_text_capture.get_policy()["retention_days"] == 2
    with pytest.raises(store.Declined, match="at most 2 days"):
        store.set_policy({"transcript": {"retention_hours": 72}})
    assert store.set_policy({"transcript": {"retention_hours": 12}})["transcript"]["retention_hours"] == 12
    history_retention.cleanup_expired_history()
    assert store.counts()["transcript"] == 0
    assert [path.name for path in folder.iterdir()] == ["new.jpg"]


def test_limits_hold_offline_and_end_when_the_computer_leaves(computer, config):  # noqa: F811
    computer(**STRICT)
    assert limits.current() == STRICT
    config.write_text(json.dumps({"gateway": {"enabled": False}}))
    assert limits.current() == limits.OPEN


def test_what_cannot_be_read_counts_as_the_strictest(computer, tmp_path):
    (tmp_path / limits.FILE_NAME).write_text("{half")
    assert limits.current() == limits.STRICTEST
    computer(recording_max_level="a level from a later version", recording_max_days=99)
    assert limits.current() == {**limits.OPEN, "recording_max_level": "standard", "recording_max_days": 1}


def test_it_can_be_set_in_the_managed_settings_without_a_gateway(computer, config):  # noqa: F811
    config.write_text(json.dumps({"organization_recording_limits": {"recording_block_sound": True}}))
    assert limits.current() == {**limits.OPEN, "recording_block_sound": True}


def test_the_stricter_of_two_counts():
    merged = merge_policies({"recording_max_days": 5, "recording_block_sound": True},
                            {"recording_max_days": 10, "recording_max_level": "detailed"})
    assert {key: merged[key] for key in limits.OPEN} == {
        "recording_max_level": "detailed", "recording_block_screens": False, "recording_block_sound": True, "recording_max_days": 5}


@pytest.mark.parametrize("wrong", [{"recording_max_level": "all"}, {"recording_block_sound": "false"}, {"recording_max_days": 31},
                                   {"recording_max_days": True}, {"recording_max_days": -1}])
def test_the_gateway_refuses_a_wrong_limit(wrong):
    with pytest.raises(ValueError):
        normalize_policy(wrong)


def test_from_the_admin_to_the_computer(computer, store, tmp_path, monkeypatch, config):  # noqa: F811
    """A real Gateway, connector and local server: the limit arrives, counts, is shown, and ends with the membership."""
    app, _db = make_app(tmp_path / "gateway")
    admin = {"Authorization": "Bearer admin-" + "x" * 40}
    with TestClient(app) as gateway:
        found = gateway.get("/v1/admin/policy/acme", headers=admin).json()
        assert found["privacy_first"] == PRIVACY_FIRST
        reply = gateway.put("/v1/admin/policy/acme", headers=admin, json={"policy": {**found["policy"], **PRIVACY_FIRST}})
        assert reply.status_code == 200 and all(reply.json()["policy"][key] == value for key, value in PRIVACY_FIRST.items())
        link = gateway.post("/v1/admin/enrollment-links", headers=admin, json={"organization_id": "acme", "max_uses": 1}).json()
        invited = {"Authorization": "Bearer " + link["token"]}
        shown = gateway.get("/v1/devices/join-preview", headers=invited).json()["sharing"]["recording_limits"]
        assert shown == STRICT, "seen before joining"
        joined = gateway.post("/v1/devices/enroll", headers=invited,
                              json={"organization_id": "acme", "actor_id": "anna", "device_id": "laptop"}).json()

        class Client:
            def __init__(self, headers=None, **_kwargs):
                self.headers = headers

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return None

            def get(self, url, **_kwargs):
                reply = gateway.get(httpx.URL(url).path, headers=self.headers)
                return httpx.Response(reply.status_code, content=reply.content, request=httpx.Request("GET", url))

        monkeypatch.setenv("OWG_GATEWAY_DEVICE_TOKEN", joined["token"])
        monkeypatch.setattr(sync.httpx, "Client", Client)
        pick("everything")
        assert sync.run(config, once=True) == 0
        assert limits.current() == STRICT and level.current()["level"] == "standard"
        assert gateway.delete("/v1/admin/devices/acme/laptop", headers=admin).status_code == 200
        SyncState(tmp_path / "gateway_sync_state.db").set("policy_refreshed_at", "")
        assert sync.run(config, once=True) == 0
        assert limits.current() == limits.OPEN, "no longer a member"


def test_a_file_that_cannot_be_read_for_a_moment_changes_no_limit(computer, tmp_path, monkeypatch):
    """Otherwise the strictest limits would count, be written down, and delete text that may be kept."""
    computer(recording_max_level="detailed")
    before = limits.current()

    def refused(*_args, **_kwargs):
        raise PermissionError(13, "being used by another process")

    monkeypatch.setattr(type(tmp_path), "stat", refused)
    assert limits.current() == before != limits.OPEN
