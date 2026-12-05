"""Saved-history grants must never become unbounded when malformed."""
from types import SimpleNamespace

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from mcp_server.history_guard import install_history_guard


def _runtime(lease, *, current="2026-10-08T10:00:00Z"):
    calls = []

    def get(path, params=None):
        if path == "/v1/history/ai-access":
            return {"access": lease}
        if path == "/v1/capture/status":
            return {"run_started_at": current}
        calls.append((path, params))
        return {"rows": []}

    runtime = SimpleNamespace(secure_get=get)
    install_history_guard(runtime)
    return runtime, calls


@pytest.mark.parametrize("lease", [
    {"mode": "selected_range"},
    {"mode": "selected_range", "since": "invalid", "until": "2026-10-09T00:00:00Z"},
    {"mode": "selected_range", "since": "2026-10-09T00:00:00Z", "until": "2026-10-08T00:00:00Z"},
    {"mode": "selected_range", "since": "2026-10-08T00:00:00Z", "until": "2026-10-08T00:00:00Z"},
])
def test_invalid_selected_range_never_reaches_evidence_endpoint(lease):
    runtime, calls = _runtime(lease)
    for path in ("/v1/workflow-trace", "/v1/history", "/v1/agent-execution-traces",
                 "/v1/workflow-evidence", "/v1/case-context"):
        with pytest.raises(ToolError, match="permission range"):
            runtime.secure_get(path, {"cursor": "old-bookmark"})
    assert calls == []


def test_grant_intersects_mixed_timestamp_encodings_and_rejects_bad_request():
    lease = {"mode": "selected_range", "since": "2026-10-08T10:00:00+02:00",
             "until": "2026-10-08T12:00:00Z"}
    runtime, calls = _runtime(lease)
    runtime.secure_get("/v1/workflow-trace", {"since": "2026-10-08T09:00:00",
                                               "until": "2026-10-08T14:00:00+02:00"})
    assert calls[0][1] == {"since": "2026-10-08T09:00:00+00:00", "until": "2026-10-08T12:00:00+00:00"}
    with pytest.raises(ToolError, match="invalid date"):
        runtime.secure_get("/v1/workflow-trace", {"since": "invalid"})
    with pytest.raises(ToolError, match="outside"):
        runtime.secure_get("/v1/workflow-trace", {"since": "2026-10-08T12:00:00Z"})
    assert len(calls) == 1


def test_invalid_current_recording_boundary_never_reaches_evidence_endpoint():
    runtime, calls = _runtime({"mode": "off"}, current="not-a-date")
    with pytest.raises(ToolError, match="current recording boundary"):
        runtime.secure_get("/v1/workflow-trace", {"cursor": "old-bookmark"})
    assert not calls
