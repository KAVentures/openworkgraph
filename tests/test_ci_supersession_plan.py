"""The supersession plan lists only runs whose exact source head is contained in the candidate (#1712)."""
from __future__ import annotations

import importlib.util
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location(
    "ci_sup", Path(__file__).resolve().parents[1] / "scripts" / "ci_supersession_plan.py")
sup = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(sup)

REPO = 7
CAND = {"ref": "integration/x", "sha": "cand"}


def _pr(sha, state="open", repo=REPO):
    return {"state": state, "head": {"sha": sha, "repo": {"id": repo}}}


def _run(rid, pr, sha, status="queued", event="pull_request", branch="feature"):
    return {"id": rid, "pull_requests": [{"number": pr}], "head_sha": sha, "status": status, "event": event,
            "head_branch": branch, "name": "ci"}


def _plan(sources, expected, runs, contained=("a", "b")):
    return sup.plan(candidate=CAND, default_branch="main", sources=sources, expected_heads=expected,
                    runs_by_pr=runs, is_ancestor=lambda base, head: base in contained, repository_id=REPO)


def test_only_contained_exact_heads_are_supersedable():
    result = _plan({1: _pr("a"), 2: _pr("z")}, {1: "a", 2: "z"},
                   {1: [_run(10, 1, "a"), _run(11, 1, "a", status="completed")], 2: [_run(20, 2, "z")]})
    assert [r["run_id"] for r in result["supersedable_runs"]] == [10]
    assert result["kept_runs"] == [{"run_id": 20, "pr": 2, "reason": "source head is not contained in the candidate"}]
    assert result["dry_run"] and not result["cancellation_performed"]


def test_moved_heads_closed_prs_and_odd_runs_fail_closed():
    result = _plan({1: _pr("a2"), 2: _pr("b", state="closed"), 3: _pr("a")}, {1: "a", 2: "b"},
                   {1: [_run(10, 1, "a2")], 2: [_run(20, 2, "b")], 3: [_run(30, 3, "a")]})
    reasons = {r["run_id"]: r["reason"] for r in result["kept_runs"]}
    assert reasons == {10: "source head moved since the candidate was built", 20: "source PR is not open",
                       30: "no expected head given for this source"}
    assert result["supersedable_runs"] == []


def test_runs_on_main_other_shas_or_shared_prs_are_kept():
    runs = [_run(10, 1, "a", branch="main"), _run(11, 1, "other"), _run(12, 1, "a", event="push"),
            {**_run(13, 1, "a"), "pull_requests": [{"number": 1}, {"number": 9}]}]
    result = _plan({1: _pr("a")}, {1: "a"}, {1: runs})
    assert result["supersedable_runs"] == [] and len(result["kept_runs"]) == 4
