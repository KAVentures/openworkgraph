"""Ideas from external AI proposals re-run the structural review and keep digests only."""
import json
from copy import deepcopy

import pytest

from server import automation_pipeline as pipeline
from shared.external_ai_proposal import digest
from test_external_ai_proposal import evidence, proposal


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "DATA_DIR", tmp_path)


def test_reviewed_proposal_becomes_idea_with_digests_only():
    b = evidence()
    idea = pipeline.create_from_proposal({"title": "Invoice follow-up", "evidence": b,
                                          "evidence_sha256": digest(b), "proposal": proposal(b)})
    assert idea["state"] == "idea" and idea["source"]["kind"] == "external_ai_proposal"
    assert idea["description"] == "Goal PRIVATE"
    review = idea["proposal_review"]
    assert review["distinct_cited_event_occurrences"] == 1 and review["semantic_claims_verified"] is False
    assert review["human_review_required"] is True and idea["execution_authorized"] is False
    stored = json.dumps(pipeline.get(idea["idea_id"]))
    assert "Question PRIVATE" not in stored and "metadata" not in stored


@pytest.mark.parametrize("mutate", [
    lambda body: body.update(evidence_sha256="0" * 64),
    lambda body: body["proposal"]["sections"]["goal"][0]["citations"][0].update(event_ref="event:" + "c" * 16),
    lambda body: body.update(review={"schema_and_citation_membership_validated": True}),
    lambda body: body.pop("title"),
])
def test_unreviewable_or_asserted_proposals_are_refused(mutate):
    b = evidence()
    body = {"title": "t", "evidence": b, "evidence_sha256": digest(b), "proposal": deepcopy(proposal(b))}
    mutate(body)
    with pytest.raises(pipeline.PipelineError):
        pipeline.create_from_proposal(body)
    with pipeline.closing(pipeline._connect()) as conn:
        assert conn.execute("SELECT count(*) FROM ideas").fetchone()[0] == 0


def test_from_proposal_route_requires_dashboard_and_accepts_large_body(monkeypatch):
    from fastapi.testclient import TestClient
    from server.secure_app import app
    from server import local_auth
    b = evidence()
    body = {"title": "Route idea", "evidence": b, "evidence_sha256": digest(b), "proposal": proposal(b)}
    body["evidence"]["padding"] = "x" * 40_000  # above the 32 KiB limit of other pipeline routes
    body["evidence_sha256"] = digest(body["evidence"])
    body["proposal"]["evidence_sha256"] = body["evidence_sha256"]
    with TestClient(app) as client:
        url = "/v1/automation-pipeline/from-proposal"
        assert client.post(url, json=body).status_code in (401, 403)
        h = {"Authorization": "OWG-Session " + local_auth.create_dashboard_session()}
        ok = client.post(url, json=body, headers=h)
        assert ok.status_code == 200, ok.text
        assert ok.json()["source"]["kind"] == "external_ai_proposal"
        assert client.post(url, json={**body, "evidence_sha256": "0" * 64}, headers=h).status_code == 422


def test_saved_mcp_tool_result_is_accepted_and_a_wrong_file_says_what_to_choose():
    """A proposal written over MCP is pinned to the MCP result, not to a later dashboard export."""
    b = evidence()
    # The tool adds these two keys after computing the pin (evidence_pin_excludes).
    saved = {**b, "proposal_request": {"evidence_sha256": digest(b)}, "mcp_tool_semantics": {"x": True}}
    body = {"title": "Over MCP", "evidence": saved, "evidence_sha256": digest(b), "proposal": proposal(b)}
    idea = pipeline.create_from_proposal(body)
    assert idea["proposal_review"]["evidence_sha256"] == digest(b)

    # Any other difference still fails the pin, and the refusal says which file is needed.
    for other in ({**saved, "detail_level": "full"}, {**b, "detail_level": "full"}, {**b, "mcp_tool_semantics": {}}):
        with pytest.raises(pipeline.PipelineError, match="saved get_workflow_evidence result"):
            pipeline.create_from_proposal({**body, "evidence": other})
