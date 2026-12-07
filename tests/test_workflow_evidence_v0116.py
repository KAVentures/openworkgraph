from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[1]


def _execution(execution_id: str, session_id: str, steps: list[str], *, family: str = "family:demo") -> dict:
    return {
        "execution_id": execution_id,
        "actor_kind": "human",
        "family_key": family,
        "family_basis": "structural",
        "started_at": "2026-10-01T10:00:00Z",
        "ended_at": "2026-10-01T10:05:00Z",
        "duration_seconds": 300,
        "outcome_status": "observed_completion",
        "steps": steps,
        "observation_level": "structural",
        "evidence_refs": [],
        "_session_ids": [session_id],
    }


def _event(event_id: str, session_id: str, at: str, event_type: str, app: str, *, metadata: dict | None = None) -> dict:
    return {
        "event_id": event_id,
        "session_id": session_id,
        "observed_at": at,
        "schema_version": "1",
        "actor_id": "human",
        "device_id": "device",
        "sensor_id": "sensor",
        "source": "test",
        "app": app,
        "window_title": app,
        "event_type": event_type,
        "duration_seconds": 30,
        "metadata": metadata or {},
    }


def _install_fixture(monkeypatch: pytest.MonkeyPatch):
    from server import workflow_evidence as module

    executions = [
        _execution("execution:aaaaaaaaaaaaaaaa", "s1", ["surface:gmail", "surface:salesforce", "surface:sheets"]),
        _execution("execution:bbbbbbbbbbbbbbbb", "s2", ["surface:gmail", "surface:salesforce", "surface:sheets"]),
        _execution("execution:cccccccccccccccc", "s3", ["surface:gmail", "surface:slack", "surface:sheets"]),
    ]
    events = [
        _event(
            "e1",
            "s1",
            "2026-10-01T10:00:10Z",
            "focus_span",
            "Gmail",
            metadata={"resource_reference": {"provider": "gmail", "resource_kind": "conversation"}},
        ),
        _event(
            "e2",
            "s1",
            "2026-10-01T10:01:00Z",
            "clipboard_copy",
            "Google Sheets",
            metadata={"clipboard_transfer_id": "t1", "action": "copy"},
        ),
        _event(
            "e3",
            "s1",
            "2026-10-01T10:01:05Z",
            "clipboard_paste",
            "Salesforce",
            metadata={"clipboard_transfer_id": "t1", "action": "paste"},
        ),
        _event("e4", "s2", "2026-10-01T10:00:10Z", "focus_span", "Gmail"),
        _event("e5", "s3", "2026-10-01T10:00:10Z", "focus_span", "Gmail"),
    ]
    monkeypatch.setattr(module, "_load", lambda **_kwargs: list(events))
    monkeypatch.setattr(module, "derive_executions", lambda _raw: list(executions))
    return module


def test_explicit_run_selection_keeps_support_descriptive(monkeypatch: pytest.MonkeyPatch):
    module = _install_fixture(monkeypatch)
    bundle = module.build_workflow_evidence(
        execution_ids=(
            "execution:aaaaaaaaaaaaaaaa,execution:bbbbbbbbbbbbbbbb,"
            "execution:cccccccccccccccc"
        )
    )

    assert bundle["selector"]["selection_mode"] == "explicit_executions"
    assert bundle["selector"]["family_selection_is_ground_truth"] is False
    assert bundle["structural_alignment"]["common_path_claimed"] is False
    assert bundle["interpretation_contract"]["descriptive_not_prescriptive"] is True
    assert bundle["interpretation_contract"]["observed_behavior_is_not_policy"] is True
    assert bundle["interpretation_contract"]["observed_behavior_is_not_permission"] is True
    agent_map = bundle["agent_workflow_map"]
    assert agent_map["selected_execution_count"] == 3
    assert agent_map["observed_sequence_candidates"][0]["observed_step"] == "surface:gmail"
    assert agent_map["business_outcome_verified"] is False
    assert agent_map["execution_permissions_granted"] is False

    high = {row["step"]: row for row in bundle["structural_alignment"]["high_support_steps"]}
    uncommon = {row["step"]: row for row in bundle["structural_alignment"]["less_common_observed_steps"]}
    assert high["surface:gmail"]["support_runs"] == 3
    assert high["surface:salesforce"]["support_runs"] == 2
    assert uncommon["surface:slack"]["support_runs"] == 1
    assert "not a required order" in high["surface:gmail"]["interpretation"]
    variations = {row["step"]: row for row in bundle["structural_alignment"]["observed_variations"]}
    assert variations["surface:slack"]["support_runs"] == 1
    assert variations["surface:slack"]["absent_in_runs"] == 2
    assert len(bundle["structural_alignment"]["structural_sequence_variants"]) == 2


