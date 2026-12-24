"""An idle app must not hold a hosted request open: it costs machine time until the platform cuts it off."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import httpx
import pytest
from mcp.server.mcpserver import MCPServer

from gateway.conversation_mcp import create_conversation_mcp
from gateway.public_plugin_mcp import create_public_mcp

VERSION = "2026-07-28"


async def _ask(server, method, params):
    app = server.streamable_http_app(stateless_http=True, json_response=True, host="127.0.0.1")
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": {**params, "_meta": {
        "io.modelcontextprotocol/protocolVersion": VERSION,
        "io.modelcontextprotocol/clientInfo": {"name": "test", "version": "1"},
        "io.modelcontextprotocol/clientCapabilities": {}}}}
    async with app.router.lifespan_context(app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000") as client:
        return await asyncio.wait_for(client.post("/mcp", json=body, headers={
            "accept": "application/json, text/event-stream", "mcp-protocol-version": VERSION, "mcp-method": method}), 5)


LISTEN = ("subscriptions/listen", {"notifications": {"toolsListChanged": True}})


def _served(server):
    return server._lowlevel_server.get_request_handler("subscriptions/listen") is not None


def test_no_hosted_connector_offers_to_hold_a_request_open(monkeypatch, tmp_path):
    for key, value in {
        "OWG_GATEWAY_DATABASE_URL": f"sqlite:///{tmp_path / 'gateway.db'}",
        "OWG_PLUGIN_OAUTH_ISSUER": "https://auth.example.com",
        "OWG_PLUGIN_RESOURCE_URL": "https://mcp.example.com/mcp",
        "OWG_PLUGIN_OAUTH_JWKS_URL": "https://auth.example.com/jwks",
        "OWG_PLUGIN_PROFILE_KEY": "test-profile-key",
    }.items():
        monkeypatch.setenv(key, value)
    settings = SimpleNamespace(issuer="https://login.example.com", mcp_oauth_scope="owg", enabled=True,
                               mcp_resource_url="https://owg.example.com/mcp")
    assert not _served(create_public_mcp())
    assert not _served(create_conversation_mcp(None, settings, None)[0])


def test_a_server_that_does_not_offer_it_answers_at_once_and_one_that_does_stays_open():
    reply = asyncio.run(_ask(MCPServer("hosted", subscriptions=False), *LISTEN))
    assert reply.json()["error"]["code"] == -32601  # method not found
    with pytest.raises(BaseException) as open_request:
        asyncio.run(_ask(MCPServer("listens"), *LISTEN))
    assert open_request.group_contains(TimeoutError) if isinstance(open_request.value, BaseExceptionGroup) else (
        isinstance(open_request.value, TimeoutError))
