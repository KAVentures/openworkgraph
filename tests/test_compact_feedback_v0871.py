from __future__ import annotations

import inspect


def _fixture_payloads():
    overview = {
        "families": [
            {
                "family_key": "human:email.compose_send",
                "actor_kind": "human",
                "family_basis": "canonical_task_family",
                "execution_count": 3,
                "positive_example_count": 3,
                "explicit_failure_count": 0,
                "confidence": "low",
            },
            {
                "family_key": "agent:workflow:abc123",
                "actor_kind": "agent",
                "family_basis": "explicit_workflow_id",
                "execution_count": 2,
                "positive_example_count": 2,
                "explicit_failure_count": 0,
                "confidence": "low",
            },
        ]
    }
    tasks = {
        "tasks": [
            {
                "suggested_label": "Compose and send email",
                "task_family": "email.compose_send",
                "started_at": f"2026-09-26T10:0{i}:00Z",
                "ended_at": f"2026-09-26T10:0{i}:30Z",
            }
            for i in range(3)
        ],
        "patterns": [
            {
                "suggested_label": "Compose and send email",
                "task_family": "email.compose_send",
                "observed_count": 3,
            }
        ],
    }
    summary = {
        "repeated_task_patterns": [
            {
                "suggested_label": "Compose and send email",
                "task_family": "email.compose_send",
                "observed_count": 3,
            }
        ]
    }
    return overview, tasks, summary


def _install_feedback_fakes(monkeypatch):
    from mcp_server import compact

    overview, tasks, summary = _fixture_payloads()
    calls: list[tuple[str, dict]] = []
    monkeypatch.setattr(compact.core, "_begin", lambda _name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda _name, value: value)

    def fake_get(path: str, params: dict | None = None):
        params = dict(params or {})
        calls.append((path, params))
        if path == "/v1/history/ai-access":
            return {"access": {"mode": "off"}, "history_state_fingerprint": "a" * 64}
        if path == "/v1/workflow-evidence/families":
            return {"families": [dict(overview["families"][0], executions=[{"execution_id": "execution:example"}])]}
        if path == "/v1/tasks":
            return tasks
        if path == "/v1/summary":
            return summary
        if path == "/v1/procedural-memory":
            return overview
        if path == "/v1/procedural-memory/readable-feedback":
            return {
                "status": "ok",
                "family_key": params.get("family_key"),
                "step_vocabulary": "privacy_safe_semantic",
                "identity_vocabulary": "legacy_structural_steps_unchanged",
                "valid_semantic_steps": ["Gmail · Open email", "Gmail · Send"],
                "runs": [
                    {
                        "execution_id": f"execution:{i}",
                        "semantic_steps": ["Gmail · Open email", "Gmail · Send"],
                    }
                    for i in range(3)
                ],
                "returned": 3,
                "median_completed_duration_seconds": 30.0,
                "next_steps": {"candidates": [{"step": "Gmail · Open email", "support": 3}]},
                "family_keys_changed": False,
            }
        if path == "/v1/procedural-memory/similar-runs":
            key = params.get("family_key")
            return {
                "family_key": key,
                "runs": [{"execution_id": f"execution:{i}"} for i in range(3)],
                "returned": 3,
            }
        if path == "/v1/procedural-memory/failure-patterns":
            return {"family_key": params.get("family_key"), "patterns": []}
        if path == "/v1/procedural-memory/approval-patterns":
            return {"family_key": params.get("family_key"), "patterns": []}
        if path == "/v1/procedural-memory/next-steps":
            return {"family_key": params.get("family_key"), "candidates": []}
        if path == "/v1/procedural-memory/context-pack":
            return {"family_key": params.get("family_key"), "similar_runs": []}
        if path == "/v1/workflow-trace":
            return {"rows": [], "returned": 0, "has_more": False}
        if path == "/v1/semantic-activity":
            return {"events": []}
        raise AssertionError(f"unexpected path: {path}")

    monkeypatch.setattr(compact.secure_runtime, "secure_get", fake_get)
    return compact, calls


