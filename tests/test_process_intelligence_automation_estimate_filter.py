"""Agents can estimate automation benefit for one group of cases."""
from __future__ import annotations

from io import BytesIO

import pytest

from server import event_log_agent_sharing as sharing
from server import event_log_workspace as workspace
from tests.test_process_intelligence_sharing import MAPPING, _dirs  # noqa: F401  (autouse fixture)


def _log():
    rows = ["case,activity,time,who"]
    for i in range(40):
        who = "eu" if i % 2 else "us"
        day = 1 + i % 28
        rows.append(f"c{i},Receive,2024-02-{day:02d}T08:00:00Z,{who}")
        if who == "us":
            rows.append(f"c{i},Remind,2024-02-{day:02d}T09:00:00Z,{who}")
        rows.append(f"c{i},Pay,2024-02-{day:02d}T10:00:00Z,{who}")
    log_id = workspace.import_log(BytesIO("\n".join(rows).encode()), name="e", source_format="csv",
                                  mapping=MAPPING)["log_id"]
    sharing.set_share(log_id, "aggregates")
    return log_id


def _activities(result):
    return {row["activity"] for row in result["candidates"]}


def test_estimate_within_one_group():
    log_id = _log()
    everyone = sharing.automation_estimate(log_id, [2, 5])
    eu = sharing.automation_estimate(log_id, [2, 5], case_filter={"resource": "eu"})
    assert "Remind" in _activities(everyone) and "Remind" not in _activities(eu)
    with pytest.raises(workspace.EventLogWorkspaceError):
        sharing.automation_estimate(log_id, [2, 5], case_filter={"case_ids": ["c0"]})
    with pytest.raises(workspace.EventLogWorkspaceError):
        sharing.automation_estimate(log_id, [2, 5], case_filter={})
