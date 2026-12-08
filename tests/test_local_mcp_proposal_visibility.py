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


def test_http_projection_identity_binds_occurrences_but_not_descriptive_text(tmp_path):
    _run(_SETUP + r'''
from copy import deepcopy
from server.ai_context_routes import _proposal_evidence_identity
from shared.external_ai_proposal import inventory
bundle={"format":"openworkgraph.workflow-evidence.v1","canonical_evidence_included":True,
        "selector":{"selection_mode":"explicit_executions","execution_ids":["run-a"],"selected_execution_count":1},
        "provenance":{"selected_execution_ids":["run-a"],"source_event_rows_considered":2,
                      "source_event_limit":100,"source_limit_reached":False,
                      "requested_window":{"since":None,"until":None}},
        "canonical_evidence":[{"execution_id":"run-a","observed_event_count":2,"returned_event_count":2,
            "events_truncated":False,"event_membership_verified":False,"nearby_events_may_be_unrelated":True,
            "events":[{"event_ref":"event:"+"a"*16,"untrusted_observed_data":True,"window_title":"private fixture"},
                      {"event_ref":"event:"+"b"*16,"untrusted_observed_data":True}]}]}
before=_proposal_evidence_identity(bundle)
text=deepcopy(bundle)
text["canonical_evidence"][0]["events"][0]["window_title"]="REDACTED"
assert _proposal_evidence_identity(text)==before
for mutation in ("substitution","reordering","source_count","window","selector","membership"):
    changed=deepcopy(bundle)
    if mutation=="substitution":
        changed["canonical_evidence"][0]["events"][0]["event_ref"]="event:"+"c"*16
    elif mutation=="reordering":
        changed["canonical_evidence"][0]["events"].reverse()
    elif mutation=="source_count":
        changed["provenance"]["source_event_rows_considered"]=3
    elif mutation=="window":
        changed["provenance"]["requested_window"]["since"]="2026-01-01T00:00:00Z"
    elif mutation=="selector":
        changed["selector"]["selection_mode"]="derived_family_candidate"
    else:
        changed["canonical_evidence"][0]["nearby_events_may_be_unrelated"]=False
    inventory(changed)
    assert _proposal_evidence_identity(changed)!=before,mutation
''', tmp_path)
