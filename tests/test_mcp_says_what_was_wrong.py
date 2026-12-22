"""A refused request must tell the AI app why; "Error executing tool" alone cannot be acted on."""
from __future__ import annotations

import httpx
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from mcp_server import secure_runtime as runtime


@pytest.fixture
def server(monkeypatch):
    answer = {}

    def handle(_request):
        if "raise" in answer:
            raise answer["raise"]
        return httpx.Response(answer["status"], json=answer["body"])
    client = httpx.Client
    monkeypatch.setattr(runtime.httpx, "Client",
                        lambda **kwargs: client(transport=httpx.MockTransport(handle), headers=kwargs.get("headers")))
    monkeypatch.setattr(runtime, "_headers", dict)
    return answer


def _read():
    return runtime.secure_get("/v1/x")


@pytest.mark.parametrize("call", [_read, lambda: runtime.secure_post("/v1/x", {})])
def test_the_services_reason_reaches_the_ai(server, call):
    server.update(status=409, body={"detail": "Revision changed;\n reload"})
    with pytest.raises(ToolError, match="^Revision changed; reload$") as caught:
        call()
    assert caught.value.response.status_code == 409


def test_field_errors_name_the_field(server):
    server.update(status=422, body={"detail": [{"loc": ["body", "workflow_id"], "msg": "String should match pattern"}]})
    with pytest.raises(ToolError, match="^workflow_id: String should match pattern$"):
        _read()


@pytest.mark.parametrize("status, body", [(500, {"detail": "secret path"}), (403, {"detail": "x"}), (404, ["x"]), (422, {})])
def test_other_failures_are_not_passed_on(server, status, body):
    server.update(status=status, body=body)
    with pytest.raises(httpx.HTTPStatusError):
        _read()


@pytest.mark.parametrize("call", [_read, lambda: runtime.secure_post("/v1/x", {})])
def test_a_closed_app_is_named_and_not_read_as_no_work(server, call):
    server["raise"] = httpx.ConnectError("refused")
    with pytest.raises(ToolError, match="open the OpenWorkGraph app") as caught:
        call()
    assert "nothing about their past work" in str(caught.value)
