"""Local proposal HTTP privacy fences, scoped to the protected MCP read path."""
from __future__ import annotations

import httpx
import pytest

from test_ai_context_http_v092 import _SETUP, _run


def test_opt_in_policy_marker_changes_and_remains_content_free(tmp_path):
    _run(_SETUP + r'''
import re
from unittest.mock import patch
from server import ai_context
from server import ai_context_routes
VIS="X-OpenWorkGraph-Proposal-Visibility"
LEVEL="X-OpenWorkGraph-Detail-Level"
CHECK={**AI,VIS:"check"}
with TestClient(app) as c:
    # Non-proposal AI and ordinary dashboard reads receive no marker.
    assert VIS not in c.get('/v1/ai-access',headers=AI).headers
    assert VIS not in c.get('/v1/ai-access',headers={**H,VIS:"check"}).headers
    first=c.get('/v1/ai-access',headers=CHECK)
    assert first.status_code==200, first.text
    assert re.fullmatch(r"[a-f0-9]{64}",first.headers[VIS])
    assert first.headers[LEVEL]=="redacted"
    assert first.headers["Cache-Control"]=="no-store"
    assert c.get('/v1/ai-access',headers=CHECK).headers[VIS]==first.headers[VIS]
    # The marker follows effective policy, including phrase changes at the
    # same detail level. The private phrase is never returned by this endpoint.
    saved=c.post('/v1/ai-context',headers=H,json={"always_redact":["Private Fixture Phrase"]})
    assert saved.status_code==200,saved.text
    changed=c.get('/v1/ai-access',headers=CHECK)
    assert changed.status_code==200 and changed.headers[LEVEL]=="redacted"
    assert changed.headers[VIS]!=first.headers[VIS]
    assert "Private Fixture Phrase" not in changed.text
    # Both allowed endpoints use the identical effective-policy marker.
    # An empty evidence selection can be refused, but its projection still
    # cannot receive a different marker at the same policy.
    evidence=c.get('/v1/workflow-evidence',headers=CHECK)
    assert evidence.headers[VIS]==changed.headers[VIS]
    assert VIS not in c.get('/v1/workflow-trace?scope=all',headers=CHECK).headers
    # Process restart or another local server invalidates in-flight markers.
    with patch.object(ai_context_routes,"_PROPOSAL_VISIBILITY_KEY",b"x"*32):
        assert c.get('/v1/ai-access',headers=CHECK).headers[VIS]!=changed.headers[VIS]
    before=ai_context.effective_detail()
    after={**before,"always_redact":["new phrase"]}
    with patch.object(ai_context,"effective_detail",side_effect=[before,before,after]):
        refused=c.get('/v1/ai-access',headers=CHECK)
        assert refused.status_code==409,refused.text
        assert VIS not in refused.headers
        assert "new phrase" not in refused.text
''', tmp_path)


@pytest.mark.parametrize("level,marker", [
    ("redacted", ""), ("", "a" * 64), ("unknown", "a" * 64),
    ("full", "A" * 64), ("redacted", "x" * 64),
])
def test_transport_rejects_missing_or_malformed_policy_marker(monkeypatch, level, marker):
    from mcp_server import secure_runtime as runtime

    monkeypatch.setattr(runtime, "_secure_get_response", lambda *a, **k: httpx.Response(
        200, json={"enabled": True}, headers={
            "X-OpenWorkGraph-Detail-Level": level,
            "X-OpenWorkGraph-Proposal-Visibility": marker,
        }))
    with pytest.raises(runtime.ToolError, match="privacy check unavailable"):
        runtime.secure_get_proposal("/v1/ai-access")


def test_transport_uses_evidence_response_detail_not_prior_access_detail(monkeypatch):
    from mcp_server import secure_runtime as runtime

    monkeypatch.setattr(runtime, "_DETAIL_LEVELS", __import__("contextvars").ContextVar(
        "fixture_levels", default=("full", "redacted")))
    response = httpx.Response(200, json={"fixture": True}, headers={
        "X-OpenWorkGraph-Detail-Level": "redacted",
        "X-OpenWorkGraph-Proposal-Visibility": "a" * 64,
    })
    calls = []

    def fetch(path, params, *, proposal_visibility):
        calls.append((path, proposal_visibility))
        return response

    monkeypatch.setattr(runtime, "_secure_get_response", fetch)
    assert runtime.detail_level() == "full"
    assert runtime.secure_get_proposal("/v1/workflow-evidence") == ({"fixture": True}, "redacted", "a" * 64)
    assert calls == [("/v1/workflow-evidence", True)]


@pytest.mark.parametrize("level,marker,enabled", [
    ("full", "a" * 64, True), ("redacted", "b" * 64, True),
    ("redacted", "a" * 64, False),
])
def test_release_rejects_changed_policy_or_revoked_access(monkeypatch, level, marker, enabled):
    from mcp_server import secure_runtime as runtime

    monkeypatch.setattr(runtime, "secure_get_proposal", lambda *a, **k: ({"enabled": enabled}, level, marker))
    monkeypatch.setattr(runtime, "secure_post", lambda *a, **k: {})
    with pytest.raises(runtime.ToolError):
        runtime.authorize_proposal_release("get_workflow_evidence", "redacted", "a" * 64)


def test_release_accepts_unchanged_policy_and_scope(monkeypatch):
    from mcp_server import secure_runtime as runtime

    monkeypatch.setenv("OWG_MCP_CLIENT", "fixture-client")
    calls = []

    def get(path, params):
        calls.append((path, params))
        return {"enabled": True}, "redacted", "a" * 64

    monkeypatch.setattr(runtime, "secure_get_proposal", get)
    runtime.authorize_proposal_release("get_workflow_evidence", "redacted", "a" * 64)
    assert calls == [("/v1/ai-access", {"client": "fixture-client"})]


@pytest.mark.parametrize("status", [400, 409, 422])
def test_proposal_http_failure_does_not_echo_private_selector(monkeypatch, status):
    from mcp_server import secure_runtime as runtime

    def refuse(*a, **k):
        request = httpx.Request("GET", "http://localhost/v1/workflow-evidence?family_key=private-fixture")
        response = httpx.Response(status, request=request, json={"detail": "private-fixture"})
        response.raise_for_status()

    monkeypatch.setattr(runtime, "_secure_get_response", refuse)
    with pytest.raises(runtime.ToolError) as error:
        runtime.secure_get_proposal("/v1/workflow-evidence")
    assert "private-fixture" not in str(error.value)
