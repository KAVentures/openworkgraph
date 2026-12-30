"""Cloud stays off until the person links this computer, and the dashboard knows whose cloud it is."""
from __future__ import annotations

import json

import httpx
import pytest

from connector import service
from connector.control import status

ROOT_CONFIG = {"gateway": {"enabled": False, "url": ""}}


@pytest.fixture
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path / "live"))
    monkeypatch.setenv("WORKFLOW_OBSERVER_AUTH_DIR", str(tmp_path / "auth"))
    monkeypatch.delenv("OWG_GATEWAY_DEVICE_TOKEN", raising=False)
    (tmp_path / "live").mkdir()
    path = tmp_path / "config.json"
    path.write_text(json.dumps(ROOT_CONFIG), encoding="utf-8")
    return path


def enroll(config, monkeypatch, organization, actor):
    client = httpx.Client
    reply = {"organization_id": organization, "actor_id": actor, "token": "device-token"}
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=reply))
    monkeypatch.setattr(service.httpx, "Client", lambda **_: client(transport=transport))
    service.enroll_endpoint(config, gateway_url="https://gateway.example", organization_id="", enrollment_token="grant")
    return status(config)


def test_a_new_install_is_local_only(config):
    from server.enterprise_app import _sharing_destination

    config.write_text("{}", encoding="utf-8")
    value = status(config)
    assert value["mode"] == "local_only"
    assert not value["gateway_enabled"] and not value["enrolled"]
    assert _sharing_destination(value) == "none"


@pytest.mark.parametrize("organization, actor, destination", [
    ("oauth-sub:someone", "oauth-sub:someone", "owg_cloud"),
    ("acme", "someone@acme.example", "organization"),
])
def test_linking_remembers_whose_cloud_it_is(config, monkeypatch, organization, actor, destination):
    from server.enterprise_app import _sharing_destination

    value = enroll(config, monkeypatch, organization, actor)
    assert value["mode"] == "connected"
    assert _sharing_destination(value) == destination
    service.disconnect_endpoint(config, require_remote_revoke=False)
    assert _sharing_destination(status(config)) == "none"


def test_a_computer_linked_before_the_kind_was_remembered_goes_by_the_address():
    from server.chatgpt_link import GATEWAY
    from server.enterprise_app import _sharing_destination

    linked = {"gateway_enabled": True, "account_kind": None}
    assert _sharing_destination({**linked, "gateway_url": GATEWAY}) == "owg_cloud"
    assert _sharing_destination({**linked, "gateway_url": "https://gateway.acme.example"}) == "organization"
