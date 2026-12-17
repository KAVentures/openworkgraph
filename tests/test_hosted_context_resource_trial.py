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