def test_evidence_bundle_preserves_provenance_without_inventing_payloads(monkeypatch: pytest.MonkeyPatch):
    module = _install_fixture(monkeypatch)
    bundle = module.build_workflow_evidence(execution_ids="execution:aaaaaaaaaaaaaaaa")

    assert bundle["provenance"]["source"] == "canonical_local_event_store"
    assert bundle["canonical_evidence_included"] is True
    coverage = bundle["timing"]["per_execution_foreground_coverage"]["runs"][0]
    assert coverage["execution_id"] == "execution:aaaaaaaaaaaaaaaa"
    assert coverage["foreground_union_seconds"] == 30
    assert coverage["uncovered_window_seconds"] == 270
    assert coverage["observed_event_count"] == 3
    assert coverage["coverage_complete"] is False
    returned = bundle["canonical_evidence"][0]
    assert returned["execution_id"] == "execution:aaaaaaaaaaaaaaaa"
    assert all(event["untrusted_observed_data"] is True for event in returned["events"])

    transfers = bundle["data_movement"]["clipboard_transfers"]
    assert len(transfers) == 1
    assert transfers[0]["clipboard_contents_observed"] is False
    assert bundle["data_movement"]["clipboard_contents_captured"] is False
    assert "clipboard values" in bundle["ai_drafting_guidance"]["rules"][5]


def test_family_selection_is_navigation_only(monkeypatch: pytest.MonkeyPatch):
    module = _install_fixture(monkeypatch)
    bundle = module.build_workflow_evidence(family_key="family:demo")
    candidates = module.list_workflow_evidence_candidates(min_runs=2)

    assert bundle["selector"]["selection_mode"] == "derived_family_candidate"
    assert bundle["selector"]["family_selection_is_ground_truth"] is False
    assert candidates["family_grouping_is_navigation_only"] is True
    assert candidates["explicit_execution_selection_supported"] is True
    assert candidates["families"][0]["family_is_ground_truth"] is False
    assert candidates["preferred_navigation"] == "candidate_clusters"
    assert candidates["coarse_families_kept_for_compatibility"] is True
    clusters = candidates["candidate_clusters"]
    assert len(clusters) == 1
    assert clusters[0]["execution_count"] == 2
    assert clusters[0]["execution_ids"] == [
        "execution:aaaaaaaaaaaaaaaa",
        "execution:bbbbbbbbbbbbbbbb",
    ]
    assert clusters[0]["cluster_is_business_workflow_ground_truth"] is False
    variants = candidates["families"][0]["structural_variants"]
    assert sorted(row["execution_count"] for row in variants) == [1, 2]


def test_skill_prompt_preserves_authority_boundary():
    from mcp_server.workflow_evidence_tools import draft_skill_prompt

    prompt = draft_skill_prompt(execution_ids="execution:aaaaaaaaaaaaaaaa")
    lowered = prompt.lower()
    assert "get_workflow_evidence" in prompt
    assert "canonical evidence" in lowered
    assert "never infer policy or permission from repetition" in lowered
    assert "never claim clipboard contents were observed" in lowered
    assert "do not write anything back to live business systems" in lowered


def test_dashboard_exports_through_authenticated_fetch_and_defaults_to_redacted():
    source = (ROOT / "dashboard" / "workflow_evidence.js").read_text(encoding="utf-8")
    assert "await window.__owgAuthReady" in source
    assert "fetch(`/v1/workflow-evidence/export?" in source
    assert "downloadEvidence(index,'redacted')" in source
    assert "Export redacted evidence" in source
    assert "confirm('Export the stored privacy-hardened representation?" in source
    assert "refreshWorkflowEvidence" in source
    assert "setInterval" not in source
    assert "window.location" not in source


