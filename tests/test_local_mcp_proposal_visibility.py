"""Local proposal HTTP privacy fences, scoped to the protected MCP read path."""
from __future__ import annotations

import httpx
import pytest

from test_ai_context_http_v092 import _SETUP, _run


@pytest.fixture(autouse=True)
def _transport_below_history_guard(monkeypatch):
    """Test secure_runtime's own proposal transport in any test order.

    Importing a composed MCP app (as other test files do) installs the saved-history
    guard on this shared module for the rest of the process. The guard has its own tests.
    """
    from mcp_server import secure_runtime as runtime

    if getattr(runtime, "_owg_history_guard_installed", False):
        for name in ("secure_get_proposal", "authorize_proposal_release"):
            monkeypatch.setattr(runtime, name, getattr(runtime, name).__wrapped__)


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
    mixed=c.get('/v1/ai-access',headers={**CHECK,"X-OpenWorkGraph-Overview-State":"begin"})
    assert mixed.status_code==403,mixed.text
    assert VIS not in mixed.headers and "X-OpenWorkGraph-Overview-State" not in mixed.headers
    first=c.get('/v1/ai-access',headers=CHECK)
    assert first.status_code==200, first.text
    assert re.fullmatch(r"[a-f0-9]{64}",first.headers[VIS])
    assert first.headers[LEVEL]=="redacted"
    assert first.headers["Cache-Control"]=="no-store"
    assert c.get('/v1/ai-access',headers=CHECK).headers[VIS]==first.headers[VIS]
    # The marker follows effective policy, including phrase changes at the
    # same detail level. The private phrase is never returned by this endpoint.
    saved=c.post('/v1/ai-context',headers=PERSON,json={"always_redact":["Private Fixture Phrase"]})
    assert saved.status_code==200,saved.text
    changed=c.get('/v1/ai-access',headers=CHECK)
    assert changed.status_code==200 and changed.headers[LEVEL]=="redacted"
    assert changed.headers[VIS]!=first.headers[VIS]
    assert "Private Fixture Phrase" not in changed.text
    # Errors never carry the success marker, even if the policy is unchanged.
    evidence=c.get('/v1/workflow-evidence',headers=CHECK)
    assert evidence.status_code==422,evidence.text
    assert VIS not in evidence.headers
    assert evidence.headers["Cache-Control"]=="no-store"
    assert VIS not in c.get('/v1/workflow-trace?scope=all',headers=CHECK).headers
    # Process restart or another local server invalidates in-flight markers.
    with patch.object(ai_context_routes,"_PROPOSAL_VISIBILITY_KEY",b"x"*32):
        assert c.get('/v1/ai-access',headers=CHECK).headers[VIS]!=changed.headers[VIS]
    before=ai_context.effective_detail()
    after={**before,"always_redact":["new phrase"]}
    # The proposal projection uses the same snapshot the marker represents.
    # No extra implicit settings read is allowed between these two samples.
    with patch.object(ai_context,"effective_detail",side_effect=[before,after]):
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
    assert runtime.secure_get_proposal("/v1/workflow-evidence") == ({"fixture": True}, "redacted", "a" * 64, {})
    assert calls == [("/v1/workflow-evidence", True)]


@pytest.mark.parametrize("level,marker,enabled", [
    ("full", "a" * 64, True), ("redacted", "b" * 64, True),
    ("redacted", "a" * 64, False),
])
def test_release_rejects_changed_policy_or_revoked_access(monkeypatch, level, marker, enabled):
    from mcp_server import secure_runtime as runtime

    monkeypatch.setattr(runtime, "secure_get_proposal", lambda *a, **k: ({"enabled": enabled}, level, marker, {}))
    monkeypatch.setattr(runtime, "secure_post", lambda *a, **k: {})
    with pytest.raises(runtime.ToolError):
        runtime.authorize_proposal_release("get_workflow_evidence", "redacted", "a" * 64, {})


def test_release_accepts_unchanged_policy_and_scope(monkeypatch):
    from mcp_server import secure_runtime as runtime

    monkeypatch.setenv("OWG_MCP_CLIENT", "fixture-client")
    calls = []

    def get(path, params):
        calls.append((path, params))
        return {"enabled": True}, "redacted", "a" * 64, dict(params)

    monkeypatch.setattr(runtime, "secure_get_proposal", get)
    runtime.authorize_proposal_release("get_workflow_evidence", "redacted", "a" * 64, {})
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


