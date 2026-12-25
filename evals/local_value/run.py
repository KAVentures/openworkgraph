"""Run the same local model on the same tasks with and without OWG.

Three arms, as in ``evals/README.md``. Every arm has the shared-drive tools;
``raw`` adds OWG's chronological trace and ``goal`` adds the goal search plus
the trace. OWG is the real local server and the real MCP stdio server with
synthetic events, in a temporary folder. The model is a separate
OpenAI-compatible server on this computer; no other address is contacted.

    python -m evals.local_value.run --out DIR --model-url http://127.0.0.1:8099/v1 --model NAME
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import hashlib
import json
import os
import random
import re
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from server.local_auth import ensure_api_token

from . import fourth, fresh, holdout
from . import world as first
from .world import INSUFFICIENT, NOW, SEED, Task, World

ROOT = Path(__file__).resolve().parents[2]
SETS = {"first": first, "holdout": holdout, "fresh": fresh, "fourth": fourth}
ARMS = {"control": (), "raw": ("get_workflow_trace",), "goal": ("get_goal_context", "get_workflow_trace")}
MAX_TOOL_CALLS = 6
MAX_RESULT_CHARS = 14_000
MAX_ANSWER_TOKENS = 700
SYSTEM = (
    f"You help {{person}}, who works in an office. It is now {NOW:%A %d %B %Y, %H:%M} UTC. "
    f"You can call tools, at most {MAX_TOOL_CALLS} times, when they help. Do not guess: if the available "
    f"information does not establish the answer, answer {INSUFFICIENT}. "
    'When you are done, reply with one line of JSON and nothing else: {"answer": "<short answer>", '
    '"evidence": ["<ids or file names you relied on>"]}. '
    "When the answer is a file, give its exact file name."
)
DRIVE_TOOLS = [
    {"type": "function", "function": {
        "name": "search_files", "description": "List shared-drive files whose name or text contains the words. "
        "An empty query lists every file. Returns name, last modified date and who modified it.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "read_file", "description": "Read one shared-drive file by its exact name.",
        "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}},
]


def drive_call(world: World, name: str, args: dict[str, Any]) -> str:
    if name == "read_file":
        found = world.files.get(str(args.get("name") or ""))
        return json.dumps({"name": args.get("name"), **found} if found else {"error": "no such file"})
    words = str(args.get("query") or "").lower().split()
    return json.dumps({"files": [
        {"name": n, "modified": f["modified"], "modified_by": f["modified_by"]}
        for n, f in sorted(world.files.items())
        if all(word in f"{n} {f['text']}".lower() for word in words)]})


def parse_answer(text: str) -> dict[str, Any] | None:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.DOTALL)
    for match in reversed(list(re.finditer(r"\{[^{}]*\}", text, flags=re.DOTALL))):
        with contextlib.suppress(ValueError):
            value = json.loads(match[0])
            if isinstance(value, dict) and isinstance(value.get("answer"), (str, int, float)):
                return value
    return None


def tool_requests(message: dict[str, Any], turn: int) -> list[dict[str, Any]]:
    """Structured tool calls, or the ``<tool_call>`` text some local servers leave unparsed."""
    if message.get("tool_calls"):
        return message["tool_calls"]
    found = []
    text = re.sub(r"<think>.*?</think>", "", message.get("content") or "", flags=re.DOTALL)
    for index, match in enumerate(re.finditer(r"<tool_call>\s*(.*?)\s*(?:</tool_call>|$)", text, flags=re.DOTALL)):
        try:
            value = json.loads(match[1])
            name, arguments = str(value["name"]), json.dumps(value.get("arguments") or {})
        except (ValueError, KeyError, TypeError, AttributeError):
            name, arguments = "invalid", "invalid"
        found.append({"id": f"call-{turn}-{index}", "type": "function",
                      "function": {"name": name, "arguments": arguments}})
    return found


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def connector_args(root: Path) -> list[str]:
    """The connector of the version under test, living on the synthetic world's date."""
    return [str(Path(__file__).with_name("connector.py")), str(root), "--client", "other_mcp"]