def test_history_guard_limits_workflow_evidence_to_current_run_when_history_access_is_off():
    from mcp_server.history_guard import install_history_guard

    calls: list[tuple[str, dict | None]] = []

    def secure_get(path: str, params: dict | None = None):
        if path == "/v1/history/ai-access":
            return {"access": {"mode": "off"}}
        if path == "/v1/capture/status":
            return {"run_started_at": "2026-10-01T12:00:00+00:00"}
        calls.append((path, dict(params or {})))
        return {"ok": True}

    runtime = SimpleNamespace(secure_get=secure_get)
    install_history_guard(runtime)
    runtime.secure_get(
        "/v1/workflow-evidence",
        {"execution_ids": "execution:aaaaaaaaaaaaaaaa", "since": "2026-09-01T00:00:00+00:00"},
    )

    assert calls == [
        (
            "/v1/workflow-evidence",
            {"execution_ids": "execution:aaaaaaaaaaaaaaaa", "since": "2026-10-01T12:00:00+00:00"},
        )
    ]


def test_history_guard_clamps_family_discovery_to_explicit_saved_history_range():
    from mcp_server.history_guard import install_history_guard

    calls: list[tuple[str, dict | None]] = []

    def secure_get(path: str, params: dict | None = None):
        if path == "/v1/history/ai-access":
            return {
                "access": {
                    "mode": "selected_range",
                    "since": "2026-09-28T00:00:00+00:00",
                    "until": "2026-09-30T23:59:59+00:00",
                }
            }
        calls.append((path, dict(params or {})))
        return {"ok": True}

    runtime = SimpleNamespace(secure_get=secure_get)
    install_history_guard(runtime)
    runtime.secure_get(
        "/v1/workflow-evidence/families",
        {"since": "2026-09-01T00:00:00+00:00", "until": "2026-10-01T23:59:59+00:00", "min_runs": 2},
    )

    assert calls == [
        (
            "/v1/workflow-evidence/families",
            {
                "since": "2026-09-28T00:00:00+00:00",
                "until": "2026-09-30T23:59:59+00:00",
                "min_runs": 2,
            },
        )
    ]


def test_transfer_destination_rollup_keeps_source_breakdown_without_hiding_exact_pairs():
    from server.workflow_evidence import _clipboard_by_destination

    exact = [
        {
            "source_surface": "Microsoft Excel",
            "destination_surface": "Internal Pricing Tool",
            "observed_transfer_count": 2,
            "supporting_execution_ids": ["execution:aaaaaaaaaaaaaaaa", "execution:bbbbbbbbbbbbbbbb"],
        },
        {
            "source_surface": "Adobe Acrobat",
            "destination_surface": "Internal Pricing Tool",
            "observed_transfer_count": 2,
            "supporting_execution_ids": ["execution:cccccccccccccccc", "execution:dddddddddddddddd"],
        },
    ]
    rows = _clipboard_by_destination(exact)
    assert len(rows) == 1
    assert rows[0]["destination_surface"] == "Internal Pricing Tool"
    assert rows[0]["observed_transfer_count"] == 4
    assert rows[0]["support_runs"] == 4
    assert rows[0]["clipboard_contents_observed"] is False
    assert rows[0]["source_breakdown"] == [
        {
            "source_surface": "Adobe Acrobat",
            "observed_transfer_count": 2,
            "supporting_execution_ids": ["execution:cccccccccccccccc", "execution:dddddddddddddddd"],
        },
        {
            "source_surface": "Microsoft Excel",
            "observed_transfer_count": 2,
            "supporting_execution_ids": ["execution:aaaaaaaaaaaaaaaa", "execution:bbbbbbbbbbbbbbbb"],
        },
    ]


def test_candidate_projection_reuses_central_readable_agent_steps(monkeypatch):
    from server import agent_execution_traces, procedural_feedback, workflow_evidence

    monkeypatch.setattr(procedural_feedback, "_human_runs", lambda _raw: [])
    monkeypatch.setattr(
        agent_execution_traces,
        "agent_execution_traces",
        lambda *_args, **_kwargs: {
            "executions": [{
                "execution_id": "execution:aaaaaaaaaaaaaaaa",
                "structural_steps": ["Read", "Grep", "Edit", "Bash"],
            }]
        },
    )
    projected = workflow_evidence._candidate_runs(
        [],
        [{
            "execution_id": "execution:aaaaaaaaaaaaaaaa",
            "actor_kind": "agent",
            "steps": [
                "tool:filesystem:tool:4914deadbeef",
                "tool:search:tool:1111deadbeef",
            ],
        }],
    )
    assert projected[0]["semantic_steps"] == ["Read", "Grep", "Edit", "Bash"]
    assert projected[0]["structural_steps"][0].startswith("tool:filesystem:")


