"""Measured test-duration inventory and a deterministic file-sharding plan from pytest JUnit XML (#1712).

    python scripts/ci_test_duration_inventory.py report.xml [more.xml ...] --shards 4 [--json out.json]

Reads one or more ``pytest --junitxml`` reports (for example downloaded CI artifacts), sums measured time per test
file, and assigns whole files to shards longest-first onto the lightest shard (ties broken by file name, so the plan
is deterministic). The plan is verified before it is printed: every test ID appears in exactly one shard, none is
missing or duplicated, and the shard test count equals the inventory. Nothing is run or skipped; this only
measures and plans. Files never seen in a report are listed as ``unmeasured`` rather than guessed.
"""
from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from typing import Any

FORMAT = "openworkgraph.ci-test-duration-inventory.v1"


def _file_of(case: ET.Element) -> str:
    file = case.get("file")
    if file:
        return file.replace("\\", "/")
    classname = case.get("classname") or ""
    parts = classname.split(".")
    # pytest classname is "tests.test_mod" or "tests.test_mod.TestClass".
    module = [p for p in parts if not p[:1].isupper()]
    return "/".join(module) + ".py" if module else classname


def read_reports(paths: list[str]) -> dict[str, dict[str, Any]]:
    files: dict[str, dict[str, Any]] = defaultdict(lambda: {"seconds": 0.0, "tests": set(), "outcomes": defaultdict(int)})
    for path in paths:
        root = ET.parse(path).getroot()
        for case in root.iter("testcase"):
            file = _file_of(case)
            test_id = f"{file}::{case.get('classname', '')}::{case.get('name', '')}"
            entry = files[file]
            try:
                entry["seconds"] += max(float(case.get("time") or 0.0), 0.0)
            except ValueError:
                pass
            entry["tests"].add(test_id)
            outcome = ("skipped" if case.find("skipped") is not None else
                       "failed" if case.find("failure") is not None or case.find("error") is not None else "passed")
            entry["outcomes"][outcome] += 1
    return files


def plan_shards(files: dict[str, dict[str, Any]], shards: int) -> list[dict[str, Any]]:
    if shards < 1:
        raise ValueError("shards must be at least 1")
    buckets = [{"shard": i + 1, "seconds": 0.0, "files": [], "tests": 0} for i in range(shards)]
    for name, entry in sorted(files.items(), key=lambda item: (-item[1]["seconds"], item[0])):
        target = min(buckets, key=lambda b: (b["seconds"], b["shard"]))
        target["files"].append(name)
        target["seconds"] += entry["seconds"]
        target["tests"] += len(entry["tests"])
    for bucket in buckets:
        bucket["files"].sort()
        bucket["seconds"] = round(bucket["seconds"], 3)
    return buckets


def verify(files: dict[str, dict[str, Any]], buckets: list[dict[str, Any]]) -> dict[str, Any]:
    inventory = {test for entry in files.values() for test in entry["tests"]}
    assigned: list[str] = [test for bucket in buckets for name in bucket["files"] for test in files[name]["tests"]]
    duplicates = len(assigned) - len(set(assigned))
    missing = inventory - set(assigned)
    return {"inventory_tests": len(inventory), "assigned_tests": len(assigned), "duplicate_test_ids": duplicates,
            "missing_test_ids": len(missing), "inventory_equal": not missing and not duplicates
            and len(assigned) == len(inventory)}


def inventory(paths: list[str], shards: int, repo_tests: list[str] | None = None) -> dict[str, Any]:
    files = read_reports(paths)
    buckets = plan_shards(files, shards)
    check = verify(files, buckets)
    if not check["inventory_equal"]:
        raise SystemExit(f"shard plan does not preserve the test inventory: {check}")
    total = sum(entry["seconds"] for entry in files.values())
    longest = max((b["seconds"] for b in buckets), default=0.0)
    unmeasured = sorted(set(repo_tests or ()) - set(files))
    return {
        "format": FORMAT,
        "reports": len(paths),
        "files": len(files),
        "total_seconds": round(total, 3),
        "slowest_files": [{"file": name, "seconds": round(entry["seconds"], 3), "tests": len(entry["tests"]),
                           "outcomes": dict(entry["outcomes"])}
                          for name, entry in sorted(files.items(), key=lambda i: (-i[1]["seconds"], i[0]))[:25]],
        "shards": buckets,
        "longest_shard_seconds": round(longest, 3),
        "ideal_shard_seconds": round(total / shards, 3) if shards else None,
        "verification": check,
        "unmeasured_files": unmeasured,
        "measured_not_estimated": True,
        "speedup_claimed": False,
        "note": "Plan only. Shard wall time excludes setup and queueing; measure real runs before claiming a speed-up.",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("reports", nargs="+", help="pytest --junitxml report files")
    parser.add_argument("--shards", type=int, default=4)
    parser.add_argument("--tests-dir", default=None, help="list test files here that no report measured")
    parser.add_argument("--json", dest="json_out", default=None)
    args = parser.parse_args(argv)
    repo_tests = (sorted(p.as_posix() for p in Path(args.tests_dir).rglob("test_*.py")) if args.tests_dir else None)
    result = inventory(args.reports, args.shards, repo_tests)
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"{result['files']} files, {result['total_seconds']}s measured; {args.shards} shards, longest "
          f"{result['longest_shard_seconds']}s (ideal {result['ideal_shard_seconds']}s); "
          f"inventory_equal={result['verification']['inventory_equal']}; unmeasured files: {len(result['unmeasured_files'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
