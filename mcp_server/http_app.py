from __future__ import annotations

import os
from starlette.responses import JSONResponse
from server.local_auth import mcp_bearer_matches
from . import secure_runtime as _secure_runtime
from .agent_tools import register_agent_tools
from .automation_guidance import LEGACY_MCP_SERVER_INSTRUCTIONS, register_automation_guidance
from .history_guard import install_history_guard
from .legacy_context_index import register_legacy_context_index

install_history_guard(_secure_runtime)
mcp = _secure_runtime.mcp
register_agent_tools(mcp)
register_legacy_context_index(mcp)
register_automation_guidance(
    mcp,
    instructions=LEGACY_MCP_SERVER_INSTRUCTIONS,
    expose_capability_tool=False,
)
_inner = mcp.streamable_http_app()

class MCPBearerGuard:
    def __init__(self, app): self.app = app
    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http": await self.app(scope, receive, send); return
        headers={k.decode("latin1").lower():v.decode("latin1") for k,v in scope.get("headers",[])}
        if not mcp_bearer_matches(headers.get("authorization")):
            await JSONResponse({"detail":"OpenWorkGraph MCP authentication required"},status_code=401)(scope,receive,send); return
        if scope.get("method")=="GET" and scope.get("path")=="/openworkgraph-id":
            await JSONResponse({"server":"OpenWorkGraph","instance_nonce":os.getenv("WORKFLOW_OBSERVER_MCP_INSTANCE_NONCE","")})(scope,receive,send); return
        await self.app(scope,receive,send)

app=MCPBearerGuard(_inner)
