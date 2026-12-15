"""Agents can cost one group of cases; rare-activity minimums are measured within the group."""
from __future__ import annotations

from io import BytesIO

import pytest

from server import event_log_agent_sharing as sharing
from server import event_log_workspace as workspace
from tests.test_process_intelligence_sharing import MAPPING, _dirs  # noqa: F401  (autouse fixture)


def _log():
    # 20 "eu" and 10 "us" cases. Remind happens in all 10 "us" cases but only 2 "eu" cases.
    rows = ["case,activity,time,who"]
    for i in range(30):
        who = "us" if i < 10 else "eu"
        rows.append(f"c{i},Receive,2024-03-{1 + i % 20:02d}T08:00:00Z,{who}")
        if who == "us" or i in (10, 11):
            rows.append(f"c{i},Remind,2024-03-{1 + i % 20:02d}T09:00:00Z,{who}")
        rows.append(f"c{i},Pay,2024-03-{1 + i % 20:02d}T10:00:00Z,{who}")
    log_id = workspace.import_log(BytesIO("\n".join(rows).encode()), name="k", source_format="csv",
                                  mapping=MAPPING)["log_id"]
    sharing.set_share(log_id, "aggregates")
    return log_id


MODEL = {"currency": "EUR", "activity_costs": {"Receive": 1, "Pay": 2, "Remind": 100}}


def test_costs_within_one_group_measure_minimums_in_the_group():
    log_id = _log()
    everyone = sharing.costs(log_id, MODEL)
    eu = sharing.costs(log_id, MODEL, case_filter={"resource": "eu"})
    assert "Remind" in {a["activity"] for a in everyone["activities"]}
    assert "Remind" not in {a["activity"] for a in eu["activities"]}
    assert eu["rare_activities_priced_at_zero"] == 1
    # Remind is priced at zero inside the group, so it cannot be read off the total: 20 cases x (1 + 2).
    assert eu["total_cost"] == pytest.approx(60)
    with pytest.raises(workspace.EventLogWorkspaceError):
        sharing.costs(log_id, MODEL, case_filter={"case_ids": ["c0"]})
    with pytest.raises(workspace.EventLogWorkspaceError):
        sharing.costs(log_id, MODEL, case_filter={})
