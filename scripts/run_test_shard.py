"""Run one shard of a verified duration plan (#1712): ``python scripts/run_test_shard.py plan.json 2 [-- pytest args]``.

The plan must come from ``ci_test_duration_inventory.py`` and pass its own verification. Every test file in the
repository that the plan does not cover (``unmeasured_files`` or new since the plan) is added to shard 1, so no
test file is ever left out of a sharded run. The selected files are printed before pytest starts.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any


def shard_files(plan: dict[str, Any], shard: int, repo_tests: list[str]) -> list[str]:
    if plan.get("format") != "openworkgraph.ci-test-duration-inventory.v1":
        raise ValueError("not a duration inventory plan")
    if not (plan.get("verification") or {}).get("inventory_equal"):
        raise ValueError("plan did not pass inventory verification")
    shards = plan.get("shards") or []
    if not 1 <= shard <= len(shards):
        raise ValueError(f"shard must be 1..{len(shards)}")
    planned = {f for s in shards for f in s.get("files") or []}
    chosen = [f for f in shards[shard - 1]["files"] if f in set(repo_tests)]
    if shard == 1:
        chosen += sorted(set(repo_tests) - planned)
    return sorted(set(chosen))


def all_shards_cover(plan: dict[str, Any], repo_tests: list[str]) -> bool:
    covered = [f for i in range(1, len(plan["shards"]) + 1) for f in shard_files(plan, i, repo_tests)]
    return sorted(covered) == sorted(set(repo_tests)) and len(covered) == len(set(covered))


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    extra = args[args.index("--") + 1:] if "--" in args else []
    args = args[:args.index("--")] if "--" in args else args
    if len(args) != 2:
        print(__doc__)
        return 2
    plan = json.loads(Path(args[0]).read_text(encoding="utf-8"))
    repo_tests = sorted(p.as_posix() for p in Path("tests").rglob("test_*.py"))
    if not all_shards_cover(plan, repo_tests):
        raise SystemExit("shards do not cover every test file exactly once")
    files = shard_files(plan, int(args[1]), repo_tests)
    print(f"shard {args[1]}: {len(files)} files")
    if not files:
        return 0
    return subprocess.call([sys.executable, "-m", "pytest", "-q", *extra, *files])


if __name__ == "__main__":
    sys.exit(main())
