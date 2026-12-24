"""The same test for agents that bring their own model: each agent gets one ticket for one job in one arm.

    python -m evals.job_handover.desk --office workshop --out DIR --owg-root CHECKOUT --model NAME

This serves the tickets on 127.0.0.1 and writes DIR/tickets.json (ticket, job, arm) and DIR/client/desk. Start one
fresh agent for each ticket, and tell it only to run ``desk TICKET``. That shows the same words, tools and limits as
``run.py``. The agent never sees the arm or the key. Check afterwards that it ran nothing but ``desk``.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import random
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from evals.local_value.run import DRIVE_TOOLS, MAX_RESULT_CHARS, MAX_TOOL_CALLS, ROOT, drive_call, tool_catalog

from .grade import OFFICES, parse_plan
from .run import ARMS, connected, from_server, planned, system_prompt

CLIENT = '''#!/usr/bin/env python3
import sys, urllib.request
ticket, rest = sys.argv[1], sys.argv[2:]
body = "\\n".join(rest + ([sys.stdin.read()] if rest and rest[-1] == "-" else []))
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
print(opener.open("http://127.0.0.1:%d/" + ticket, body.encode(), timeout=300).read().decode())
'''
HOW = """

How to work here:
- Call a tool:  desk {ticket} call TOOL_NAME 'JSON_ARGUMENTS'   (or give - as the arguments and pass the JSON on stdin)
- When you are done, give your line of JSON once:  desk {ticket} answer 'JSON'

Tools:
{tools}

The job you are given: {prompt}"""


async def serve(args: argparse.Namespace) -> None:
    office, root = OFFICES[args.office], args.owg_root.resolve()
    world = office.build()
    args.out.mkdir(parents=True)
    client = args.out / "client" / "desk"
    client.parent.mkdir()
    client.write_text(CLIENT % args.port, encoding="utf-8")
    client.chmod(0o755)
    names = random.SystemRandom().sample(range(10_000, 100_000), 200)
    tickets = {str(name): {"task": task, "arm": arm, "calls": [], "started": None, "done": False}
               for name, (task, arm) in zip(names, planned(office, args.arms.split(",")))}
    (args.out / "tickets.json").write_text(json.dumps(
        {name: [item["task"].id, item["arm"]] for name, item in tickets.items()}, indent=1), encoding="utf-8")
    commit = subprocess.run(["git", "rev-parse", "HEAD"],  # noqa: ASYNC221 - before anything else is running
                            cwd=root, capture_output=True, text=True, check=False).stdout.strip()
    (args.out / "manifest.json").write_text(json.dumps(
        {"model": args.model, "office": args.office, "runtime": args.runtime, "owg_commit": commit,
         "max_tool_calls": MAX_TOOL_CALLS, "max_result_chars": MAX_RESULT_CHARS}, indent=2) + "\n", encoding="utf-8")

    async with connected(world, root) as mcp:
        catalog = await tool_catalog(mcp)

        async def call(item: dict[str, Any], name: str, text: str) -> str:
            tools = {tool["function"]["name"] for tool in DRIVE_TOOLS} | set(ARMS[item["arm"]])
            if len(item["calls"]) >= MAX_TOOL_CALLS:
                return json.dumps({"error": "tool budget used"})
            try:
                arguments = json.loads(text or "{}")
            except ValueError:
                arguments = None
            ok = isinstance(arguments, dict) and name in tools
            if not ok:
                output = json.dumps({"error": "unknown tool or invalid arguments"})
            elif name in ARMS[item["arm"]]:
                result = await mcp.call_tool(name, arguments)
                output, ok = " ".join(getattr(part, "text", "") for part in result.content), not result.is_error
            else:
                output = drive_call(world, name, arguments)
            item["calls"].append({"tool": name, "arguments": arguments, "ok": ok, "result_chars": len(output),
                                  "truncated": len(output) > MAX_RESULT_CHARS})
            return output[:MAX_RESULT_CHARS] + (" [truncated]" if len(output) > MAX_RESULT_CHARS else "")

        async def answer(request: Request) -> PlainTextResponse:
            ticket = request.path_params["ticket"]
            item = tickets.get(ticket)
            if item is None:
                return PlainTextResponse("no such ticket")
            words = (await request.body()).decode().split("\n", 2)
            item["started"] = item["started"] or time.monotonic()
            if words[0] == "call" and len(words) > 1 and not item["done"]:
                return PlainTextResponse(await call(item, words[1], words[2].removeprefix("-\n") if len(words) > 2 else ""))
            if words[0] == "answer" and len(words) > 1 and not item["done"]:
                final = "\n".join(words[1:])
                plan = parse_plan(final)
                if plan is None:
                    return PlainTextResponse('not readable, expected {"steps": [...], "ask": [...]}')
                item["done"] = True
                with (args.out / "runs.jsonl").open("a", encoding="utf-8") as out:
                    out.write(json.dumps({
                        "task_id": item["task"].id, "kind": item["task"].kind, "arm": item["arm"], "plan": plan,
                        "completed": True, "error": None, "raw_final": final, "tool_calls": item["calls"],
                        "seconds": round(time.monotonic() - item["started"], 1), "prompt_tokens": 0,
                        "completion_tokens": 0, "ticket": ticket}, ensure_ascii=False) + "\n")
                return PlainTextResponse("Thank you, you are done.")
            if words[0]:
                return PlainTextResponse("already answered" if item["done"] else "use: desk TICKET [call NAME JSON | answer JSON]")
            tools = [tool["function"] for tool in DRIVE_TOOLS] + [catalog[name]["function"] for name in ARMS[item["arm"]]]
            return PlainTextResponse(system_prompt(office, item["task"], item["arm"], from_server(mcp, item["arm"]))
                                + HOW.format(ticket=ticket, prompt=item["task"].prompt,
                                             tools="\n".join(json.dumps(tool, ensure_ascii=False) for tool in tools)))

        app = Starlette(routes=[Route("/{ticket}", answer, methods=["POST"])])
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=args.port, log_level="warning"))
        serving = asyncio.create_task(server.serve())
        print("ready", len(tickets), flush=True)
        while not all(item["done"] for item in tickets.values()) and not serving.done():
            await asyncio.sleep(1)
        await asyncio.sleep(2)
        server.should_exit = True
        await serving


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--office", choices=sorted(OFFICES), required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--runtime", default="")
    parser.add_argument("--arms", default=",".join(ARMS))
    parser.add_argument("--owg-root", type=Path, default=ROOT)
    parser.add_argument("--port", type=int, default=8123)
    asyncio.run(serve(parser.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
