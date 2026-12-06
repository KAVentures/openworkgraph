"""Failure isolation and single-candidate checks for integration batches (#1712). Planning only.

    python scripts/ci_batch_isolation.py split --sources 1701 1702 1703 1704 [--groups 1701,1702 1703]
    python scripts/ci_batch_isolation.py lanes --candidates integration/a-1:a integration/a-2:a integration/b-1:b

``split``: when a batch fails, propose the next two sub-batches to validate. Sources that must travel together
(``--groups``, e.g. stacked PRs) are never separated; groups are halved by count, order kept, so the plan is
deterministic. A single remaining group is reported as isolated. Nothing is built or run.

``lanes``: report lanes that have more than one selected candidate at once, which the operating rules forbid.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from typing import Any

FORMAT = "openworkgraph.ci-batch-isolation.v1"


def _grouped(sources: list[int], groups: list[list[int]]) -> list[list[int]]:
    if len(set(sources)) != len(sources):
        raise ValueError("a source appears twice")
    placed: dict[int, int] = {}
    for index, group in enumerate(groups):
        for source in group:
            if source not in sources:
                raise ValueError(f"group member {source} is not a batch source")
            if source in placed:
                raise ValueError(f"source {source} is in two groups")
            placed[source] = index
    units: list[list[int]] = []
    seen_groups: set[int] = set()
    for source in sources:
        if source in placed:
            index = placed[source]
            if index not in seen_groups:
                seen_groups.add(index)
                units.append([s for s in sources if placed.get(s) == index])
        else:
            units.append([source])
    return units


def split(sources: list[int], groups: list[list[int]] | None = None) -> dict[str, Any]:
    units = _grouped(sources, groups or [])
    if not units:
        raise ValueError("no sources")
    if len(units) == 1:
        return {"format": FORMAT, "isolated": units[0], "next_batches": [], "units": units,
                "note": "one indivisible unit left: investigate this source group directly"}
    middle = (len(units) + 1) // 2
    first = [s for unit in units[:middle] for s in unit]
    second = [s for unit in units[middle:] for s in unit]
    return {"format": FORMAT, "isolated": None, "next_batches": [first, second], "units": units,
            "note": ("validate each half on its own exact tree; a half that passes is cleared, a failing half is "
                     "split again. Both failing means at least two independent regressions or an interaction.")}


def lanes(candidates: list[tuple[str, str]]) -> dict[str, Any]:
    by_lane: dict[str, list[str]] = defaultdict(list)
    for ref, lane in candidates:
        by_lane[lane].append(ref)
    duplicates = {lane: sorted(refs) for lane, refs in sorted(by_lane.items()) if len(refs) > 1}
    return {"format": FORMAT, "lanes": {lane: sorted(refs) for lane, refs in sorted(by_lane.items())},
            "lanes_with_more_than_one_candidate": duplicates, "ok": not duplicates}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    s = sub.add_parser("split")
    s.add_argument("--sources", type=int, nargs="+", required=True)
    s.add_argument("--groups", nargs="*", default=[], help="comma-separated sources that must stay together")
    l = sub.add_parser("lanes")
    l.add_argument("--candidates", nargs="+", required=True, help="ref:lane")
    args = parser.parse_args(argv)
    if args.command == "split":
        result = split(args.sources, [[int(x) for x in g.split(",") if x] for g in args.groups])
    else:
        pairs = []
        for item in args.candidates:
            ref, sep, lane = item.rpartition(":")
            if not sep or not ref or not lane:
                parser.error("candidates are ref:lane")
            pairs.append((ref, lane))
        result = lanes(pairs)
    print(json.dumps(result, indent=2))
    return 0 if result.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())
