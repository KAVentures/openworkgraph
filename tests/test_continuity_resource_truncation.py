from mcp_server.continuity import build_continuity_context


def _row(i: int) -> dict:
    return {
        "event_id": f"e{i}",
        "observed_at": f"2026-12-06T10:{i:02d}:00+00:00",
        "app": "Browser",
        "metadata": {"resource_reference": {
            "provider": "jira", "resource_kind": "issue", "host": "acme.atlassian.net",
            "resource_ref": f"owg:r:{i:032x}", "resolution": "observed"}},
    }


def test_bounded_graph_reports_how_many_resources_were_observed():
    context = build_continuity_context([_row(i) for i in range(15)], max_resources=12)
    coverage = context["coverage"]
    assert len(context["resources"]) == 12
    assert coverage["distinct_stable_resources"] == 12
    assert coverage["distinct_stable_resources_observed"] == 15
    assert coverage["resources_truncated"] is True
    assert coverage["older_resources_omitted"] == 3
    # The most recent resources are the ones kept.
    assert {r["resource_ref"] for r in context["resources"]} == {f"owg:r:{i:032x}" for i in range(3, 15)}


def test_untruncated_graph_says_so():
    coverage = build_continuity_context([_row(i) for i in range(4)])["coverage"]
    assert coverage["distinct_stable_resources_observed"] == 4
    assert coverage["resources_truncated"] is False and coverage["older_resources_omitted"] == 0


def test_truncated_graph_tells_the_ai_how_to_reach_older_resources():
    context = build_continuity_context([_row(i) for i in range(15)], max_resources=12)
    guidance = context["omitted_resources_guidance"]
    assert guidance.startswith("3 older observed resource(s)")
    assert "get_workflow_trace" in guidance
    assert "omitted_resources_guidance" not in build_continuity_context([_row(1)])
