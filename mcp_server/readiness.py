"""Check the installed OWG MCP launcher using an isolated, evidence-free client.

No MCP tools are invoked. The static index is read, and only the default tool
names are inspected. Real data access and local model tool calling are not
verified by this check.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
import sys
import tempfile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import AnyUrl

from server.module_usage import MCP_TOOLS

ROOT = Path(__file__).resolve().parents[1]


async def probe_stdio() -> dict:
    # Use temporary paths and deliberately unreachable API; no actual owner
    # credentials, history lease or live server are needed for static discovery.
    with tempfile.TemporaryDirectory(prefix="owg-mcp-probe-") as directory:
        scratch = Path(directory)
        params = StdioServerParameters(
            command=sys.executable,
            args=[str(ROOT / "mcp_server" / "launcher.py")],
            cwd=str(scratch),
            env={
                "PYTHONPATH": str(ROOT),
                "WORKFLOW_OBSERVER_DATA": str(scratch / "data"),
                "WORKFLOW_OBSERVER_AUTH_DIR": str(scratch / "auth"),
                "WORKFLOW_OBSERVER_CONFIG": str(scratch / "config.json"),
                "WORKFLOW_OBSERVER_API": "http://127.0.0.1:1",
                "OWG_EXPERIMENTAL_GOVERNANCE": "0",
                "OWG_OPEN_WORK_EXPERIMENTAL_TOOLS": "0",
                "OWG_PROCESS_INTELLIGENCE_TOOLS": "0",
                "OWG_MCP_CLIENT": "isolated-readiness-probe",
            },
        )
        async with asyncio.timeout(30):
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    listed = await session.list_tools()
                    names = {tool.name for tool in listed.tools}
                    if names != MCP_TOOLS or len(listed.tools) != len(names):
                        raise ValueError("unexpected default MCP inventory")
                    index = await session.read_resource(AnyUrl("openworkgraph://index"))
                    text = "\n".join(getattr(item, "text", "") for item in index.contents)
                    if "# OpenWorkGraph context index" not in text or "History is not authorization." not in text:
                        raise ValueError("unexpected static index")
    return {"format": "owg.mcp-stdio-readiness.v1", "status": "isolated_discovery_passed",
            "default_tools": len(names), "static_index_read": True, "tool_calls": 0,
            "live_evidence_access_verified": False, "local_model_tool_calling_verified": False,
            "execution_authorized": False}


def main() -> int:
    try:
        result = asyncio.run(probe_stdio())
    except Exception:
        print("Isolated OWG MCP discovery failed.", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
