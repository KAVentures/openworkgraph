"""Per-PR test preservation inventory for consolidations (#1638). Read-only git; never changes a ref.

    python scripts/preservation_test_inventory.py --candidate <ref-or-sha> --base origin/main \
        --source 1573=<sha> --source 1574=<sha> [--json out.json]

For each source head, the test functions it *added or changed* relative to its merge-base with ``--base`` are
listed (``def test_*`` / ``async def test_*`` in files under ``tests/``, by file and name). Each is then looked up on
the candidate tree: ``same_file`` (same path), ``moved`` (same name in another test file) or ``missing``. Deleted
tests in the source are listed too, so intentional removals can be explained. A present name is not functional
equivalence: the assertions may differ. This only produces the mapping the human review in #1638 starts from.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from typing import Any

FORMAT = "openworkgraph.preservation-test-inventory.v1"
_DEF = re.compile(r"^\s*(?:async\s+)?def\s+(test_\w+)\s*\(", re.M)


def _git(*args: str, cwd: str | None = None) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True, cwd=cwd).stdout


def _tests_in(tree: str, path: str, cwd: str | None) -> set[str]:
    try:
        return set(_DEF.findall(_git("show", f"{tree}:{path}", cwd=cwd)))
    except subprocess.CalledProcessError:
        return set()


def _candidate_index(candidate: str, cwd: str | None) -> dict[str, set[str]]:
    index: dict[str, set[str]] = {}
    for path in _git("ls-tree", "-r", "--name-only", candidate, "--", "tests", cwd=cwd).split():
        if path.endswith(".py"):
            for name in _tests_in(candidate, path, cwd):
                index.setdefault(name, set()).add(path)
    return index


def source_inventory(source_sha: str, base: str, candidate: str, index: dict[str, set[str]],
                     cwd: str | None = None) -> dict[str, Any]:
    merge_base = _git("merge-base", base, source_sha, cwd=cwd).strip()
    if merge_base == _git("rev-parse", source_sha, cwd=cwd).strip():
        return {"source_sha": source_sha, "merge_base": merge_base, "source_already_in_base": True,
                "tests_in_changed_files": None, "counts": None, "missing": [], "moved": [], "removed_by_source": [],
                "note": "the source head is already contained in --base; pass the base it branched from instead"}
    changed = [line.split("\t") for line in _git("diff", "--name-status", "--no-renames", merge_base, source_sha,
                                                 "--", "tests", cwd=cwd).splitlines() if line]
    tests: list[dict[str, Any]] = []
    removed: list[dict[str, str]] = []
    for status, path in ((parts[0], parts[-1]) for parts in changed):
        if not path.endswith(".py"):
            continue
        before = _tests_in(merge_base, path, cwd)
        after = _tests_in(source_sha, path, cwd)
        # Every test in a touched file counts, not only new names: an existing test's body may have changed.
        for name in sorted(after):
            where = index.get(name, set())
            state = "same_file" if path in where else "moved" if where else "missing"
            tests.append({"file": path, "test": name, "on_candidate": state,
                          "candidate_files": sorted(where)[:5]})
        for name in sorted(before - after):
            removed.append({"file": path, "test": name})
    counts = {k: sum(1 for t in tests if t["on_candidate"] == k) for k in ("same_file", "moved", "missing")}
    return {"source_sha": source_sha, "merge_base": merge_base, "tests_in_changed_files": len(tests), "counts": counts,
            "missing": [t for t in tests if t["on_candidate"] == "missing"],
            "moved": [t for t in tests if t["on_candidate"] == "moved"], "removed_by_source": removed}


def inventory(candidate: str, base: str, sources: dict[str, str], cwd: str | None = None) -> dict[str, Any]:
    candidate_sha = _git("rev-parse", candidate, cwd=cwd).strip()
    index = _candidate_index(candidate_sha, cwd)
    per_source = {label: source_inventory(sha, base, candidate_sha, index, cwd) for label, sha in sorted(sources.items())}
    return {
        "format": FORMAT, "candidate": candidate, "candidate_sha": candidate_sha, "base": base,
        "sources": per_source,
        "sources_with_missing_tests": sorted(label for label, item in per_source.items() if item["missing"]),
        "present_name_is_not_functional_equivalence": True,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--base", default="origin/main")
    parser.add_argument("--source", action="append", required=True, help="LABEL=SHA (e.g. 1573=2f3c1a1...)")
    parser.add_argument("--json", dest="json_out")
    args = parser.parse_args(argv)
    sources = {}
    for item in args.source:
        label, sep, sha = item.partition("=")
        if not sep or not sha:
            parser.error("--source takes LABEL=SHA")
        sources[label] = sha
    result = inventory(args.candidate, args.base, sources)
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(result, indent=2) + "\n")
    for label, item in result["sources"].items():
        if item.get("source_already_in_base"):
            print(f"{label}: already contained in --base; nothing to compare (pass an older base)")
            continue
        print(f"{label}: {item['tests_in_changed_files']} tests; same file {item['counts']['same_file']}, moved {item['counts']['moved']}, "
              f"missing {item['counts']['missing']}, removed by source {len(item['removed_by_source'])}")
    return 1 if result["sources_with_missing_tests"] else 0


if __name__ == "__main__":
    sys.exit(main())
