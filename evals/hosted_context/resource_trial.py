"""Constrained synthetic experiment. Never use an existing work Gateway."""
import argparse
import asyncio
import json
from pathlib import Path
import random
import time
from urllib.parse import urlsplit

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from shared.ai_implementation_local_model import _post_completion, _usage

HERE = Path(__file__).parent / "results/resources"
DATA = json.loads((HERE / "tasks.json").read_text())
TOOLS = {"control": (), "raw": ("TRACE",), "goal": ("TRACE", "GOAL")}
FIXED = {"control": "SKIP", "raw": "TRACE", "goal": "GOAL"}
WINDOW = {"since": "2026-10-09T10:00:00Z", "until": "2026-10-09T10:11:00Z"}
MODEL = "owg-test"


ANSWER = 'root ::= "UNKNOWN" | [A-E] " " ("SOURCE" | "evt-" [a-z0-9-]+)'


def generate(prompt, budget, port, grammar=None):
    request = {"model": MODEL, "messages": [{"role": "user", "content": prompt}],
               "temperature": 0, "seed": 137, "max_tokens": budget, "stream": False,
               "cache_prompt": False}
    if grammar:
        request["grammar"] = grammar
    response, _, _ = _post_completion(json.dumps(request).encode(), port=port, timeout=90)
    choice, = response["choices"]
    if response["model"] != MODEL or choice["finish_reason"] not in {"length", "stop"}:
        raise ValueError("Unexpected local generation")
    return {"text": choice["message"]["content"].strip(), "finish": choice["finish_reason"],
            "usage": _usage(response)}


def project(payload, tool):
    rows = payload["rows" if tool == "TRACE" else "recent_raw_evidence"]
    frozen = json.loads((HERE.parent / "local/trace.json").read_text())
    refs = {item[1] for item in DATA["catalog"].values()}
    events = [[r["observed_at"][11:19], r["window_title"], r["event_id"], r.get("resource_ref")]
              for r in rows]
    if sorted(r[:3] for r in events) != sorted(frozen) or any(
            r[3] is not None and r[3] not in refs for r in events):
        raise ValueError("Unexpected synthetic evidence")
    anchors = [e["anchor_event_id"] for e in payload.get("examples", [])]
    if not set(anchors) <= {r[2] for r in events}:
        raise ValueError("Unknown anchor")
    return {"events": events, "anchors": anchors}


async def trial(client, arm, task, port, structured, fixed=False):
    key, question, _ = task
    start = time.monotonic()
    prompt = (f"UTC interval {WINDOW['since']} to {WINDOW['until']}.\n"
              f"Source catalog (letter: [name, resource reference]): {json.dumps(DATA['catalog'])}\n"
              f"Question: {question}\n")
    descriptions = {"TRACE": "read chronological evidence", "GOAL": "find goal matches and recent evidence"}
    menu = [f"{name}: {descriptions[name]}" for name in TOOLS[arm]]
    routing = "root ::= " + " | ".join(json.dumps(t) for t in ("SKIP", *TOOLS[arm]))
    if fixed:
        decision = {"text": FIXED[arm], "assigned": True}
    else:
        decision = await asyncio.to_thread(
            generate, prompt + "Available tools: " + (", ".join(menu) or "none")
            + ". Respond only with one available tool name or SKIP.", 8, port, routing if structured else None)
    action = decision["text"]
    trace = {}
    if action in TOOLS[arm]:
        tool, args = (("get_workflow_trace", {"limit": 20}) if action == "TRACE"
                      else ("get_goal_context", {"goal": question, "max_examples": 1}))
        result = await client.call_tool(tool, {**WINDOW, **args})
        if result.is_error:
            raise RuntimeError("MCP read failed")
        trace = project(json.loads(result.content[0].text), action)
    answer = await asyncio.to_thread(generate, prompt +
        "Evidence [UTC time, title, event ID, resource reference]. Anchors are hints only.\n" +
        json.dumps(trace) + "\nReturn only the matching catalog letter and event ID separated by a space. "
        "For a catalog-only question return the letter followed by SOURCE. "
        "If missing or ambiguous return only UNKNOWN.", 32, port, ANSWER if structured or fixed else None)
    return {"arm": arm, "task": key, "decision": decision, "answer": answer,
            "ids": [r[2] for r in trace.get("events", [])], "anchors": trace.get("anchors", []),
            "ms": round((time.monotonic() - start) * 1000), "usd": None}


async def run(connection, port, out, structured, fixed=False):
    config = json.loads(connection.read_text())
    url = urlsplit(config["url"])
    if url.scheme != "http" or url.hostname != "127.0.0.1" or url.path != "/mcp":
        raise ValueError("Requires disposable loopback Gateway")
    jobs = [(arm, task) for task in DATA["tasks"] for arm in TOOLS]
    random.Random(137).shuffle(jobs)
    headers = {"Authorization": "Bearer " + config["tokens"]["populated"]}
    async with httpx2.AsyncClient(headers=headers, trust_env=False) as http:
        async with streamable_http_client(config["url"], http_client=http) as (read, write):
            async with ClientSession(read, write) as client:
                await client.initialize()
                with out.open("x") as f:
                    for arm, task in jobs:
                        row = await trial(client, arm, task, port, structured, fixed)
                        print(json.dumps(row), file=f, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("connection", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--port", type=int, default=19385)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--structured", action="store_true")
    mode.add_argument("--fixed", action="store_true")
    args = parser.parse_args()
    asyncio.run(run(args.connection, args.port, args.output, args.structured, args.fixed))
