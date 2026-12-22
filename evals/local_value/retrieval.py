"""Does OWG's reply contain the right file at all? No model is used.

    python -m evals.local_value.retrieval [--set holdout] [--owg-root CHECKOUT]

For each question about past work this makes one call to goal search with the
question itself, and one to the trace for the day or week the question names,
with plain dates and again with exact times. It looks for the right file's name
in the part of the reply a model would get. Finding it does not mean a model
would pick it: other files are in the reply too.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from mcp_server.goal_period import named_period

from .run import MAX_RESULT_CHARS, ROOT, SETS, owg_server
from .world import TODAY


async def check(question_set: str, root: Path) -> dict[str, dict[str, bool]]:
    data, found = SETS[question_set], {}
    with tempfile.TemporaryDirectory() as folder, owg_server(data.build(), Path(folder), root) as env:
        server = StdioServerParameters(command=sys.executable, cwd=str(root), env=env, args=[
            str(root / "mcp_server/launcher.py"), "--client", "other_mcp"])
        async with stdio_client(server) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            for task in (t for t in data.TASKS if t.kind == "history"):
                calls = {"goal": ("get_goal_context", {"goal": task.prompt})}
                if period := named_period(task.prompt, TODAY.date()):
                    first, last = (day.isoformat() for day in period)
                    calls["plain_dates"] = ("get_workflow_trace", {"since": first, "until": last})
                    calls["exact_times"] = ("get_workflow_trace", {
                        "since": f"{first}T00:00:00Z", "until": f"{last}T23:59:59Z"})
                found[task.id] = {}
                for name, (tool, arguments) in calls.items():
                    reply = await session.call_tool(tool, arguments)
                    text = " ".join(getattr(part, "text", "") for part in reply.content)[:MAX_RESULT_CHARS]
                    found[task.id][name] = Path(task.answer).stem in text
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--set", choices=sorted(SETS), default="holdout")
    parser.add_argument("--owg-root", type=Path, default=ROOT)
    args = parser.parse_args()
    found = asyncio.run(check(args.set, args.owg_root.resolve()))
    totals = {name: [sum(row[name] for row in found.values() if name in row), sum(name in row for row in found.values())]
              for name in ("goal", "plain_dates", "exact_times")}
    print(json.dumps({"set": args.set, "right_file_in_reply": totals, "questions": found}, indent=2))


if __name__ == "__main__":
    main()