def test_gateway_discovery_requires_multi_surface_and_positive_duration(monkeypatch):
    from gateway import workflow_evidence as gw

    seen = {}
    def fake_candidates(**kwargs):
        seen.update(kwargs)
        return {"candidate_clusters": [], "families": [], "returned": 0, "total": 0}
    monkeypatch.setattr(gw, "load_gateway_evidence_window",
                        lambda *_a, **_k: ([], {"source_limit_reached": False}))
    monkeypatch.setattr(gw, "list_workflow_evidence_candidates", fake_candidates)
    result = gw.repeated_workflows(object(), organization_id="org", actor_id="actor")
    assert result["gateway_source_coverage"]["source_limit_reached"] is False
    assert seen["require_multi_surface"] is True
    assert seen["require_nonzero_duration"] is True
    assert seen["rank_by_quality"] is True


def test_filter_and_counter_consistency_for_candidate_clusters(monkeypatch):
    from server import workflow_evidence as module

    rows = [
        {
            "execution_id": "execution:" + "a" * 16,
            "family_key": "family:demo",
            "actor_kind": "human",
            "duration_seconds": 180,
            "steps": ["surface:gmail", "surface:github"],
        },
        {
            "execution_id": "execution:" + "b" * 16,
            "family_key": "family:demo",
            "actor_kind": "human",
            "duration_seconds": 200,
            "steps": ["surface:gmail", "surface:github"],
        },
    ]
    monkeypatch.setattr(module, "derive_executions", lambda *_a, **_k: rows)
    monkeypatch.setattr(module, "_candidate_runs", lambda *_a, **_k: [
        {**row, "structural_steps": row["steps"], "semantic_steps": row["steps"],
         "surface_labels": {"surface:gmail": "Gmail", "surface:github": "GitHub"}}
        for row in rows
    ])

    def candidate(cluster_id, steps, duration):
        return {
            "candidate_cluster_id": cluster_id, "cluster_quality": 0.6,
            "execution_count": 2, "execution_ids": [x["execution_id"] for x in rows],
            "core_structural_steps": steps,
            "median_duration_seconds": duration,
        }

    monkeypatch.setattr(module, "cluster_runs", lambda *_a, **_k: [
        candidate("cluster:multi", ["surface:gmail", "surface:github"], 190),
        candidate("cluster:zero", ["surface:gmail", "surface:github"], 0),
        candidate("cluster:single", ["surface:gmail"], 190),
    ])
    result = module.list_workflow_evidence_candidates(
        _raw_events=[], require_multi_surface=True,
        require_nonzero_duration=True,
    )
    assert result["returned"] == 1
    assert result["total"] == 1
    assert result["candidate_clusters"][0]["candidate_cluster_id"] == "cluster:multi"
    assert result["suppressed_zero_or_single_surface_clusters"] == 2
    assert result["families_total"] == len(result["families"])
    assert result["families"][0]["surface_labels"]["surface:gmail"] == "Gmail"
    assert result["families"][0]["high_support_display_steps"][0] in {"Gmail", "GitHub"}


def test_clipboard_reused_tokens_link_to_preceding_source_only():
    from server import workflow_evidence as module

    def event(identifier, time, action, app, session="s", actor="human", device="device"):
        row = _event(identifier, session, f"2026-10-01T10:00:{time:02d}Z",
                     f"clipboard_{action}", app,
                     metadata={"clipboard_transfer_id": "reused", "action": action})
        row.update(actor_id=actor, device_id=device)
        return row

    rows = [
        event("unmatched", 1, "paste", "Slack"),
        event("a", 2, "copy", "Gmail"),
        event("b", 3, "paste", "Salesforce"),
        event("c", 4, "cut", "Google Sheets"),
        event("d", 5, "paste", "GitHub"),
        event("e", 6, "paste", "Jira"),
        event("other-session", 7, "paste", "Slack", session="other"),
        event("other-device", 8, "paste", "Slack", device="other"),
        event("other-actor", 9, "paste", "Slack", actor="other"),
        event("f", 10, "copy", "Gmail"),
        event("tied-paste", 10, "paste", "Slack"),
        event("g", 11, "paste", "GitHub"),
        event("tie-a", 12, "copy", "Gmail"),
        event("tie-b", 12, "copy", "Slack"),
        event("ambiguous", 13, "paste", "Jira"),
    ]
    # Input ordering must not change directional linkage.
    pairs = {(a["event_id"], b["event_id"])
             for a, b in module._directional_clipboard_pairs(reversed(rows))}
    assert pairs == {("a", "b"), ("c", "d"), ("c", "e"), ("f", "g")}
    summary = module._clipboard_transfers({"execution:aaaaaaaaaaaaaaaa": rows})
    assert sum(row["observed_transfer_count"] for row in summary) == 4
    assert all(row["clipboard_contents_observed"] is False for row in summary)


