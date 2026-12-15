"""The shared HTTP guard preserves exact session and error semantics."""
import pytest
from fastapi import HTTPException
from starlette.requests import Request

from server.event_log_http import require_event_log_dashboard


def request(auth: str) -> Request:
    return Request({"type": "http", "headers": [(b"authorization", auth.encode("ascii"))]})


@pytest.mark.parametrize("auth", ["", "Bearer local", "OWG-Session", "OWG-SessionX local"])
def test_non_session_schemes_never_reach_validator(auth):
    def unexpected(token):
        raise AssertionError("non-session authorization reached validator")
    with pytest.raises(HTTPException) as exc:
        require_event_log_dashboard(request(auth), unexpected)
    assert exc.value.status_code == 403
    assert exc.value.detail == "Local dashboard session required for event logs"


def test_repeated_checks_use_current_validator_and_preserve_token_parsing():
    state = {"valid": True}
    seen = []
    def validator(token):
        seen.append(token)
        return token == "local" and state["valid"]
    req = request("oWg-SeSsIoN   local  ")
    require_event_log_dashboard(req, validator)
    state["valid"] = False
    with pytest.raises(HTTPException) as exc:
        require_event_log_dashboard(req, validator)
    assert exc.value.status_code == 403
    assert seen == ["local", "local"]
