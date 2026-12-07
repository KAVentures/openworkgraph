"""Dry-run plan: which active CI runs a selected integration candidate supersedes (#1712). Never cancels.

    python scripts/ci_supersession_plan.py --candidate-ref integration/x --sources 1701 1702 [--json out.json]

A source PR's active runs are listed as supersedable only when every check passes:
- the source PR is open, same-repository, and its head SHA right now equals the head the candidate was built from
  (``--expected-head PR=SHA``, required for every source, so a moved head fails closed);
- that exact source head is an ancestor of the candidate head (its whole delta is contained);
- the run is active (queued/in progress), a ``pull_request`` run, attached to exactly that PR, on that exact SHA;
- the run is not on the default branch, not on the candidate itself, and not for any PR outside ``--sources``.
Everything else is listed under ``kept`` with the reason. The output is a plan for a human to approve; cancellation
is a separate, explicitly approved step (GitHub API cancellation is not performed here).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from typing import Any, Callable

FORMAT = "openworkgraph.ci-supersession-plan.v1"
ACTIVE = {"queued", "in_progress", "waiting", "requested", "pending"}


def plan(*, candidate: dict[str, Any], default_branch: str, sources: dict[int, dict[str, Any]],
         expected_heads: dict[int, str], runs_by_pr: dict[int, list[dict[str, Any]]],
         is_ancestor: Callable[[str, str], bool], repository_id: int) -> dict[str, Any]:
    supersedable: list[dict[str, Any]] = []
    kept: list[dict[str, Any]] = []
    eligible_sources: list[int] = []
    for number in sorted(sources):
        pr = sources[number]
        head = (pr.get("head") or {}).get("sha")
        reason = None
        if number not in expected_heads:
            reason = "no expected head given for this source"
        elif pr.get("state") != "open":
            reason = "source PR is not open"
        elif ((pr.get("head") or {}).get("repo") or {}).get("id") != repository_id:
            reason = "source head is not in this repository"
        elif head != expected_heads[number]:
            reason = "source head moved since the candidate was built"
        elif head == candidate["sha"]:
            reason = "source head is the candidate itself"
        elif not is_ancestor(head, candidate["sha"]):
            reason = "source head is not contained in the candidate"
        if reason:
            for run in runs_by_pr.get(number, []):
                if run.get("status") in ACTIVE:
                    kept.append({"run_id": run.get("id"), "pr": number, "reason": reason})
            continue
        eligible_sources.append(number)
        for run in runs_by_pr.get(number, []):
            attached = [p.get("number") for p in run.get("pull_requests") or []]
            why = (None if run.get("status") in ACTIVE else "run is not active")
            why = why or (None if run.get("event") == "pull_request" else "not a pull_request run")
            why = why or (None if attached == [number] else "run is not attached to exactly this PR")
            why = why or (None if run.get("head_sha") == head else "run is on another SHA")
            why = why or (None if run.get("head_branch") not in (default_branch, candidate["ref"])
                          else "run is on the default branch or the candidate")
            if why and why != "run is not active":
                kept.append({"run_id": run.get("id"), "pr": number, "reason": why})
            elif not why:
                supersedable.append({"run_id": run.get("id"), "pr": number, "workflow": run.get("name"),
                                     "head_sha": head, "status": run.get("status")})
    return {
        "format": FORMAT,
        "candidate": candidate,
        "sources_checked": sorted(sources),
        "sources_contained_at_expected_head": eligible_sources,
        "supersedable_runs": supersedable,
        "kept_runs": kept,
        "dry_run": True,
        "cancellation_performed": False,
        "recheck_immediately_before_any_cancellation": True,
    }


def _gh(path: str) -> Any:
    out = subprocess.run(["gh", "api", path], check=True, capture_output=True, text=True).stdout
    return json.loads(out)


def _is_ancestor(repo: str) -> Callable[[str, str], bool]:
    def check(base: str, head: str) -> bool:
        compare = _gh(f"repos/{repo}/compare/{base}...{head}")
        return compare.get("status") in ("ahead", "identical") and compare.get("behind_by") == 0
    return check


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--repo", default="kaventures/openworkgraph")
    parser.add_argument("--candidate-ref", required=True)
    parser.add_argument("--sources", type=int, nargs="+", required=True)
    parser.add_argument("--expected-head", action="append", default=[], help="PR=SHA the candidate was built from")
    parser.add_argument("--json", dest="json_out")
    args = parser.parse_args(argv)
    expected = {}
    for item in args.expected_head:
        number, _, sha = item.partition("=")
        expected[int(number)] = sha
    info = _gh(f"repos/{args.repo}")
    branch = _gh(f"repos/{args.repo}/branches/{args.candidate_ref}")
    candidate = {"ref": args.candidate_ref, "sha": branch["commit"]["sha"]}
    sources = {n: _gh(f"repos/{args.repo}/pulls/{n}") for n in args.sources}
    runs = {n: _gh(f"repos/{args.repo}/actions/runs?head_sha={sources[n]['head']['sha']}&per_page=100")
            .get("workflow_runs", []) for n in args.sources}
    result = plan(candidate=candidate, default_branch=info["default_branch"], sources=sources,
                  expected_heads=expected, runs_by_pr=runs, is_ancestor=_is_ancestor(args.repo),
                  repository_id=info["id"])
    text = json.dumps(result, indent=2)
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            handle.write(text + "\n")
    print(f"supersedable runs: {len(result['supersedable_runs'])}; kept: {len(result['kept_runs'])}; "
          f"sources contained: {result['sources_contained_at_expected_head']}; dry run, nothing cancelled")
    return 0


if __name__ == "__main__":
    sys.exit(main())