def test_clipboard_rank_and_bundle_agree_on_direction_and_capture_scope():
    from server import workflow_evidence as module

    def event(identifier, at, kind, app, session="s"):
        return _event(identifier, session, f"2026-10-01T10:00:{at:02d}Z",
                      f"clipboard_{kind}", app,
                      metadata={"clipboard_transfer_id": "token", "action": kind})

    run = _execution("execution:aaaaaaaaaaaaaaaa", "s", ["surface:gmail", "surface:slack"])
    run["_session_ids"] = ["s", "other"]
    for rows in [
        [event("p", 1, "paste", "Slack"), event("c", 2, "copy", "Gmail")],
        [event("c", 1, "copy", "Gmail"), event("p", 1, "paste", "Slack")],
        [event("c", 1, "copy", "Gmail"), event("p", 2, "paste", "Slack", "other")],
        [event("c", 1, "copy", "Gmail"), event("p", 2, "paste", "Slack", "")],
    ]:
        module._rank_clipboard_evidence(rows, [run])
        assert run["cross_surface_clipboard_observed"] is False
        assert module._clipboard_transfers({run["execution_id"]: rows}) == []

    rows = [event("c", 1, "copy", "Gmail"), event("p", 2, "paste", "Slack")]
    module._rank_clipboard_evidence(rows, [run])
    assert run["cross_surface_clipboard_observed"] is True
    assert len(module._clipboard_transfers({run["execution_id"]: rows})) == 1


def test_explicit_workflow_selection_never_silently_drops_requested_runs(monkeypatch):
    module = _install_fixture(monkeypatch)
    ids = 'execution:aaaaaaaaaaaaaaaa,execution:bbbbbbbbbbbbbbbb,execution:cccccccccccccccc'
    original_load = module._load
    monkeypatch.setattr(module, '_load', lambda **_kwargs: pytest.fail('must validate before reading evidence'))
    with pytest.raises(module.WorkflowEvidenceError, match='increase max_runs'):
        module.build_workflow_evidence(execution_ids=ids, max_runs=2)
    monkeypatch.setattr(module, '_load', original_load)
    result = module.build_workflow_evidence(execution_ids=ids, max_runs=3)
    assert result['selector']['selected_execution_count'] == 3
    assert result['selector']['matching_executions_omitted_by_run_limit'] == 0
    assert result['selector']['selection_complete_within_loaded_evidence'] is True
    with pytest.raises(module.WorkflowEvidenceError, match='opaque'):
        module.build_workflow_evidence(execution_ids='execution:zzzzzzzzzzzzzzzz')


def test_family_selection_reports_runs_omitted_from_loaded_evidence(monkeypatch):
    module = _install_fixture(monkeypatch)
    result = module.build_workflow_evidence(family_key='family:demo', max_runs=2)
    selector = result['selector']
    assert selector['selected_execution_count'] == 2
    assert selector['matching_execution_count_in_loaded_evidence'] == 3
    assert selector['matching_executions_omitted_by_run_limit'] == 1
    assert selector['selection_complete_within_loaded_evidence'] is False
    assert result['provenance']['coverage_note']


def test_workflow_evidence_orders_mixed_offset_timestamps_before_event_limit(monkeypatch):
    from server import workflow_evidence as module
    execution = _execution('execution:aaaaaaaaaaaaaaaa', 's1', ['surface:gmail'])
    execution['started_at'] = '2026-10-01T10:00:00Z'
    execution['ended_at'] = '2026-10-01T10:10:00Z'
    events = [
        _event('later', 's1', '2026-10-01T10:05:00Z', 'screen_click', 'Gmail'),
        _event('earlier', 's1', '2026-10-01T12:01:00+02:00', 'screen_click', 'Gmail'),
    ]
    monkeypatch.setattr(module, 'derive_executions', lambda _raw: [execution])
    selected = module._events_for_execution(events, execution)
    assert [row['event_id'] for row in selected] == ['earlier', 'later']
    bundle = module.build_workflow_evidence(execution_ids=execution['execution_id'],
                                            max_events_per_run=1, _raw_events=events)
    canonical = bundle['canonical_evidence'][0]
    assert canonical['events_truncated'] is True
    assert canonical['events'][0]['event_ref'] == module._event_ref('earlier')


