import json

import pytest

from evals.hosted_context.resource_score import score
from evals.hosted_context.resource_trial import HERE, project


@pytest.mark.parametrize("run,calls", [("free", [0, 2, 0]), ("structured", [0, 6, 6])])
def test_complete_resource_matrix_and_tool_evidence(run, calls):
    rows = [json.loads(line) for line in (HERE / f"{run}.jsonl").read_text().splitlines()]
    result = score(rows)
    assert [item["calls"]["TRACE"] for item in result.values()] == calls
    assert all(item["exact"] == 1 and not item["citations"] for item in result.values())
    with pytest.raises(ValueError, match="exactly one"):
        score(rows[:-1] + [rows[0]])
    rows[0]["ids"] = ["unsupported"]
    with pytest.raises(ValueError, match="evidence"):
        score(rows)


def test_goal_projection_preserves_raw_rows_and_rejects_unexpected_evidence():
    trace = json.loads((HERE.parent / "local/trace.json").read_text())
    rows = [dict(observed_at=f"2026-10-09T{stamp}Z", event_id=event, window_title=title)
            for stamp, title, event in trace]
    payload = {"recent_raw_evidence": rows, "examples": [{"anchor_event_id": trace[0][2]}]}
    assert len(project(payload, "GOAL")["events"]) == len(rows)
    rows[0]["window_title"] = "unexpected"
    with pytest.raises(ValueError, match="synthetic"):
        project(payload, "GOAL")


def test_fixed_matrix_measures_only_answers_and_assigned_calls():
    rows = [json.loads(line) for line in (HERE / "fixed.jsonl").read_text().splitlines()]
    result = score(rows)
    assert [r["exact"] for r in result.values()] == [1, 1, 2]
    assert result["goal"]["matching_anchors"] == 3
    assert all(r["citations"] == 0 for r in result.values())
    for arm, tool in (("control", "SKIP"), ("raw", "TRACE"), ("goal", "GOAL")):
        attempts = [row for row in rows if row["arm"] == arm]
        assert all(row["decision"] == {"assigned": True, "text": tool} for row in attempts)
        assert result[arm]["calls"] == {"TRACE": 6 * (tool == "TRACE"), "GOAL": 6 * (tool == "GOAL")}
        for name in ("prompt_tokens", "completion_tokens"):
            assert result[arm][name] == sum(row["answer"]["usage"][name] for row in attempts)
    rows[-1]["decision"] = {"text": "SKIP"}
    with pytest.raises(ValueError, match="assignment"):
        score(rows)


@pytest.mark.parametrize("field,value", [("ms", -1), ("ms", True), ("total_tokens", 0)])
def test_invalid_resource_measurements_are_rejected(field, value):
    rows = [json.loads(line) for line in (HERE / "structured.jsonl").read_text().splitlines()]
    target = rows[0] if field == "ms" else rows[0]["answer"]["usage"]
    target[field] = value
    with pytest.raises(ValueError, match="latency|token counts"):
        score(rows)


@pytest.mark.parametrize("run", ["free", "structured", "fixed"])
def test_replication_matches_published_metrics(run):
    folder = HERE / "qwen17"
    rows = [json.loads(line) for line in (folder / f"{run}.jsonl").read_text().splitlines()]
    result = score(rows)
    report = (folder / "README.md").read_text()
    for arm, metrics in result.items():
        fields = [
            f"[{run}]({run}.jsonl)", arm, metrics["exact"], metrics["choices"],
            metrics["citations"], metrics["abstain"], metrics["catalog"], metrics["invalid"],
            metrics["calls"]["TRACE"], metrics["calls"]["GOAL"], metrics["matching_anchors"],
            metrics["prompt_tokens"], metrics["completion_tokens"], metrics["median_ms"],
        ]
        assert "| " + " | ".join(map(str, fields)) + " |" in report.splitlines()
        assert metrics["usd"] is None