@pytest.mark.parametrize("lease,expected", [
    ({"mode": "all_saved"}, {}),
    ({"mode": "off"}, {"since": "2026-12-01T10:00:00.000000Z"}),
    ({"mode": "selected_range", "since": "2026-11-01T00:00:00Z", "until": "2026-12-01T00:00:00Z"},
     {"since": "2026-11-01T00:00:00.000000Z", "until": "2026-12-01T00:00:00.000000Z"}),
])
def test_proposal_transport_reuses_saved_history_guard(lease, expected):
    from types import SimpleNamespace
    from mcp_server.history_guard import install_history_guard

    def get(path, params=None):
        if path == "/v1/history/ai-access":
            return {"access": lease}
        if path == "/v1/capture/status":
            return {"run_started_at": "2026-12-01T10:00:00+00:00"}
        return {"params": params}

    def proposal_get(path, params=None):
        return {"params": params}, "redacted", "a" * 64, dict(params or {})

    runtime = SimpleNamespace(secure_get=get, secure_get_proposal=proposal_get,
                              authorize_proposal_release=lambda *a: None)
    install_history_guard(runtime)
    payload, level, marker, effective = runtime.secure_get_proposal(
        "/v1/workflow-evidence", {"execution_ids": "run-a"})
    assert effective == {"execution_ids": "run-a", **expected}
    from shared.time_utils import normalize_optional_timestamp
    ordinary = runtime.secure_get("/v1/workflow-evidence", {"execution_ids": "run-a"})["params"]
    assert payload["params"]["execution_ids"] == ordinary["execution_ids"]
    assert all(normalize_optional_timestamp(ordinary.get(key)) == effective.get(key)
               for key in ("since", "until"))
    # Replaying the descriptor sends the identical normalized query.
    assert runtime.secure_get_proposal("/v1/workflow-evidence", effective)[3] == effective
    assert level == "redacted" and marker == "a" * 64
    runtime.authorize_proposal_release("get_workflow_evidence", level, marker, effective)


def test_proposal_refuses_release_after_history_lease_narrows_or_expires():
    from types import SimpleNamespace
    from mcp_server.history_guard import install_history_guard, ToolError

    lease = {"mode": "all_saved"}
    calls = []

    def get(path, params=None):
        if path == "/v1/history/ai-access":
            return {"access": lease}
        if path == "/v1/capture/status":
            return {"run_started_at": "2026-12-01T10:00:00+00:00"}
        raise AssertionError(path)

    runtime = SimpleNamespace(
        secure_get=get,
        secure_get_proposal=lambda path, params: ({"ok": True}, "redacted", "a" * 64, dict(params)),
        authorize_proposal_release=lambda *a: calls.append(a),
    )
    install_history_guard(runtime)
    _, level, marker, effective = runtime.secure_get_proposal("/v1/workflow-evidence", {"execution_ids": "run-a"})
    lease.update(mode="selected_range", since="2026-11-01T00:00:00Z", until="2026-12-01T00:00:00Z")
    with pytest.raises(ToolError, match="history AI access changed"):
        runtime.authorize_proposal_release("get_workflow_evidence", level, marker, effective)
    lease.update(mode="off")
    with pytest.raises(ToolError, match="history AI access changed"):
        runtime.authorize_proposal_release("get_workflow_evidence", level, marker, effective)
    assert len(calls) == 2


def test_proposal_history_range_revalidation_compares_instants_not_spelling():
    from types import SimpleNamespace
    from mcp_server.history_guard import install_history_guard

    lease = {"mode": "selected_range", "since": "2026-11-01T00:00:00Z", "until": "2026-12-01T00:00:00Z"}
    runtime = SimpleNamespace(
        secure_get=lambda path, params=None: {"access": lease},
        secure_get_proposal=lambda path, params: ({"ok": True}, "redacted", "a" * 64, dict(params)),
        authorize_proposal_release=lambda *a: None,
    )
    install_history_guard(runtime)
    runtime.authorize_proposal_release("get_workflow_evidence", "redacted", "a" * 64, {
        "execution_ids": "run-a", "since": "2026-11-01T00:00:00+00:00", "until": "2026-12-01T00:00:00+00:00",
    })