def test_workflow_naive_legacy_timestamp_is_utc_independent_of_host_timezone(monkeypatch):
    import os
    import time
    from server import workflow_evidence as module
    if not hasattr(time, 'tzset'):
        pytest.skip('platform does not expose tzset')
    previous = os.environ.get('TZ')
    try:
        monkeypatch.setenv('TZ', 'America/Los_Angeles')
        time.tzset()
        assert module._ts('2026-10-01T10:00:00') == module._ts('2026-10-01T10:00:00Z')
    finally:
        if previous is None:
            monkeypatch.delenv('TZ', raising=False)
        else:
            monkeypatch.setenv('TZ', previous)
        time.tzset()


def test_mixed_offset_agent_run_keeps_identifier_and_returns_its_evidence(monkeypatch):
    from server import procedural_memory, workflow_evidence
    from server.agent_execution_traces import agent_execution_traces
    from shared.agent_evidence import agent_event_to_evidence
    monkeypatch.setattr(procedural_memory, 'candidate_tasks', lambda **_kwargs: {'tasks': []})
    common = {'agent_name':'Agent', 'run_id':'r1', 'trace_id':'t1'}
    raw = [
        agent_event_to_evidence({**common, 'event_id':'start', 'observed_at':'2026-10-01T12:00:00+02:00',
                                 'operation':'run_started', 'status':'running'}),
        agent_event_to_evidence({**common, 'event_id':'tool', 'observed_at':'2026-10-01T10:01:00Z',
                                 'operation':'tool_call', 'status':'success', 'tool_name':'search',
                                 'tool_category':'search'}),
        agent_event_to_evidence({**common, 'event_id':'end', 'observed_at':'2026-10-01T10:02:00Z',
                                 'operation':'run_finished', 'status':'success'}),
    ]
    run = procedural_memory.derive_executions(raw)[0]
    trace = agent_execution_traces(raw)['executions'][0]
    assert run['execution_id'] == trace['execution_id']
    assert run['started_at'] == raw[0]['observed_at']
    assert run['ended_at'] == raw[2]['observed_at']
    assert run['duration_seconds'] == 120.0
    assert run['chronology_ordering'] == 'utc_instant'
    bundle = workflow_evidence.build_workflow_evidence(execution_ids=run['execution_id'], _raw_events=raw)
    canonical = bundle['canonical_evidence'][0]
    assert canonical['observed_event_count'] == 3
    assert [event['event_ref'] for event in canonical['events']] == [workflow_evidence._event_ref(row['event_id']) for row in raw]


def test_single_instant_workflow_drilldown_is_nonempty_and_preserves_scope(monkeypatch):
    from server import workflow_evidence
    from mcp_server.workflow_evidence_tools import register_workflow_evidence_tools
    execution = _execution('execution:aaaaaaaaaaaaaaaa', 's1', ['surface:gmail'])
    execution['ended_at'] = execution['started_at']
    event = _event('e1', 's1', execution['started_at'], 'screen_click', 'Gmail')
    excerpt = workflow_evidence._evidence_excerpt([execution], {execution['execution_id']:[event]}, max_events_per_run=1)[0]
    lookup = excerpt['trace_lookup']
    assert lookup['single_instant_window_expanded'] is True
    assert workflow_evidence._ts(lookup['until']) > workflow_evidence._ts(lookup['since'])

    class FakeMCP:
        def __init__(self):
            self.tools = {}
        def tool(self, **_kwargs):
            def register(func):
                self.tools[func.__name__] = func
                return func
            return register
        def resource(self, *_args, **_kwargs):
            return lambda func: func
        def prompt(self, *_args, **_kwargs):
            return lambda func: func
    calls = []
    class Runtime:
        core = SimpleNamespace(_finish=lambda _name, value: value)
        authorize_tool = staticmethod(lambda _name: None)
        secure_get = staticmethod(lambda _path, params: calls.append(dict(params)) or {'canonical_evidence':[excerpt]})
    mcp = FakeMCP()
    register_workflow_evidence_tools(mcp, Runtime())
    result = mcp.tools['get_workflow_evidence'](execution_ids=execution['execution_id'])
    returned = result['canonical_evidence'][0]['trace_lookup']
    assert returned['scope'] == 'all'
    assert returned['source_permissions_rechecked_on_drilldown'] is True
    assert returned['since'] == execution['started_at']
    assert calls[-1]['source_event_limit'] == 25_000
    mcp.tools['get_workflow_evidence'](execution_ids=execution['execution_id'], source_event_limit=60_000)
    assert calls[-1]['source_event_limit'] == 60_000
    mcp.tools['get_workflow_evidence'](execution_ids=execution['execution_id'], source_event_limit=200_000)
    assert calls[-1]['source_event_limit'] == 100_000


