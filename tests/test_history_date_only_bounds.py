"""AI apps often send plain dates; a day must mean the whole day and never break the permission guard."""
from __future__ import annotations

import types

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from mcp_server.history_guard import install_history_guard

RUN_STARTED = "2026-12-18T08:00:00+00:00"
OFF = {"mode": "off"}
ALL = {"mode": "all_saved"}
RANGE = {"mode": "selected_range", "since": "2026-12-10T00:00:00+00:00", "until": "2026-12-15T12:00:00+00:00"}


def _sent(grant, path="/v1/workflow-trace", **bounds):
    seen = {}

    def transport(route, params=None):
        if route == "/v1/history/ai-access":
            return {"access": grant}
        if route == "/v1/capture/status":
            return {"run_started_at": RUN_STARTED}
        seen.update(params or {})
        return {}

    runtime = types.SimpleNamespace(secure_get=transport)
    install_history_guard(runtime)
    runtime.secure_get(path, bounds)
    return seen.get("since"), seen.get("until")


@pytest.mark.parametrize("path", [
    "/v1/history", "/v1/workflow-trace", "/v1/agent-execution-traces", "/v1/record-graph", "/v1/case-context",
    "/v1/record-graph/operation-receipt", "/v1/workflow-evidence/families"])
def test_a_single_day_covers_the_whole_day(path):
    assert _sent(ALL, path, since="2026-12-14", until="2026-12-14") == (
        "2026-12-14T00:00:00+00:00", "2026-12-14T23:59:59.999999+00:00")


def test_times_without_a_zone_are_utc_and_exact_times_are_unchanged():
    assert _sent(ALL, since="2026-12-14T09:00", until="2026-12-14 12:30") == (
        "2026-12-14T09:00:00+00:00", "2026-12-14T12:30:00+00:00")
    exact = ("2026-12-14T09:00:00Z", "2026-12-14T12:00:00+02:00")
    assert _sent(ALL, since=exact[0], until=exact[1]) == exact


def test_plain_dates_stay_inside_a_selected_range():
    assert _sent(RANGE, since="2026-12-01", until="2026-12-31") == (RANGE["since"], RANGE["until"])
    assert _sent(RANGE, since="2026-12-15", until="2026-12-15") == ("2026-12-15T00:00:00+00:00", RANGE["until"])
    with pytest.raises(ToolError, match="outside the saved-history range"):
        _sent(RANGE, since="2026-12-16", until="2026-12-16")


def test_plain_dates_cannot_reach_earlier_work_while_saved_history_is_off():
    since, until = _sent(OFF, since="2026-12-14", until="2026-12-14")
    assert since == RUN_STARTED and until == "2026-12-14T23:59:59.999999+00:00"  # an empty window
    assert _sent(OFF, since="2026-12-18", until="2026-12-18") == (RUN_STARTED, "2026-12-18T23:59:59.999999+00:00")


@pytest.mark.parametrize("grant", [ALL, OFF, RANGE])
def test_words_and_backwards_ranges_are_refused_with_a_reason(grant):
    for value in ("yesterday", "12:00", "Aldgrove clinic intro call"):
        with pytest.raises(ToolError, match="since must be a date such as .* A time of day alone, or a title, is not"):
            _sent(grant, since=value)
    with pytest.raises(ToolError, match="since is later than until"):
        _sent(grant, since="2026-12-15", until="2026-12-12")