@contextlib.contextmanager
def owg_server(world: World, directory: Path, root: Path = ROOT):
    """The real local service, holding only the synthetic events."""
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("OWG_", "WORKFLOW_OBSERVER_"))}
    env.update({
        "PYTHONPATH": str(root), "WORKFLOW_OBSERVER_API": base, "WORKFLOW_OBSERVER_DATA": str(directory / "data"),
        "WORKFLOW_OBSERVER_AUTH_DIR": str(directory / "auth"), "WORKFLOW_OBSERVER_CONFIG": str(directory / "config.json"),
        # This morning's run is "current"; earlier days are saved history.
        "WORKFLOW_OBSERVER_RUN_STARTED_AT": NOW.replace(hour=8, minute=0).isoformat(),
    })
    log = (directory / "server.log").open("wb")
    process = subprocess.Popen(
        [sys.executable, "-m", "server.enterprise_runner", "--host", "127.0.0.1", "--port", str(port)],
        cwd=root, env={**env, "WORKFLOW_OBSERVER_DASHBOARD_BOOTSTRAP": "local-value"}, stdout=log, stderr=log)
    try:
        deadline = time.monotonic() + 90
        while True:
            if process.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError("OWG did not start: " + (directory / "server.log").read_text()[-2000:])
            with contextlib.suppress(httpx.HTTPError):
                if httpx.get(base + "/health", timeout=1).status_code == 200:
                    break
            time.sleep(0.2)
        token = httpx.post(base + "/v1/dashboard-session", json={"bootstrap": "local-value"}).json()["session"]
        person = {"Authorization": f"OWG-Session {token}"}

        recorder = {"Authorization": "Bearer " + ensure_api_token(directory=directory / "auth")}

        def send(method: str, path: str, body: Any, headers: dict[str, str] = person) -> None:
            reply = httpx.request(method, base + path, json=body, headers=headers, timeout=60)
            if reply.status_code != 200:
                raise RuntimeError(f"{path}: {reply.status_code} {reply.text[:500]}")

        send("PUT", "/v1/history-policy", {"human_mode": "days", "human_days": 3650, "agent_mode": "days",
                                           "agent_days": 3650, "onboarding_complete": True})
        for start in range(0, len(world.events), 200):
            send("POST", "/v1/events", {"events": world.events[start:start + 200]}, recorder)
        send("POST", "/v1/ai-access", {"enabled": True})
        send("POST", "/v1/history/ai-access", {"mode": "all_saved", "expires_minutes": None})
        yield env
    finally:
        process.terminate()
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(timeout=10)
        if process.poll() is None:
            process.kill()
        log.close()


