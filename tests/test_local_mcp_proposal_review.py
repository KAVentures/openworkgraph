"""Local MCP get_workflow_evidence proposal round trip on the fetched local bundle."""
import json
from types import SimpleNamespace

import pytest

from mcp_server import workflow_evidence_tools
from shared.external_ai_proposal import digest
from test_external_ai_proposal import evidence, proposal


class _FakeMCP:
    def __init__(self):
        self.tools = {}

    def tool(self, **_kw):
        def deco(fn):
            self.tools[fn.__name__] = fn
            return fn
        return deco

    def resource(self, *_a, **_kw):
        return lambda fn: fn

    def prompt(self, *_a, **_kw):
        return lambda fn: fn


def _tools(bundle, calls):
    runtime = SimpleNamespace(
        authorize_tool=lambda _name: None,
        secure_get=lambda path, params=None: calls.append((path, dict(params or {}))) or json.loads(json.dumps(bundle)),
        core=SimpleNamespace(_finish=lambda _name, result: result),
    )
    fake = _FakeMCP()
    workflow_evidence_tools.register_workflow_evidence_tools(fake, runtime)
    return fake.tools["get_workflow_evidence"]


def test_local_mcp_proposal_request_and_review():
    bundle, calls = evidence(), []
    get = _tools(bundle, calls)
    got = get(execution_ids="run-a,run-b", include_proposal_request=True)
    assert got["proposal_request"]["evidence_sha256"] == digest(bundle)
    review = get(execution_ids="run-a,run-b", proposal_json=json.dumps(proposal(bundle)), evidence_sha256=digest(bundle))
    assert review["distinct_cited_event_occurrences"] == 1 and review["execution_authorized"] is False
    bad = proposal(bundle)
    bad["sections"]["goal"][0]["citations"][0]["event_ref"] = "event:" + "c" * 16
    with pytest.raises(ValueError, match="refused"):
        get(execution_ids="run-a,run-b", proposal_json=json.dumps(bad), evidence_sha256=digest(bundle))
    with pytest.raises(ValueError, match="explicit execution_ids"):
        get(include_proposal_request=True)
    plain = get(execution_ids="run-a")
    assert "proposal_request" not in plain
