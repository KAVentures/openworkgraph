"""Agents can discover the process model, and explain deviations from it, for one group of cases."""
from __future__ import annotations

from io import BytesIO

import pytest

from server import event_log_agent_sharing as sharing
from server import event_log_workspace as workspace
from tests.test_process_intelligence_sharing import MAPPING, _dirs  # noqa: F401  (autouse fixture)


def _log():
    # "eu" cases: Receive -> Check -> Pay. "us" cases: Receive -> Remind -> Pay.
    rows = ["case,activity,time,who"]
    for i in range(30):
        who = "eu" if i % 2 else "us"
        day = 1 + i % 20
        rows.append(f"c{i},Receive,2024-03-{day:02d}T08:00:00Z,{who}")
        rows.append(f"c{i},{'Check' if who == 'eu' else 'Remind'},2024-03-{day:02d}T09:00:00Z,{who}")
        rows.append(f"c{i},Pay,2024-03-{day:02d}T10:00:00Z,{who}")
    log_id = workspace.import_log(BytesIO("\n".join(rows).encode()), name="m", source_format="csv",
                                  mapping=MAPPING)["log_id"]
    sharing.set_share(log_id, "aggregates")
    return log_id


def _labels(result):
    return {a.get("label") or a.get("name") for a in result["model"]["activities"]}


def test_process_model_of_one_group():
    log_id = _log()
    everyone = sharing.process_model(log_id, noise=0.0)
    eu = sharing.process_model(log_id, noise=0.0, case_filter={"resource": "eu"})
    assert {"Check", "Remind"} <= _labels(everyone)
    assert "Check" in _labels(eu) and "Remind" not in _labels(eu)
    assert eu["case_filter"] == {"resource": "eu"} and "case_filter" not in everyone
    with pytest.raises(workspace.EventLogWorkspaceError):
        sharing.process_model(log_id, case_filter={"case_ids": ["c0"]})


def test_deviation_causes_of_one_group():
    log_id = _log()
    everyone = sharing.model_deviation_causes(log_id, noise=0.0)
    eu = sharing.model_deviation_causes(log_id, noise=0.0, case_filter={"resource": "eu"})
    assert everyone["cases"] == 30 and eu["cases"] == 15
    assert eu["process_model_sha256"] != everyone["process_model_sha256"]
    with pytest.raises(workspace.EventLogWorkspaceError):
        sharing.model_deviation_causes(log_id, case_filter={})