@pytest.mark.parametrize("lease,current_start", [
    ({"mode": "selected_range", "until": "2026-12-01T00:00:00Z"}, None),
    ({"mode": "selected_range", "since": "2026-11-01T00:00:00Z"}, None),
    ({"mode": "selected_range", "since": "bad", "until": "2026-12-01T00:00:00Z"}, None),
    ({"mode": "selected_range", "since": "2026-11-01T00:00:00", "until": "2026-12-01T00:00:00Z"}, None),
    ({"mode": "selected_range", "since": "2026-12-01T00:00:00Z", "until": "2026-11-01T00:00:00Z"}, None),
    ({"mode": "unexpected"}, "2026-12-01T10:00:00Z"),
    ({"mode": "off"}, "invalid"),
    ({"mode": "off"}, "2026-12-01T10:00:00"),
])
def test_malformed_history_grants_fail_closed_before_proposal_read(lease, current_start):
    from types import SimpleNamespace
    from mcp_server.history_guard import install_history_guard, ToolError

    def get(path, params=None):
        if path == "/v1/history/ai-access":
            return {"access": lease}
        if path == "/v1/capture/status":
            return {"run_started_at": current_start}
        raise AssertionError(path)

    def unexpected_read(*args, **kwargs):
        pytest.fail("malformed history grant reached evidence retrieval")

    runtime = SimpleNamespace(secure_get=get, secure_get_proposal=unexpected_read,
                              authorize_proposal_release=lambda *a: None)
    install_history_guard(runtime)
    with pytest.raises(ToolError, match="Invalid saved-history boundary"):
        runtime.secure_get_proposal("/v1/workflow-evidence", {"execution_ids": "run-a"})


def test_proposal_projection_uses_exact_effective_settings_snapshot(tmp_path):
    _run(_SETUP + r'''
from unittest.mock import patch
from server import ai_context
VIS="X-OpenWorkGraph-Proposal-Visibility"
CHECK={**AI,VIS:"check"}
with TestClient(app) as c:
    before=ai_context.effective_detail()
    observed=[]
    actual=ai_context.redact_for_ai
    def track(value, *, detail=None):
        observed.append(detail)
        return actual(value, detail=detail)
    with patch.object(ai_context,"redact_for_ai",side_effect=track):
        result=c.get('/v1/ai-access',headers=CHECK)
        assert result.status_code==200,result.text
        assert observed==[before]
        observed.clear()
        c.get('/v1/ai-access',headers=AI)
        assert observed==[None]
''', tmp_path)


def test_http_projection_refuses_valid_looking_citation_substitution(tmp_path):
    _run(_SETUP + r'''
from copy import deepcopy
from unittest.mock import patch
from server import ai_context, workflow_evidence_routes
from test_local_proposal_identity import fixture_bundle
VIS="X-OpenWorkGraph-Proposal-Visibility"
CHECK={**AI,VIS:"check"}
source=fixture_bundle()
with TestClient(app) as c:
    with patch.object(workflow_evidence_routes,"build_workflow_evidence",side_effect=lambda **kw:deepcopy(source)):
        def project(payload, *, detail=None):
            safe=deepcopy(payload)
            safe["canonical_evidence"][0]["events"][0]["event_ref"]="event:"+"c"*16
            return safe,"redacted"
        with patch.object(ai_context,"redact_for_ai",side_effect=project):
            refused=c.get('/v1/workflow-evidence',headers=CHECK)
            assert refused.status_code==409,refused.text
            assert VIS not in refused.headers
            assert "event:" not in refused.text and "private fixture" not in refused.text
        def text_only(payload, *, detail=None):
            safe=deepcopy(payload)
            safe["canonical_evidence"][0]["events"][0]["window_title"]="REDACTED"
            return safe,"redacted"
        with patch.object(ai_context,"redact_for_ai",side_effect=text_only):
            accepted=c.get('/v1/workflow-evidence',headers=CHECK)
            assert accepted.status_code==200,accepted.text
            assert VIS in accepted.headers and "private fixture" not in accepted.text
'''.replace("from test_local_proposal_identity import fixture_bundle",
             "import sys; sys.path.insert(0, 'tests'); from test_local_proposal_identity import fixture_bundle"), tmp_path)