def test_repeated_workflow_key_feeds_feedback_loop(monkeypatch):
    compact, _calls = _install_feedback_fakes(monkeypatch)

    repeated = compact.find_repeated_workflows(task_family="email.compose_send")
    assert repeated["families"][0]["execution_count"] == 3
    assert repeated["families"][0]["family_key"] == "human:email.compose_send"
    assert "patterns" not in repeated
    assert "examples" not in repeated

    feedback = compact.how_did_similar_runs_go(
        family_key=repeated["families"][0]["family_key"]
    )
    assert feedback["status"] == "ok"
    assert feedback["family_key"] == "human:email.compose_send"
    assert feedback["resolution_method"] == "exact_family_key"
    assert feedback["similar_prior_runs"]["returned"] == 3
    assert feedback["similar_prior_runs"]["step_vocabulary"] == "privacy_safe_semantic"


def test_feedback_accepts_bare_canonical_human_family_without_guessing_agent(monkeypatch):
    compact, _calls = _install_feedback_fakes(monkeypatch)

    result = compact.how_did_similar_runs_go(family_key="email.compose_send")
    assert result["status"] == "ok"
    assert result["family_key"] == "human:email.compose_send"
    assert result["resolution_method"] == "canonical_human_task_family"

    unknown = compact.how_did_similar_runs_go(family_key="missing.workflow")
    assert unknown["status"] == "unknown_family_key"
    assert unknown["resolved_family_keys"] == []
    assert {x["family_key"] for x in unknown["available_families"]} == {
        "human:email.compose_send",
        "agent:workflow:abc123",
    }


def test_feedback_without_family_key_never_validation_errors(monkeypatch):
    compact, _calls = _install_feedback_fakes(monkeypatch)

    result = compact.how_did_similar_runs_go()
    assert result["status"] == "ok"
    assert result["family_key"] == "human:email.compose_send"
    assert result["resolution_method"] == "current_task_exact_match"


def test_feedback_without_family_key_returns_selection_when_current_family_is_ambiguous(monkeypatch):
    compact, _calls = _install_feedback_fakes(monkeypatch)
    original_get = compact.secure_runtime.secure_get

    def ambiguous_get(path: str, params: dict | None = None):
        if path == "/v1/tasks" and (params or {}).get("scope") == "current":
            return {
                "tasks": [
                    {"task_family": "email.compose_send"},
                    {"task_family": "email.reply"},
                ]
            }
        if path == "/v1/procedural-memory":
            return {
                "families": [
                    {"family_key": "human:email.compose_send", "actor_kind": "human", "execution_count": 3},
                    {"family_key": "human:email.reply", "actor_kind": "human", "execution_count": 2},
                ]
            }
        return original_get(path, params)

    monkeypatch.setattr(compact.secure_runtime, "secure_get", ambiguous_get)
    result = compact.how_did_similar_runs_go()
    assert result["status"] == "family_selection_required"
    assert result["resolved_family_keys"] == []
    assert len(result["available_families"]) == 2


def test_compact_overview_stays_small_and_canonical_trace_defaults_to_25_visits(monkeypatch):
    compact, calls = _install_feedback_fakes(monkeypatch)

    overview = compact.get_current_work_context()
    assert sum(path == "/v1/history/ai-access" for path, _ in calls) == 3
    trace_call = next(params for path, params in calls if path == "/v1/workflow-trace")
    semantic_call = next(params for path, params in calls if path == "/v1/semantic-activity")
    assert trace_call["limit"] == 6
    assert semantic_call["limit"] == 6
    assert overview["overview_is_derived"] is True
    assert overview["authoritative"] is False
    assert overview["canonical_evidence_tool"] == "get_workflow_trace"
    assert set(overview["derived_sections"]) == {"task_hints", "repeated_patterns", "semantic_activity"}
    # Existing convenience fields remain present for backwards compatibility.
    assert "task_hints" in overview and "repeated_patterns" in overview and "semantic_activity" in overview

    calls.clear()
    compact.get_workflow_trace()
    assert calls[0][1]["limit"] == 25  # visits; each merges many recorded rows

    calls.clear()
    compact.get_workflow_trace(limit=37)
    assert calls[0][1]["limit"] == 37


def test_compact_context_contract_is_evidence_first():
    from mcp_server import compact

    trace_doc = inspect.getdoc(compact.get_workflow_trace) or ""
    overview_doc = inspect.getdoc(compact.get_current_work_context) or ""
    model = compact.data_model()

    assert "Use this first" in trace_doc
    assert "primary Context MCP" in trace_doc
    assert "Use get_workflow_trace first" in overview_doc
    assert "optional compact derived overview" in overview_doc
    assert "Use get_workflow_trace first" in model
    assert "get_current_work_context is an optional" in model
    assert "Use get_current_work_context first" not in model