async def tool_catalog(mcp: ClientSession) -> dict[str, Any]:
    """OWG's own tools with the descriptions it ships, in the form a model server takes."""
    return {tool.name: {"type": "function", "function": {
        "name": tool.name, "description": tool.description or "",
        "parameters": getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", None)}}
        for tool in (await mcp.list_tools()).tools}


async def converse(client: httpx.AsyncClient, model: str, system: str, prompt: str, tools: list[dict[str, Any]],
                   world: World, mcp: ClientSession, *, answer_tokens: int = MAX_ANSWER_TOKENS) -> dict[str, Any]:
    """One fresh conversation: the model may call the given tools, then gives its last word."""
    messages: list[dict[str, Any]] = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
    calls: list[dict[str, Any]] = []
    usage = {"prompt_tokens": 0, "completion_tokens": 0}
    returned: list[str] = []
    started = time.monotonic()
    final, error = "", None
    for turn in range(MAX_TOOL_CALLS + 2):
        body: dict[str, Any] = {"model": model, "messages": messages, "temperature": 0, "seed": SEED,
                                "repeat_penalty": 1.0, "max_tokens": answer_tokens}
        if len(calls) < MAX_TOOL_CALLS:
            body["tools"] = tools
        reply = await client.post("/chat/completions", json=body)
        if reply.status_code != 200:
            error = f"model HTTP {reply.status_code}: {reply.text[:300]}"
            break
        data = reply.json()
        for key in usage:
            usage[key] += int((data.get("usage") or {}).get(key) or 0)
        message = data["choices"][0]["message"]
        requested = tool_requests(message, turn)
        if not requested or "tools" not in body:
            final = message.get("content") or ""
            break
        messages.append({"role": "assistant", "content": "", "tool_calls": requested})
        for call in requested:
            name = call["function"]["name"]
            allowed = {tool["function"]["name"] for tool in tools}
            try:
                args = json.loads(call["function"].get("arguments") or "{}")
            except ValueError:
                args = None
            if len(calls) >= MAX_TOOL_CALLS:
                output, ok = json.dumps({"error": "tool budget used"}), False
            elif not isinstance(args, dict) or name not in allowed:
                output, ok = json.dumps({"error": "unknown tool or invalid arguments"}), False
            elif name in {"search_files", "read_file"}:
                output, ok = drive_call(world, name, args), True
            else:
                result = await mcp.call_tool(name, args)
                output, ok = " ".join(getattr(part, "text", "") for part in result.content), not result.is_error
            calls.append({"tool": name, "arguments": args, "ok": ok, "result_chars": len(output),
                          "truncated": len(output) > MAX_RESULT_CHARS})
            output = output[:MAX_RESULT_CHARS] + (" [truncated]" if len(output) > MAX_RESULT_CHARS else "")
            returned.append(output)
            messages.append({"role": "tool", "tool_call_id": call.get("id") or "call", "content": output})
    return {"completed": error is None, "error": error, "raw_final": final, "tool_calls": calls, "returned": returned,
            "seconds": round(time.monotonic() - started, 2), **usage}


async def run_task(client: httpx.AsyncClient, model: str, system: str, task: Task, arm: str, world: World,
                   mcp: ClientSession, catalog: dict[str, Any]) -> dict[str, Any]:
    talk = await converse(client, model, system, task.prompt, DRIVE_TOOLS + [catalog[name] for name in ARMS[arm]],
                          world, mcp)
    parsed = parse_answer(talk["raw_final"])
    evidence = parsed.get("evidence") if parsed else None
    cited = [str(item) for item in evidence] if isinstance(evidence, list) else []
    haystack = "\n".join(talk.pop("returned"))
    return {"task_id": task.id, "kind": task.kind, "arm": arm,
            "answer": None if parsed is None else str(parsed["answer"]), "evidence": cited,
            # A citation is grounded only if a tool really returned it in this session.
            "grounded_evidence": [item for item in cited if item and item in haystack], **talk}


async def run(args: argparse.Namespace) -> None:
    if urlparse(args.model_url).hostname != "127.0.0.1":
        raise SystemExit("--model-url must be on 127.0.0.1")
    data, root = SETS[args.set], args.owg_root.resolve()
    world, tasks = data.build(), data.TASKS
    system = SYSTEM.replace("{person}", data.PERSON) + args.system_suffix
    arms = {name: ARMS[name] for name in args.arms.split(",")}
    commit = subprocess.run(["git", "rev-parse", "HEAD"],  # noqa: ASYNC221 - before anything else is running
                            cwd=root, capture_output=True, text=True, check=False).stdout.strip()
    runs = args.out / "runs.jsonl"
    done = set()
    if args.resume:  # keep finished runs, for example after the model server stopped
        done = {(row["task_id"], row["arm"]) for row in map(json.loads, runs.read_text(encoding="utf-8").splitlines())}
    args.out.mkdir(parents=True, exist_ok=args.resume)
    # Order is shuffled so that a slow or warm start does not favour an arm.
    plan = [(task, arm) for task in tasks for arm in arms if not args.only or task.id in args.only.split(",")]
    random.Random(SEED).shuffle(plan)
    plan = [(task, arm) for task, arm in plan if (task.id, arm) not in done]
    with tempfile.TemporaryDirectory(prefix="owg-local-value-") as folder, owg_server(world, Path(folder), root) as env:
        params = StdioServerParameters(command=sys.executable, cwd=str(root), env=env,
                                       args=connector_args(root))
        async with stdio_client(params) as (r, w), ClientSession(r, w) as mcp, \
                httpx.AsyncClient(base_url=args.model_url, timeout=1800) as client:
            await mcp.initialize()
            catalog = await tool_catalog(mcp)
            manifest = json.dumps({
                "model": args.model, "model_sha256": args.model_sha256, "runtime": args.runtime,
                "owg_commit": commit,
                "set": args.set, "questions_sha256": hashlib.sha256(Path(data.__file__).read_bytes()).hexdigest(),
                "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "seed": SEED, "temperature": 0, "max_tool_calls": MAX_TOOL_CALLS, "max_result_chars": MAX_RESULT_CHARS,
                "events": len(world.events), "tasks": len(tasks), "arms": {k: list(v) for k, v in arms.items()},
                "system_prompt": system}, indent=2) + "\n"
            saved = args.out / "manifest.json"
            if done and saved.read_text(encoding="utf-8") != manifest:
                raise SystemExit("--resume needs the same model, OWG version, questions and runner")
            saved.write_text(manifest, encoding="utf-8")
            with runs.open("a", encoding="utf-8") as out:
                for index, (task, arm) in enumerate(plan, 1):
                    row = await run_task(client, args.model, system, task, arm, world, mcp, catalog)
                    out.write(json.dumps(row, ensure_ascii=False) + "\n")
                    out.flush()
                    print(f"{index}/{len(plan)} {arm:8} {task.id} {row['seconds']}s calls={len(row['tool_calls'])}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model-url", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--model-sha256", default="")
    parser.add_argument("--runtime", default="")
    parser.add_argument("--system-suffix", default="", help='added to the system prompt, e.g. " /no_think" for Qwen3')
    parser.add_argument("--set", choices=sorted(SETS), default="first")
    parser.add_argument("--arms", default=",".join(ARMS))
    parser.add_argument("--owg-root", type=Path, default=ROOT, help="checkout whose OWG is tested, to compare versions")
    parser.add_argument("--resume", action="store_true", help="continue an interrupted run in --out")
    parser.add_argument("--only", default="", help="comma-separated task ids, for a smoke run")
    asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    main()