def test_workflow_map_preserves_selected_run_and_excerpt_limits(monkeypatch):
    module = _install_fixture(monkeypatch)
    bundle = module.build_workflow_evidence(family_key='family:demo', max_runs=2,
                                            max_events_per_run=1)
    workflow_map = bundle['agent_workflow_map']
    assert workflow_map['matching_executions_omitted_by_run_limit'] == 1
    assert workflow_map['canonical_evidence_included'] is True
    assert workflow_map['canonical_excerpts_truncated'] == 1
    assert any('omitted matching examples' in q for q in workflow_map['unresolved_questions'])
    assert any('truncated examples' in q for q in workflow_map['unresolved_questions'])


def test_agent_workflow_membership_requires_exact_run_and_keeps_legacy_actor():
    from server import workflow_evidence as module
    execution = _execution('execution:aaaaaaaaaaaaaaaa', 's1', ['tool:search'])
    execution.update(actor_kind='agent', _run_material='agent|agent|legacy-run')
    legacy = _event('agent', 's1', '2026-10-01T10:01:00Z', 'agent_tool_call', 'Agent',
                    metadata={'trace':{'run_id':'legacy-run'}})
    legacy.update(source='agent', actor_id='')
    unrelated = _event('human', 's1', '2026-10-01T10:02:00Z', 'focus_span', 'Editor',
                       metadata={'trace':{'run_id':'legacy-run'}})
    unrelated.update(source='desktop', actor_id='')
    other_run = _event('other', 's1', '2026-10-01T10:03:00Z', 'agent_tool_call', 'Agent',
                       metadata={'trace':{'run_id':'other-run'}})
    other_run.update(source='agent', actor_id='')
    assert [row['event_id'] for row in module._events_for_execution([legacy, unrelated, other_run], execution)] == ['agent']
    execution['_run_material'] = 'malformed'
    assert module._events_for_execution([legacy, unrelated], execution) == []
    excerpt = module._evidence_excerpt([execution], {execution['execution_id']:[]}, max_events_per_run=10)[0]
    assert excerpt['event_membership_basis'] == 'agent_run_identity_unavailable'
    assert excerpt['event_membership_verified'] is False


def test_agent_workflow_identity_handles_delimiters_without_cross_run_join():
    from server import procedural_memory, workflow_evidence
    from shared.agent_evidence import agent_event_to_evidence
    common = {'agent_name':'Agent', 'actor_id':'person|agent', 'run_id':'run|one', 'trace_id':'trace',
              'operation':'tool_call', 'status':'success', 'tool_name':'search', 'tool_category':'search'}
    first = agent_event_to_evidence({**common, 'event_id':'one', 'observed_at':'2026-10-01T10:00:00Z'})
    second = agent_event_to_evidence({**common, 'run_id':'other', 'event_id':'two',
                                      'observed_at':'2026-10-01T10:00:01Z'})
    executions = procedural_memory.derive_executions([first, second], _task_data={'tasks':[]})
    selected = next(row for row in executions if row['_native_run_id'] == 'run|one')
    assert [row['event_id'] for row in workflow_evidence._events_for_execution([first, second], selected)] == ['one']
    assert 'person|agent' not in str(workflow_evidence._public_execution(selected))


def test_ambiguous_execution_ids_never_select_an_arbitrary_run():
    from server import procedural_memory, workflow_evidence
    from shared.agent_evidence import agent_event_to_evidence
    base = {'agent_name':'Agent', 'trace_id':'trace', 'operation':'tool_call',
            'observed_at':'2026-10-01T10:00:00Z', 'status':'success',
            'tool_name':'search', 'tool_category':'search'}
    first = agent_event_to_evidence({**base, 'event_id':'one', 'actor_id':'person|agent', 'run_id':'run'})
    second = agent_event_to_evidence({**base, 'event_id':'two', 'actor_id':'person', 'run_id':'agent|run'})
    runs = procedural_memory.derive_executions([first, second], _task_data={'tasks':[]})
    assert len(runs) == 2 and runs[0]['execution_id'] == runs[1]['execution_id']
    ambiguous = runs[0]['execution_id']
    with pytest.raises(workflow_evidence.WorkflowEvidenceError, match='identity is ambiguous'):
        workflow_evidence._select_executions(runs, family_key='', execution_ids=[ambiguous], max_runs=1)
    with pytest.raises(workflow_evidence.WorkflowEvidenceError, match='identity is ambiguous'):
        workflow_evidence._select_executions(runs, family_key=runs[0]['family_key'], execution_ids=[], max_runs=1)


