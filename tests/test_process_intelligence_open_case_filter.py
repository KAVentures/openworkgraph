"""Agents can predict open cases of one group, learning only from that group."""
from __future__ import annotations

from io import BytesIO

import pytest

from server import event_log_agent_sharing as sharing
from server import event_log_workspace as workspace
from tests.test_process_intelligence_sharing import MAPPING, _dirs  # noqa: F401  (autouse fixture)


def _log():
    # Closed cases: "eu" go Receive -> Check -> Pay, "us" go Receive -> Remind -> Pay. Six open cases per group
    # stop after Receive.
    rows = ["case,activity,time,who"]
    for i in range(40):
        who = "eu" if i % 2 else "us"
        day = 1 + i % 20
        rows.append(f"c{i},Receive,2024-03-{day:02d}T08:00:00Z,{who}")
        if i < 28:
            rows.append(f"c{i},{'Check' if who == 'eu' else 'Remind'},2024-03-{day:02d}T09:00:00Z,{who}")
            rows.append(f"c{i},Pay,2024-03-{day:02d}T10:00:00Z,{who}")
    log_id = workspace.import_log(BytesIO("\n".join(rows).encode()), name="o", source_format="csv",
                                  mapping=MAPPING)["log_id"]
    sharing.set_share(log_id, "aggregates")
    return log_id


def test_next_activity_within_one_group():
    log_id = _log()
    eu = sharing.open_case_next_activity(log_id, ["Pay"], history=1, case_filter={"resource": "eu"})
    us = sharing.open_case_next_activity(log_id, ["Pay"], history=1, case_filter={"resource": "us"})
    def nexts(result):
        return {n["activity"] for n in result["expected_next_across_open_cases"]}
    assert nexts(eu) == {"Check"} and nexts(us) == {"Remind"}
    assert eu["completed_cases"] == 14 and eu["open_cases"] == 6
    assert eu["case_ids_returned"] is False
    with pytest.raises(workspace.EventLogWorkspaceError):
        sharing.open_case_next_activity(log_id, ["Pay"], case_filter={"case_ids": ["c0"]})


def test_remaining_time_within_one_group():
    log_id = _log()
    everyone = sharing.open_case_predictions(log_id, ["Pay"])
    eu = sharing.open_case_predictions(log_id, ["Pay"], case_filter={"resource": "eu"})
    assert everyone["open_cases"] == 12 and eu["open_cases"] == 6
    with pytest.raises(workspace.EventLogWorkspaceError):
        sharing.open_case_predictions(log_id, ["Pay"], case_filter={})