def test_proposal_response_budget_rejects_raw_and_expanded_projection(tmp_path):
    _run(_SETUP + r'''
import sys
sys.path.insert(0,"tests")
from copy import deepcopy
from unittest.mock import patch
from server import ai_context, workflow_evidence_routes
from shared import local_proposal_limits
from test_local_proposal_identity import fixture_bundle
VIS="X-OpenWorkGraph-Proposal-Visibility"
CHECK={**AI,VIS:"check"}
source=fixture_bundle()
private="private-fixture-"*512
with TestClient(app) as c:
    with patch.object(local_proposal_limits,"MAX_PROPOSAL_RESPONSE_BYTES",2048):
        oversized=deepcopy(source)
        oversized["canonical_evidence"][0]["events"][0]["window_title"]=private
        with patch.object(workflow_evidence_routes,"build_workflow_evidence",return_value=oversized):
            with patch.object(ai_context,"redact_for_ai",side_effect=AssertionError("oversized source reached redaction")):
                refused=c.get('/v1/workflow-evidence',headers=CHECK)
                assert refused.status_code==413,refused.text
                assert VIS not in refused.headers and "private-fixture" not in refused.text
        def expand(payload, *, detail=None):
            safe=deepcopy(payload)
            safe["canonical_evidence"][0]["events"][0]["window_title"]=private
            return safe,"redacted"
        with patch.object(workflow_evidence_routes,"build_workflow_evidence",return_value=source):
            with patch.object(ai_context,"redact_for_ai",side_effect=expand):
                refused=c.get('/v1/workflow-evidence',headers=CHECK)
                assert refused.status_code==413,refused.text
                assert VIS not in refused.headers and "private-fixture" not in refused.text
                # Ordinary navigation is not subject to the proposal budget.
                ordinary=c.get('/v1/workflow-evidence',headers=AI)
                assert ordinary.status_code==200,ordinary.text
''', tmp_path)


def test_proposal_transport_stops_stream_when_budget_is_exceeded(monkeypatch):
    import httpx
    from mcp_server import secure_runtime as runtime
    from shared import local_proposal_limits

    consumed = []

    class Chunks(httpx.SyncByteStream):
        def __iter__(self):
            for index in range(3):
                consumed.append(index)
                yield b"x" * (64 * 1024)

    def serve(request):
        assert request.headers["Accept-Encoding"] == "identity"
        assert request.headers["X-OpenWorkGraph-Proposal-Visibility"] == "check"
        return httpx.Response(200, stream=Chunks(), headers={
            "X-OpenWorkGraph-Detail-Level": "redacted",
            "X-OpenWorkGraph-Proposal-Visibility": "a" * 64,
        })

    original_client = httpx.Client
    monkeypatch.setattr(runtime.httpx, "Client", lambda **kw: original_client(transport=httpx.MockTransport(serve), **kw))
    monkeypatch.setattr(runtime, "_headers", lambda: {})
    monkeypatch.setattr(local_proposal_limits, "MAX_PROPOSAL_RESPONSE_BYTES", 64 * 1024)
    with pytest.raises(runtime.ToolError, match="byte budget"):
        runtime.secure_get_proposal("/v1/workflow-evidence")
    assert consumed == [0, 1]


def test_proposal_transport_preserves_metadata_on_bounded_success(monkeypatch):
    import httpx
    from mcp_server import secure_runtime as runtime
    from shared import local_proposal_limits

    def serve(request):
        return httpx.Response(200, json={"fixture": True}, headers={
            "X-OpenWorkGraph-Detail-Level": "redacted",
            "X-OpenWorkGraph-Proposal-Visibility": "a" * 64,
        })

    original_client = httpx.Client
    monkeypatch.setattr(runtime.httpx, "Client", lambda **kw: original_client(transport=httpx.MockTransport(serve), **kw))
    monkeypatch.setattr(runtime, "_headers", lambda: {})
    monkeypatch.setattr(local_proposal_limits, "MAX_PROPOSAL_RESPONSE_BYTES", 64)
    assert runtime.secure_get_proposal("/v1/workflow-evidence") == ({"fixture": True}, "redacted", "a" * 64, {})


@pytest.mark.parametrize("enabled", ["false", "off", "true", 1, [], {"value": True}, None])
def test_proposal_release_requires_literal_boolean_consent(monkeypatch, enabled):
    from mcp_server import secure_runtime as runtime

    monkeypatch.setattr(runtime, "secure_get_proposal",
                        lambda *a, **k: ({"enabled": enabled}, "redacted", "a" * 64, {}))
    monkeypatch.setattr(runtime, "secure_post", lambda *a, **k: {})
    with pytest.raises(runtime.ToolError):
        runtime.authorize_proposal_release("get_workflow_evidence", "redacted", "a" * 64, {})


