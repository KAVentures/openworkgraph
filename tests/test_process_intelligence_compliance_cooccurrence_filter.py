"""Agents can check compliance rules and co-occurrence within one group of cases."""
from __future__ import annotations

from io import BytesIO

import pytest

from server import event_log_agent_sharing as sharing
from server import event_log_workspace as workspace
from tests.test_process_intelligence_sharing import MAPPING, _dirs  # noqa: F401  (autouse fixture)


def _log():
    # 20 "eu" cases always Check before Pay; 20 "us" cases skip Check and Remind instead.
    rows = ["case,activity,time,who"]
    for i in range(40):
        who = "eu" if i % 2 else "us"
        day = 1 + i % 20
        rows.append(f"c{i},Receive,2024-03-{day:02d}T08:00:00Z,{who}")
        rows.append(f"c{i},{'Check' if who == 'eu' else 'Remind'},2024-03-{day:02d}T09:00:00Z,{who}")
        rows.append(f"c{i},Pay,2024-03-{day:02d}T10:00:00Z,{who}")
    log_id = workspace.import_log(BytesIO("\n".join(rows).encode()), name="c", source_format="csv",
                                  mapping=MAPPING)["log_id"]
    sharing.set_share(log_id, "aggregates")
    return log_id


RULE = [{"template": "precedence", "a": "Check", "b": "Pay"}]


def test_compliance_within_one_group():
    log_id = _log()
    everyone = sharing.compliance(log_id, RULE)["results"][0]
    eu = sharing.compliance(log_id, RULE, case_filter={"resource": "eu"})["results"][0]
    us = sharing.compliance(log_id, RULE, case_filter={"resource": "us"})["results"][0]
    assert everyone["violating_cases"] == 20
    assert eu["violating_cases"] == 0 and us["violating_cases"] == 20
    with pytest.raises(workspace.EventLogWorkspaceError):
        sharing.compliance(log_id, RULE, case_filter={"case_ids": ["c0"]})


def test_cooccurrence_within_one_group():
    log_id = _log()
    everyone = sharing.cooccurrence(log_id)
    eu = sharing.cooccurrence(log_id, case_filter={"resource": "eu"})
    assert {"Check", "Remind"} <= {a["activity"] for a in everyone["activities"]}
    assert "Remind" not in {a["activity"] for a in eu["activities"]}
    with pytest.raises(workspace.EventLogWorkspaceError):
        sharing.cooccurrence(log_id, case_filter={})
