"""Run the native pytest suite in isolated shards, then prove nothing was left out (#1712).

    python -m scripts.ci_native_shards run --shard 2 --shards 6 [--record DIR]
    python -m scripts.ci_native_shards verify --shards 6 --records DIR
    python -m scripts.ci_native_shards durations report.xml [more.xml ...]

``run`` gives whole test files to each shard, longest first onto the lightest shard, using the measured seconds in
``tests/ci_test_durations.json``. A file with no measurement counts as a median file, so new tests need no
bookkeeping. Every shard computes the same plan from the same tree. One shard is one ordinary serial pytest run that
imports the complete suite first, as an unsharded run does, and then runs only its own files.

``verify`` is the merge gate. Shard 1 also records what an unsharded pytest would collect. The gate fails unless
every shard passed on the same commit with a clean checkout and no repository database, and the shards together ran
each collected test exactly once.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from statistics import mean, median

from scripts.ci_queue_inventory import read_json
from scripts.ci_test_duration_inventory import plan_shards, read_reports
from scripts.ci_test_inventory_plugin import MAX_ID
from scripts.ci_test_sharding import inventory, outcome

ROOT = Path(__file__).resolve().parents[1]
DURATIONS = "tests/ci_test_durations.json"


def plan(root: Path, shards: int) -> list[list[str]]:
    """Every test file under tests/, split into ``shards`` lists."""
    names = sorted({p.relative_to(root).as_posix() for pattern in ("test_*.py", "*_test.py")
                    for p in (root / "tests").rglob(pattern)})
    if not 1 <= shards <= len(names):
        raise ValueError(f"cannot split {len(names)} test files into {shards} shards")
    measured = json.loads((root / DURATIONS).read_text(encoding="utf-8"))
    typical = median(measured.values()) if measured else 1.0
    files = {name: {"seconds": measured.get(name, typical), "tests": ()} for name in names}
    return [bucket["files"] for bucket in plan_shards(files, shards)]


def record_args(path: Path, scope: str) -> list[str]:
    commit = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    return ["-p", "scripts.ci_test_inventory_plugin", "--owg-ci-record", str(path),
            "--owg-ci-commit", commit, "--owg-ci-scope", scope]


def run(shard: int, shards: int, record: Path | None, extra: list[str]) -> int:
    planned = plan(ROOT, shards)
    if not 1 <= shard <= shards:
        raise ValueError(f"shard must be 1..{shards}")
    files = planned[shard - 1]
    print(f"shard {shard}/{shards}: {len(files)} of {sum(map(len, planned))} test files", flush=True)
    pytest = [sys.executable, "-m", "pytest", "-q"]
    with tempfile.TemporaryDirectory() as scratch:
        # Every shard imports the complete suite and then runs only its own files; the plugin says why.
        listing = Path(scratch) / "files.txt"
        listing.write_text("\n".join(files), encoding="utf-8")
        command = [*pytest, "-p", "scripts.ci_native_shard_plugin", f"--owg-native-shard-files={listing}", *extra]
        if record:
            record.mkdir(parents=True, exist_ok=True)
            if shard == 1:
                collected = subprocess.run([*pytest, "--collect-only", *record_args(record / "collection.json", "collection")],
                                           cwd=ROOT, stdout=subprocess.DEVNULL, check=False).returncode
                if collected:
                    print("The complete suite could not be collected", file=sys.stderr)
                    return collected
                _load(record / "collection.json", "collection")  # refuse an unusable list now, not after every shard
            command[4:4] = record_args(record / f"shard-{shard}.json", f"shard-{shard}")
        return subprocess.run(command, cwd=ROOT, check=False).returncode


def _load(path: Path, mode: str) -> tuple[dict, dict]:
    if not path.is_file():
        raise ValueError(f"{path.name} is missing: that shard did not finish successfully")
    value = read_json(path)
    if value.get("invalid_metadata"):
        raise ValueError(f"{path.name}: a test name is longer than {MAX_ID} characters or a result is malformed")
    return value, inventory(value, value.get("inventory_sha256"), mode)


def verify(records: Path, shards: int) -> dict:
    collection, expected = _load(records / "collection.json", "collection")
    ran: Counter[str] = Counter()
    outcomes: Counter[str] = Counter()
    walls = []
    for shard in range(1, shards + 1):
        report, tests = _load(records / f"shard-{shard}.json", "execution")
        if report["commit_sha"] != collection["commit_sha"]:
            raise ValueError(f"shard {shard} tested another commit")
        results = Counter(outcome(phases) for phases in tests.values())
        if report["exit_status"] or results["failed"] or results["incomplete"]:
            raise ValueError(f"shard {shard} did not pass: {dict(results)}")
        ran.update(tests.keys())
        outcomes.update(results)
        walls.append(report["wall_ms"] / 1000)
    problems = {"never ran": set(expected) - set(ran), "not in the complete collection": set(ran) - set(expected),
                "ran more than once": {name for name, count in ran.items() if count > 1}}
    for problem, names in problems.items():
        if names:
            raise ValueError(f"{len(names)} tests {problem}, for example {sorted(names)[:3]}")
    return {"commit": collection["commit_sha"], "tests": len(expected), "outcomes": dict(outcomes),
            "longest_shard_seconds": round(max(walls)), "total_shard_seconds": round(sum(walls))}


def durations(reports: list[str]) -> dict[str, float]:
    """Mean seconds per test file over the reports that measured it."""
    seen: dict[str, list[float]] = {}
    for report in reports:
        for name, entry in read_reports([report]).items():
            seen.setdefault(name, []).append(entry["seconds"])
    return {name: round(mean(values), 1) for name, values in sorted(seen.items()) if (ROOT / name).is_file()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    runner = commands.add_parser("run")
    runner.add_argument("--shard", type=int, required=True)
    runner.add_argument("--shards", type=int, required=True)
    runner.add_argument("--record", type=Path)
    runner.add_argument("pytest_args", nargs="*", help="after --")
    gate = commands.add_parser("verify")
    gate.add_argument("--shards", type=int, required=True)
    gate.add_argument("--records", type=Path, required=True)
    commands.add_parser("durations").add_argument("reports", nargs="+")
    args = parser.parse_args(argv)
    try:
        if args.command == "run":
            return run(args.shard, args.shards, args.record, args.pytest_args)
        if args.command == "durations":
            text = json.dumps(durations(args.reports), indent=0) + "\n"
            (ROOT / DURATIONS).write_text(text, encoding="utf-8", newline="\n")
            return 0
        result = json.dumps(verify(args.records, args.shards), indent=2)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
        print(f"Sharded suite refused: {exc}", file=sys.stderr)
        return 1
    print(result)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as stream:
            stream.write(f"```json\n{result}\n```\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