@pytest.mark.parametrize("error_type", [httpx.ConnectError, httpx.RemoteProtocolError, httpx.DecodingError])
def test_proposal_transport_failure_does_not_disclose_request_details(monkeypatch, error_type):
    from mcp_server import secure_runtime as runtime

    def fail(*args, **kwargs):
        request = httpx.Request("GET", "http://localhost/v1/workflow-evidence?family_key=private-fixture")
        raise error_type("private-fixture", request=request)

    monkeypatch.setattr(runtime, "_secure_get_response", fail)
    with pytest.raises(runtime.ToolError, match="transport failed") as error:
        runtime.secure_get_proposal("/v1/workflow-evidence")
    assert "private-fixture" not in str(error.value)
    assert error.value.__cause__ is None


def test_proposal_http_errors_are_content_free_even_in_full_detail(tmp_path):
    _run(_SETUP + r'''
from unittest.mock import patch
from fastapi import HTTPException
from server import ai_context, workflow_evidence_routes
VIS="X-OpenWorkGraph-Proposal-Visibility"
CHECK={**AI,VIS:"check"}
with TestClient(app) as c:
    settings=c.post('/v1/ai-context',headers=PERSON,json={"detail":"full"})
    assert settings.status_code==200,settings.text
    with patch.object(workflow_evidence_routes,"build_workflow_evidence",
                      side_effect=ValueError("private-fixture")):
        with patch.object(ai_context,"redact_for_ai",side_effect=AssertionError("error reached projection")):
            refused=c.get('/v1/workflow-evidence',headers=CHECK)
            assert refused.status_code==422,refused.text
            assert VIS not in refused.headers
            assert "private-fixture" not in refused.text
            assert refused.headers["Cache-Control"]=="no-store"
        ordinary=c.get('/v1/workflow-evidence',headers=AI)
        assert ordinary.status_code==422,ordinary.text
''', tmp_path)


@pytest.mark.parametrize("body", [
    b'{"enabled":false,"enabled":true}',
    b'{"enabled":true,"other":{"event_ref":"a","event_ref":"b"}}',
    b'{"enabled":true,"number":1e999}',
    b'{"enabled":true,"invalid":"\xff"}',
    b'{"enabled":true,"invalid":"\\ud800"}',
    b'[]',
])
def test_proposal_transport_rejects_ambiguous_success_json(monkeypatch, body):
    from mcp_server import secure_runtime as runtime

    monkeypatch.setattr(runtime, "_secure_get_response", lambda *a, **k: httpx.Response(
        200, content=body, headers={
            "X-OpenWorkGraph-Detail-Level": "redacted",
            "X-OpenWorkGraph-Proposal-Visibility": "a" * 64,
        }))
    with pytest.raises(runtime.ToolError, match="valid JSON object"):
        runtime.secure_get_proposal("/v1/ai-access")


def test_proposal_http_rejects_duplicate_source_keys_before_projection(tmp_path):
    _run(_SETUP + r'''
from unittest.mock import patch
from fastapi.responses import Response
from server import ai_context, workflow_evidence_routes
VIS="X-OpenWorkGraph-Proposal-Visibility"
CHECK={**AI,VIS:"check"}
malformed=Response(content=b'{"private-fixture":false,"private-fixture":true}',media_type="application/json")
with TestClient(app) as c:
    with patch.object(workflow_evidence_routes,"build_workflow_evidence",return_value=malformed):
        with patch.object(ai_context,"redact_for_ai",side_effect=AssertionError("ambiguous response reached projection")) as project:
            refused=c.get('/v1/workflow-evidence',headers=CHECK)
            assert refused.status_code==500,refused.text
            assert VIS not in refused.headers
            assert "private-fixture" not in refused.text
            project.assert_not_called()
''', tmp_path)