def test_feedback_and_task_context_tool_descriptions_explain_inputs():
    from mcp_server import compact

    feedback_doc = inspect.getdoc(compact.how_did_similar_runs_go) or ""
    context_doc = inspect.getdoc(compact.get_task_context) or ""
    assert "find_repeated_workflows" in feedback_doc
    assert "family_key" in feedback_doc
    assert "Gmail · Open email" in feedback_doc
    assert "Legacy structural tokens" in feedback_doc
    assert "family_key" in context_doc
    assert "task_family" in context_doc
    assert "structural step" in context_doc


def test_find_repeated_workflows_default_payload_stays_chatgpt_sized(monkeypatch):
    import json
    from mcp_server import compact

    monkeypatch.setattr(compact.core, "_begin", lambda _name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda _name, value: value)

    families = []
    clusters = []
    for i in range(20):
        family = f"human:family.{i}"
        executions = [
            {"execution_id": f"execution:{i:02x}{j:014x}", "started_at": "2026-10-06T09:00:00Z"}
            for j in range(20)
        ]
        families.append({
            "family_key": family,
            "execution_count": 20,
            "high_support_structural_steps": [f"surface:{i}:{j}" for j in range(16)],
            "median_execution_duration_seconds": 123.4,
            "executions": executions,
        })
        clusters.append({
            "candidate_cluster_id": f"cluster:{i:016x}",
            "execution_count": 20,
            "core_steps": [f"Readable App {i} · Step {j}" for j in range(12)],
            "observed_variations": [
                {
                    "step": f"Readable App {i} · Optional {j}",
                    "support_runs": 5,
                    "runs_total": 20,
                    "support_fraction": 0.25,
                    "absent_in_runs": 15,
                    "variation_only": True,
                }
                for j in range(8)
            ],
            "exact_variant_count": 3,
            "coarse_family_keys": [family],
            "median_duration_seconds": 123.4,
            "first_observed_at": "2026-10-01T09:00:00Z",
            "last_observed_at": "2026-10-06T09:00:00Z",
            "execution_ids": [row["execution_id"] for row in executions],
        })

    monkeypatch.setattr(
        compact.secure_runtime,
        "secure_get",
        lambda path, _params=None: {
            "families": families,
            "candidate_clusters": clusters,
        } if path == "/v1/workflow-evidence/families" else {},
    )

    result = compact.find_repeated_workflows()
    encoded = json.dumps(result, separators=(",", ":")).encode("utf-8")
    assert len(encoded) < 25_000
    assert result["returned"] == 8
    assert result["legacy_detail_included"] is False
    assert "procedural_families" not in result
    assert "automation_candidates" not in result
    assert "patterns" not in result
    assert "examples" not in result
    assert len(result["candidate_clusters"][0]["execution_ids"]) == 10
    assert len(result["candidate_clusters"][0]["variations"]) == 6


def test_find_repeated_workflows_legacy_projection_is_explicit_opt_in(monkeypatch):
    from mcp_server import compact

    monkeypatch.setattr(compact.core, "_begin", lambda _name: None)
    monkeypatch.setattr(compact.core, "_finish", lambda _name, value: value)
    payload = {
        "families": [{
            "family_key": "human:email.compose_send",
            "execution_count": 2,
            "high_support_structural_steps": ["surface:gmail"],
            "median_execution_duration_seconds": 10,
            "executions": [{"execution_id": "execution:aaaaaaaaaaaaaaaa"}],
        }],
        "candidate_clusters": [],
    }
    monkeypatch.setattr(
        compact.secure_runtime,
        "secure_get",
        lambda path, _params=None: payload if path == "/v1/workflow-evidence/families" else {},
    )

    result = compact.find_repeated_workflows(include_legacy=True)
    assert result["legacy_detail_included"] is True
    assert result["patterns"][0]["family_key"] == "human:email.compose_send"
    assert result["examples"][0]["execution_id"] == "execution:aaaaaaaaaaaaaaaa"
    assert result["procedural_families"][0]["family_key"] == "human:email.compose_send"
