"""One fixed read against the synthetic Gateway for the local routing trial."""
import asyncio
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def read_trace(connection: Path):
    config = json.loads(connection.read_text())
    url = urlsplit(config["url"])
    if url.scheme != "http" or url.hostname != "127.0.0.1" or url.path != "/mcp":
        raise ValueError("Expected disposable loopback Gateway")
    headers = {"Authorization": "Bearer " + config["tokens"]["populated"]}
    async with httpx2.AsyncClient(headers=headers, trust_env=False) as http:
        async with streamable_http_client(config["url"], http_client=http) as (read, write):
            async with ClientSession(read, write) as client:
                await client.initialize()
                result = await client.call_tool("get_workflow_trace", {
                    "since": "2026-10-09T10:00:00Z", "until": "2026-10-09T10:11:00Z",
                    "limit": 20,
                })
                if result.is_error:
                    raise RuntimeError("MCP read failed")
                rows = json.loads(result.content[0].text)["rows"]
    trace = [[r["observed_at"][11:19], r["window_title"], r["event_id"]] for r in rows]
    frozen = Path(__file__).parent / "results/local/trace.json"
    if trace != json.loads(frozen.read_text()):
        raise ValueError("Unexpected synthetic fixture")
    return trace


if __name__ == "__main__":
    print(json.dumps(asyncio.run(read_trace(Path(sys.argv[1])))))