def test_discovery_excludes_ambiguous_ids_from_support_counts(monkeypatch):
    module = _install_fixture(monkeypatch)
    duplicate = 'execution:aaaaaaaaaaaaaaaa'
    runs = [
        _execution(duplicate, 's1', ['surface:gmail', 'surface:salesforce']),
        _execution(duplicate, 's2', ['surface:gmail', 'surface:salesforce']),
        _execution('execution:bbbbbbbbbbbbbbbb', 's3', ['surface:gmail', 'surface:salesforce']),
        _execution('execution:cccccccccccccccc', 's4', ['surface:gmail', 'surface:salesforce']),
    ]
    monkeypatch.setattr(module, 'derive_executions', lambda _raw: runs)
    result = module.list_workflow_evidence_candidates(min_runs=2)
    assert result['ambiguous_execution_ids_excluded'] == 1
    assert result['ambiguous_executions_excluded'] == 2
    assert result['families'][0]['execution_count'] == 2
    assert duplicate not in str(result['candidate_clusters'])
    assert duplicate not in str(result['families'])


def test_human_workflow_does_not_absorb_agent_events_from_same_session():
    from server import workflow_evidence as module
    execution = _execution('execution:aaaaaaaaaaaaaaaa', 's1', ['surface:gmail'])
    human = _event('human', 's1', '2026-10-01T10:01:00Z', 'screen_click', 'Gmail')
    agent = _event('agent', 's1', '2026-10-01T10:02:00Z', 'agent_tool_call', 'Agent')
    agent['source'] = 'agent'
    legacy_agent = _event('legacy', 's1', '2026-10-01T10:03:00Z', 'agent_tool_call', 'Agent')
    legacy_agent['source'] = 'desktop'
    browser_run = _event('web', 's1', '2026-10-01T10:04:00Z', 'browser_agent_run_started', 'Browser')
    browser_run['source'] = 'browser_extension'
    assert [row['event_id'] for row in module._events_for_execution([human, agent, legacy_agent, browser_run], execution)] == ['human']


def test_workflow_coverage_reports_human_task_cap_even_when_source_is_complete():
    from datetime import datetime, timedelta, timezone
    from server import procedural_memory, workflow_evidence
    base = datetime(2026, 10, 1, tzinfo=timezone.utc)
    raw = [{'event_id':f'e{i}', 'observed_at':(base + timedelta(minutes=5*i)).isoformat(),
            'session_id':'s', 'source':'desktop', 'app':'Gmail', 'event_type':'focus_span',
            'duration_seconds':60, 'metadata':{'activity':{'engaged_seconds':50}}}
           for i in range(251)]
    executions = procedural_memory.derive_executions(raw)
    assert len(executions) == 250
    assert executions.task_coverage['base_tasks_total'] == 251
    bundle = workflow_evidence.build_workflow_evidence(
        execution_ids=executions[0]['execution_id'], _raw_events=raw, source_event_limit=10_000)
    assert bundle['provenance']['source_limit_reached'] is False
    assert bundle['provenance']['human_task_inference_coverage']['additional_tasks_may_be_omitted'] is True
    assert bundle['agent_workflow_map']['human_task_inference_may_have_omitted_examples'] is True
    assert any('task inference limits' in q for q in bundle['agent_workflow_map']['unresolved_questions'])
    discovery = workflow_evidence.list_workflow_evidence_candidates(_raw_events=raw, source_event_limit=10_000)
    assert discovery['source_limit_reached'] is False
    assert discovery['human_task_inference_coverage']['base_tasks_truncated'] is True
    with pytest.raises(workflow_evidence.WorkflowEvidenceError, match='task inference limit was also reached'):
        workflow_evidence.build_workflow_evidence(execution_ids='execution:0000000000000000',
                                                  _raw_events=raw, source_event_limit=10_000)
