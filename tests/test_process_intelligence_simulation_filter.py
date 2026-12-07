"""Agents can simulate, and compare what-if scenarios, calibrated from one group of cases."""
from __future__ import annotations

import pytest

from server import event_log_agent_sharing as sharing
from server import event_log_workspace as workspace
from tests.test_process_intelligence_process_model_filter import _log
from tests.test_process_intelligence_sharing import _dirs  # noqa: F401  (autouse fixture)


def test_simulation_of_one_group():
    log_id = _log()
    everyone = sharing.simulate(log_id, {"cases": 50, "seed": 1})
    eu = sharing.simulate(log_id, {"cases": 50, "seed": 1}, case_filter={"resource": "eu"})
    assert "case_filter" not in everyone and eu["case_filter"] == {"resource": "eu"}
    assert "Remind" in everyone["calibration"]["activities"]
    assert "Remind" not in eu["calibration"]["activities"]
    with pytest.raises(workspace.EventLogWorkspaceError):
        sharing.simulate(log_id, {"cases": 50}, case_filter={"resource": "nobody"})


def test_scenario_comparison_of_one_group():
    log_id = _log()
    alternatives = [{"label": "a"}, {"label": "b", "arrivals_per_hour": 2}]
    eu = sharing.compare_scenarios(log_id, {"cases": 50, "seed": 1}, alternatives, case_filter={"resource": "eu"})
    assert eu["case_filter"] == {"resource": "eu"}
    with pytest.raises(workspace.EventLogWorkspaceError):
        sharing.compare_scenarios(log_id, {"cases": 50}, alternatives, case_filter={})