def test_history_boundary_changes_invalidate_proposal_marker(tmp_path):
    _run(_SETUP + r'''
import sys
sys.path.insert(0,"tests")
from unittest.mock import patch
from copy import deepcopy
from shared import evidence_deletion, history_policy
from server import workflow_evidence_routes
from test_local_proposal_identity import fixture_bundle
VIS="X-OpenWorkGraph-Proposal-Visibility"
CHECK={**AI,VIS:"check"}
def marker(c):
    result=c.get('/v1/ai-access',headers=CHECK)
    assert result.status_code==200,result.text
    return result.headers[VIS]
source=fixture_bundle()
with TestClient(app) as c:
    first=marker(c)
    assert marker(c)==first
    history_policy.bump_history_generation(reason="fixture deletion")
    second=marker(c)
    assert second!=first
    evidence_deletion.add_tombstone("2026-01-01T00:00:00Z","2026-01-02T00:00:00Z")
    third=marker(c)
    assert third!=second
    policy=history_policy.read_policy()
    history_policy.update_retention(human_mode="days",human_days=17,
                                     agent_mode=policy["agent_retention"]["mode"],
                                     agent_days=policy["agent_retention"].get("days"))
    fourth=marker(c)
    assert fourth!=third
    # The marker is opaque; no deletion dates or retention values in the
    # access response or marker itself.
    access=c.get('/v1/ai-access',headers=CHECK)
    assert "2026-01-01" not in access.text
    # Simulate a generation change while the real route reconstructs data.
    def changed(**kw):
        history_policy.bump_history_generation(reason="fixture in-flight deletion")
        return deepcopy(source)
    with patch.object(workflow_evidence_routes,"build_workflow_evidence",side_effect=changed):
        refused=c.get('/v1/workflow-evidence',headers=CHECK)
        assert refused.status_code==409,refused.text
        assert VIS not in refused.headers
        assert "private fixture" not in refused.text
    # A range tombstone precedes the successful purge's generation update.
    def tombstoned(**kw):
        evidence_deletion.add_tombstone("2026-02-01T00:00:00Z","2026-02-02T00:00:00Z")
        return deepcopy(source)
    with patch.object(workflow_evidence_routes,"build_workflow_evidence",side_effect=tombstoned):
        refused=c.get('/v1/workflow-evidence',headers=CHECK)
        assert refused.status_code==409,refused.text
        assert VIS not in refused.headers
    # Failure to establish the registry is not an empty deletion state.
    with patch.object(evidence_deletion,"read_state",side_effect=RuntimeError("private registry path")):
        with patch.object(workflow_evidence_routes,"build_workflow_evidence",side_effect=AssertionError("unexpected source read")) as read:
            refused=c.get('/v1/workflow-evidence',headers=CHECK)
            assert refused.status_code==409,refused.text
            assert VIS not in refused.headers
            assert "private registry path" not in refused.text
            read.assert_not_called()
        assert c.get('/v1/ai-access',headers=AI).status_code==200
''', tmp_path)


def test_proposal_refuses_preexisting_tombstoned_source_before_reconstruction(tmp_path):
    _run(_SETUP + r'''
from unittest.mock import patch
from shared import evidence_deletion
from server import workflow_evidence
VIS="X-OpenWorkGraph-Proposal-Visibility"
CHECK={**AI,VIS:"check"}
start="2026-01-01T10:00:00Z"
end="2026-01-01T11:00:00Z"
evidence_deletion.add_tombstone(start,end)
# A partially purged database may still contain an event starting before
# the range but overlapping it. Never let it enter derived summaries.
raw=[{"observed_at":"2026-01-01T09:59:50Z","duration_seconds":20,
      "window_title":"private-deleted-fixture"}]
with TestClient(app) as c:
    with patch.object(workflow_evidence,"_load",return_value=raw):
        with patch.object(workflow_evidence,"derive_executions",side_effect=AssertionError("deleted source reached reconstruction")) as derive:
            refused=c.get('/v1/workflow-evidence',headers=CHECK)
            assert refused.status_code==422,refused.text
            assert VIS not in refused.headers
            assert "private-deleted-fixture" not in refused.text
            derive.assert_not_called()
''', tmp_path)


def test_proposal_refuses_source_rounded_across_authorized_window(tmp_path):
    _run(_SETUP + r'''
from unittest.mock import patch
from server import workflow_evidence
VIS="X-OpenWorkGraph-Proposal-Visibility"
CHECK={**AI,VIS:"check"}
raw=[{"observed_at":"2026-01-01T10:00:00.000100Z",
      "duration_seconds":0,"window_title":"private-outside-window"}]
with TestClient(app) as c:
    with patch.object(workflow_evidence,"_load",return_value=raw):
        with patch.object(workflow_evidence,"derive_executions",side_effect=AssertionError("outside-window source reached reconstruction")) as derive:
            refused=c.get('/v1/workflow-evidence',headers=CHECK,
                          params={"since":"2026-01-01T10:00:00.000400Z"})
            assert refused.status_code==422,refused.text
            assert VIS not in refused.headers
            assert "private-outside-window" not in refused.text
            derive.assert_not_called()
''', tmp_path)
