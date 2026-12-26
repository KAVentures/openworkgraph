# Mandatory local module inventory

Generated from `server/core_module_registry.py`. Do not edit by hand.
Mandatory recovery and security groups are not optional disable targets.
This is an exact route inventory, not an authorization or semantic-overlap audit.
Regenerate: `python -m server.core_module_registry --write`.

23 groups; 342 method/path pairs.

Composition tests: [tests/test_core_module_registry.py](../tests/test_core_module_registry.py).

## agent-ingestion

- Source: [server/agent_routes.py](../server/agent_routes.py)
- Exact HTTP method/path pairs: 7
- Startup disable: not supported

- `POST /agent-ingest/v1/events`
- `POST /agent-ingest/v1/otel`
- `POST /agent-ingest/v1/codex-otel`
- `POST /agent-ingest/v1/claude-otel`
- `POST /agent-ingest/otlp/{source}/{token}/v1/{signal}`
- `GET /v1/agent-telemetry/diagnostics`
- `GET /v1/agent-workflows`

## procedural-memory

- Source: [server/procedural_memory_routes.py](../server/procedural_memory_routes.py)
- Exact HTTP method/path pairs: 7
- Startup disable: not supported

- `GET /v1/procedural-memory`
- `GET /v1/procedural-memory/similar-runs`
- `GET /v1/procedural-memory/failure-patterns`
- `GET /v1/procedural-memory/next-steps`
- `GET /v1/procedural-memory/approval-patterns`
- `GET /v1/procedural-memory/context-pack`
- `GET /v1/procedural-memory/readable-feedback`

## declared-policy

- Source: [server/declared_policy_routes.py](../server/declared_policy_routes.py)
- Exact HTTP method/path pairs: 4
- Startup disable: not supported

- `GET /v1/declared-policies`
- `GET /v1/declared-policies/source-drift`
- `GET /v1/declared-policies/compare`
- `GET /v1/procedural-memory/governed-context-pack`

## task-context

- Source: [server/task_context_routes.py](../server/task_context_routes.py)
- Exact HTTP method/path pairs: 1
- Startup disable: not supported

- `GET /v1/task-context`

## context-execution

- Source: [server/context_execution_routes.py](../server/context_execution_routes.py)
- Exact HTTP method/path pairs: 1
- Startup disable: not supported

- `GET /v1/task-context/executions`

## agent-execution-trace

- Source: [server/agent_execution_trace_routes.py](../server/agent_execution_trace_routes.py)
- Exact HTTP method/path pairs: 8
- Startup disable: not supported

- `GET /v1/agent-execution-traces`
- `GET /v1/browser-ai-runs`
- `GET /native-shadow-review.js`
- `GET /v1/native-shadow-review/snapshot`
- `POST /v1/native-shadow-review/review`
- `GET /native-shadow-roster.js`
- `POST /v1/native-shadow-roster/freeze`
- `POST /v1/native-shadow-roster/review`

## context-outcome

- Source: [server/context_outcome_routes.py](../server/context_outcome_routes.py)
- Exact HTTP method/path pairs: 1
- Startup disable: not supported

- `GET /v1/task-context/outcome-associations`

## shadow-enforcement

- Source: [server/shadow_enforcement_routes.py](../server/shadow_enforcement_routes.py)
- Exact HTTP method/path pairs: 1
- Startup disable: not supported

- `GET /v1/shadow-enforcement/outcome-associations`

## policy-action

- Source: [server/policy_action_routes.py](../server/policy_action_routes.py)
- Exact HTTP method/path pairs: 1
- Startup disable: not supported

- `POST /v1/declared-policies/action-advisory`

## policy-guard

- Source: [server/policy_guard_routes.py](../server/policy_guard_routes.py)
- Exact HTTP method/path pairs: 1
- Startup disable: not supported

- `POST /policy-guard/v1/action-advisory`

## workflow-evidence

- Source: [server/workflow_evidence_routes.py](../server/workflow_evidence_routes.py)
- Exact HTTP method/path pairs: 88
- Startup disable: not supported

- `GET /process-mining.js`
- `GET /process-csv-mapping.js`
- `GET /process-case-join.js`
- `GET /workflow-groupings.js`
- `GET /opportunity-review.js`
- `GET /process-decisions.js`
- `GET /process-designer.js`
- `POST /v1/process-mining/preview`
- `POST /v1/process-mining/datasets`
- `GET /v1/process-mining/datasets`
- `GET /v1/process-mining/datasets/report`
- `GET /v1/process-mining/datasets/cases`
- `GET /v1/process-mining/datasets/cohort`
- `GET /v1/process-mining/datasets/compare`
- `POST /v1/process-mining/datasets/cohorts/compare`
- `GET /v1/process-mining/datasets/events`
- `POST /v1/process-mining/datasets/forget`
- `GET /process-graph.js`
- `GET /agent-starter.js`
- `POST /v1/process-design/starter`
- `GET /agent-preflight.js`
- `POST /v1/process-design/preflight`
- `GET /v1/record-graph/state-receipt`
- `GET /v1/record-graph/operation-receipt`
- `GET /v1/case-context`
- `GET /v1/record-graph`
- `GET /v1/workflow-evidence/families`
- `GET /v1/workflow-evidence/briefing`
- `POST /v1/learning-access/ask`
- `POST /v1/setting-change/ask`
- `POST /v1/learning-access/open`
- `GET /learning-access`
- `GET /learning-access.js`
- `POST /learning-access/question`
- `POST /learning-access/answer`
- `GET /v1/workflow-evidence`
- `GET /v1/workflow-evidence/export`
- `POST /v1/workflow-evidence/proposal-review`
- `GET /v1/workflow-knowledge`
- `POST /v1/workflow-knowledge`
- `POST /v1/workflow-knowledge/rule`
- `GET /saved-knowledge.js`
- `POST /v1/workflow-knowledge/forget`
- `GET /v1/job-freedom`
- `POST /v1/job-freedom/result`
- `GET /v1/job-freedom/look-again`
- `POST /v1/job-freedom/notes`
- `POST /v1/job-freedom/level`
- `GET /v1/workflow-evidence/event-log/source`
- `POST /v1/workflow-evidence/event-log/observations`
- `POST /v1/workflow-evidence/event-log/recheck`
- `POST /v1/workflow-evidence/event-log/preview`
- `POST /v1/workflow-evidence/event-log/create`
- `GET /v1/workflow-groupings`
- `GET /v1/workflow-groupings/revision`
- `GET /v1/workflow-groupings/history`
- `POST /v1/workflow-groupings`
- `POST /v1/workflow-groupings/move`
- `POST /v1/workflow-groupings/forget`
- `GET /process-catalog.js`
- `POST /v1/process-catalog/import-bpmn`
- `POST /v1/process-catalog/import-bpmn/inspect`
- `POST /v1/process-catalog/import-dmn`
- `POST /v1/process-catalog/import-dmn/inspect`
- `POST /v1/process-catalog/import-dmn/batch`
- `GET /process-decision-editor.js`
- `GET /process-catalog-workforce.js`
- `GET /process-rule-editor.js`
- `POST /v1/process-catalog/check-rules`
- `POST /v1/process-catalog/check-current-source-rules`
- `GET /v1/process-catalog`
- `POST /v1/process-catalog/policy-regression`
- `POST /v1/process-catalog`
- `GET /v1/process-catalog/decision-domain/suggestions`
- `POST /v1/process-catalog/decision-domain`
- `POST /v1/process-catalog/decision-domain/compare`
- `GET /v1/process-catalog/revision`
- `GET /v1/process-catalog/token-assurance`
- `GET /v1/process-catalog/history`
- `GET /v1/process-catalog/policy-impact`
- `GET /v1/process-catalog/export`
- `GET /v1/process-catalog/prerequisites`
- `POST /v1/process-catalog/prerequisites`
- `POST /v1/process-catalog/forget`
- `GET /v1/process-catalog/agent-project`
- `GET /v1/semantic-linker`
- `PUT /v1/semantic-linker`
- `POST /v1/process-catalog/clarify`

## process-policy-window

- Source: [server/process_policy_window_routes.py](../server/process_policy_window_routes.py)
- Exact HTTP method/path pairs: 2
- Startup disable: not supported

- `GET /policy-window-review.js`
- `POST /v1/process-catalog/clarify/effective-window-review`

## workflow-policy-review

- Source: [server/workflow_evidence_routes.py](../server/workflow_evidence_routes.py)
- Exact HTTP method/path pairs: 15
- Startup disable: not supported

- `POST /v1/process-catalog/clarify/effective-timeline`
- `POST /v1/process-catalog/clarify/effective-date-review`
- `POST /v1/process-catalog/clarify/source-revision-review`
- `POST /v1/process-catalog/clarify/decide`
- `GET /v1/process-catalog/clarify/decisions`
- `GET /v1/process-catalog/rule-library`
- `GET /v1/process-catalog/rule-library/set`
- `POST /v1/process-catalog/rule-library`
- `POST /v1/process-catalog/rule-library/link`
- `POST /v1/process-catalog/rule-library/upgrade-review`
- `GET /v1/process-catalog/rule-library/drift`
- `GET /v1/process-catalog/opportunities`
- `POST /v1/process-catalog/shadow-review`
- `POST /v1/process-catalog/check-outcome`
- `POST /v1/event-logs/{log_id}/process-conformance`

## local-source

- Source: [server/local_source_routes.py](../server/local_source_routes.py)
- Exact HTTP method/path pairs: 16
- Startup disable: not supported

- `GET /v1/local-source/stripe`
- `POST /v1/local-source/stripe`
- `DELETE /v1/local-source/stripe`
- `GET /v1/process-mining/jira-case`
- `POST /v1/process-mining/jira-selected-cases`
- `POST /v1/process-mining/github-selected-cases`
- `POST /v1/process-mining/zendesk-selected-cases`
- `POST /v1/process-mining/stripe-selected-invoices`
- `GET /v1/open-work/stripe-preview`
- `GET /v1/open-work/stripe-preview/case`
- `GET /v1/open-work/github-preview`
- `GET /v1/local-open-work/mcp-tools`
- `POST /v1/local-open-work/mcp-tools`
- `GET /v1/open-work/reviews`
- `POST /v1/open-work/reviews`
- `DELETE /v1/open-work/reviews/{work_item_ref}`

## retained-jira

- Source: [server/jira_retained_routes.py](../server/jira_retained_routes.py)
- Exact HTTP method/path pairs: 6
- Startup disable: not supported

- `GET /v1/event-log-sources/jira`
- `POST /v1/event-log-sources/jira`
- `POST /v1/event-log-sources/jira/{profile_id}/run`
- `POST /v1/event-log-sources/jira/{profile_id}/credential`
- `POST /v1/event-log-sources/jira/{profile_id}/enabled`
- `DELETE /v1/event-log-sources/jira/{profile_id}`

## local-scheduler

- Source: [server/local_scheduler_routes.py](../server/local_scheduler_routes.py)
- Exact HTTP method/path pairs: 13
- Startup disable: not supported

- `GET /v1/schedules`
- `POST /v1/schedules`
- `POST /v1/schedules/update`
- `POST /v1/schedules/delete`
- `GET /v1/schedules/signal-delivery-portfolio`
- `POST /v1/schedules/signal-delivery-portfolio/pause-all`
- `POST /v1/schedules/signal-delivery-portfolio/dismiss-batch`
- `GET /v1/schedules/signal-delivery/{log_id}`
- `POST /v1/schedules/signal-delivery/{log_id}`
- `POST /v1/schedules/signal-delivery/{log_id}/resume`
- `POST /v1/schedules/signal-delivery/{log_id}/pause`
- `POST /v1/schedules/signal-delivery/{log_id}/dismiss`
- `POST /v1/schedules/signal-delivery/{log_id}/remove`

## open-work-handoff

- Source: [server/open_work_handoff_routes.py](../server/open_work_handoff_routes.py)
- Exact HTTP method/path pairs: 17
- Startup disable: not supported

- `GET /v1/open-work/dispatch`
- `POST /v1/open-work/dispatch/settings`
- `POST /v1/open-work/dispatch/offers`
- `POST /v1/open-work/dispatch/offers/withdraw`
- `POST /v1/open-work/dispatch/offers/acknowledge`
- `GET /v1/open-work/dispatch/agent`
- `POST /v1/open-work/dispatch/agent/claim`
- `POST /v1/open-work/dispatch/agent/release`
- `POST /v1/open-work/dispatch/agent/report`
- `GET /v1/open-work/dispatch/grants`
- `POST /v1/open-work/dispatch/grants`
- `POST /v1/open-work/dispatch/grants/revoke`
- `GET /v1/open-work/dispatch/granted`
- `POST /v1/open-work/dispatch/granted/claim`
- `POST /v1/open-work/dispatch/granted/release`
- `POST /v1/open-work/dispatch/granted/report`
- `GET /v1/open-work/dispatch/granted/case-context`

## connector-oauth

- Source: [server/connector_oauth_routes.py](../server/connector_oauth_routes.py)
- Exact HTTP method/path pairs: 4
- Startup disable: not supported

- `GET /v1/connector-oauth`
- `POST /v1/connector-oauth/begin`
- `POST /v1/connector-oauth/disconnect`
- `GET /v1/connector-oauth/callback`

## enterprise-connectors

- Source: [server/enterprise_connector_routes.py](../server/enterprise_connector_routes.py)
- Exact HTTP method/path pairs: 67
- Startup disable: not supported

- `GET /enterprise-connectors`
- `GET /enterprise-connectors.js`
- `GET /v1/enterprise-connectors`
- `GET /v1/enterprise-connectors/rest`
- `POST /v1/enterprise-connectors/rest`
- `GET /v1/enterprise-connectors/sql/catalog`
- `POST /v1/enterprise-connectors/sql`
- `GET /v1/enterprise-connectors/bigquery/catalog`
- `POST /v1/enterprise-connectors/bigquery`
- `GET /v1/enterprise-connectors/oracle_fusion/catalog`
- `POST /v1/enterprise-connectors/oracle_fusion`
- `GET /v1/enterprise-connectors/workday/catalog`
- `POST /v1/enterprise-connectors/workday`
- `GET /v1/enterprise-connectors/netsuite/catalog`
- `POST /v1/enterprise-connectors/netsuite`
- `GET /v1/enterprise-connectors/snowflake/catalog`
- `POST /v1/enterprise-connectors/snowflake`
- `GET /v1/enterprise-connectors/databricks/catalog`
- `POST /v1/enterprise-connectors/databricks`
- `GET /v1/enterprise-connectors/hubspot/catalog`
- `POST /v1/enterprise-connectors/hubspot`
- `GET /v1/enterprise-connectors/dataverse/catalog`
- `POST /v1/enterprise-connectors/dataverse`
- `GET /v1/enterprise-connectors/sap/catalog`
- `POST /v1/enterprise-connectors/sap`
- `POST /v1/enterprise-connectors/servicenow`
- `POST /v1/enterprise-connectors/salesforce`
- `POST /v1/enterprise-connectors/slack`
- `POST /v1/enterprise-connectors/google`
- `POST /v1/enterprise-connectors/rest/{profile_id}/rotate-credential`
- `POST /v1/enterprise-connectors/rest/{profile_id}/run`
- `POST /v1/enterprise-connectors/rest/{profile_id}/state`
- `POST /v1/enterprise-connectors/rest/{profile_id}/remove`
- `GET /v1/enterprise-connectors/tuning`
- `POST /v1/enterprise-connectors/tuning/preview`
- `POST /v1/enterprise-connectors/tuning/apply`
- `GET /v1/enterprise-connectors/run-history`
- `GET /v1/enterprise-connectors/onboarding`
- `GET /v1/enterprise-connectors/integrity`
- `POST /v1/enterprise-connectors/integrity/preview`
- `POST /v1/enterprise-connectors/integrity/apply`
- `POST /v1/enterprise-connectors/zendesk`
- `GET /v1/enterprise-connectors/coverage`
- `POST /v1/enterprise-connectors/coverage/review`
- `GET /v1/enterprise-connectors/case-exclusions`
- `POST /v1/enterprise-connectors/case-exclusions/preview`
- `POST /v1/enterprise-connectors/case-exclusions/apply`
- `POST /v1/enterprise-connectors/rest/{profile_id}/historical-preview`
- `POST /v1/enterprise-connectors/rest/{profile_id}/historical-execute`
- `POST /v1/enterprise-connectors/rest/{profile_id}/historical-reconcile`
- `GET /v1/enterprise-connectors/service-levels`
- `POST /v1/enterprise-connectors/service-levels/save`
- `POST /v1/enterprise-connectors/service-levels/evaluate`
- `POST /v1/enterprise-connectors/service-levels/acknowledge`
- `GET /v1/enterprise-connectors/catchup`
- `POST /v1/enterprise-connectors/catchup/preview`
- `POST /v1/enterprise-connectors/catchup/execute`
- `GET /v1/enterprise-connectors/routine-reconciliation`
- `POST /v1/enterprise-connectors/routine-reconciliation/preview`
- `POST /v1/enterprise-connectors/routine-reconciliation/apply`
- `GET /v1/enterprise-connectors/routine-reconciliation/{profile_id}/receipts`
- `GET /enterprise-bundle-import`
- `GET /enterprise-bundle-import.js`
- `GET /v1/enterprise-connectors/bundle-import`
- `GET /v1/enterprise-connectors/bundle-import/{log_id}/receipts`
- `POST /v1/enterprise-connectors/bundle-import/preview`
- `POST /v1/enterprise-connectors/bundle-import/retain`

## open-work-declarations

- Source: [server/open_work_declaration_routes.py](../server/open_work_declaration_routes.py)
- Exact HTTP method/path pairs: 53
- Startup disable: not supported

- `GET /open_work_dependencies.js`
- `GET /v1/open-work/declarations`
- `GET /v1/open-work/declarations/graph`
- `POST /v1/open-work/declarations/impact`
- `POST /v1/open-work/declarations/dossier`
- `POST /v1/open-work/declarations/dependency-status`
- `POST /v1/open-work/declarations/evidence-graph`
- `POST /v1/open-work/declarations/portfolio-status`
- `POST /v1/open-work/declarations/status-checkpoint`
- `POST /v1/open-work/declarations/operation-link`
- `POST /v1/open-work/declarations/verify-operation`
- `POST /v1/open-work/declarations/dependency-operations`
- `POST /v1/open-work/declarations/batch-revision-impact`
- `POST /v1/open-work/declarations/batch-revision`
- `POST /v1/open-work/declarations/batch`
- `POST /v1/open-work/declarations`
- `DELETE /v1/open-work/declarations`
- `POST /v1/open-work/declarations/operation-timeline`
- `POST /v1/open-work/declarations/operation-ledger/check`
- `POST /v1/open-work/declarations/operation-ledger/history`
- `POST /v1/open-work/declarations/operation-ledger/dispute`
- `POST /v1/open-work/declarations/operation-ledger/dependency-history`
- `POST /v1/open-work/declarations/human-outcomes/assess`
- `POST /v1/open-work/declarations/human-outcomes/assess-dependency-batch`
- `POST /v1/open-work/declarations/human-outcomes/history`
- `POST /v1/open-work/declarations/human-outcomes/correct`
- `POST /v1/open-work/declarations/human-outcomes/dependency-history`
- `POST /v1/open-work/declarations/human-outcomes/evidence-triage`
- `POST /v1/open-work/declarations/human-outcomes/compare-imported-run`
- `POST /v1/open-work/declarations/human-outcomes/imported-run-binding`
- `POST /v1/open-work/declarations/human-outcomes/revoke-case-run-bindings`
- `POST /v1/open-work/declarations/human-outcomes/progress-checkpoint`
- `POST /v1/open-work/declarations/human-outcomes/progress-compare`
- `POST /v1/open-work/declarations/human-outcomes/review-packet`
- `POST /v1/open-work/declarations/human-outcomes/verify-review-packet`
- `POST /v1/open-work/declarations/human-outcomes/fresh-evidence-triage`
- `POST /v1/open-work/declarations/human-outcomes/portfolio-triage`
- `POST /v1/open-work/declarations/source-goals/verify-payment`
- `POST /v1/open-work/declarations/source-goals/payment-history`
- `POST /v1/open-work/declarations/source-goals/renew-record-link`
- `POST /v1/open-work/declarations/source-goals/preview-dependency-payments`
- `POST /v1/open-work/declarations/source-goals/verify-dependency-payments`
- `POST /v1/open-work/declarations/source-goals/preview-portfolio-payments`
- `POST /v1/open-work/declarations/source-goals/verify-portfolio-payments`
- `POST /v1/open-work/declarations/human-outcomes/case-run-bindings`
- `POST /v1/open-work/declarations/human-outcomes/verify-bound-run-source`
- `POST /v1/open-work/declarations/human-outcomes/bound-run-evidence-history`
- `POST /v1/open-work/declarations/human-outcomes/bound-run-receipt-journal`
- `GET /v1/open-work/declarations/durable-dependencies`
- `POST /v1/open-work/declarations/human-outcomes/attempt-receipts`
- `POST /v1/open-work/declarations/human-outcomes/case-review`
- `POST /v1/open-work/declarations/human-outcomes/bound-provider-review`
- `POST /v1/open-work/declarations/human-outcomes/bound-provider-event`

## captured-content

- Source: [server/captured_content_routes.py](../server/captured_content_routes.py)
- Exact HTTP method/path pairs: 13
- Startup disable: not supported

- `GET /v1/captured-content/policy`
- `POST /v1/captured-content/policy`
- `GET /v1/recording-level`
- `PUT /v1/recording-level`
- `POST /v1/captured-content`
- `GET /v1/captured-content/meeting`
- `POST /v1/captured-content/meeting/model`
- `POST /v1/captured-content/meeting/open`
- `POST /v1/captured-content/meeting/ask`
- `GET /v1/captured-content`
- `GET /v1/captured-content/ai`
- `DELETE /v1/captured-content`
- `DELETE /v1/captured-content/{item_id}`

## discovery-mode

- Source: [server/discovery_routes.py](../server/discovery_routes.py)
- Exact HTTP method/path pairs: 14
- Startup disable: not supported

- `GET /v1/discovery`
- `POST /v1/discovery/start`
- `POST /v1/discovery/finish`
- `POST /v1/discovery/deactivate`
- `POST /v1/discovery/selection`
- `POST /v1/discovery/implementation-context`
- `POST /v1/discovery/handoff-purpose`
- `POST /v1/discovery/questions`
- `POST /v1/discovery/questions/{question_id}`
- `POST /v1/discovery/approve-share`
- `POST /v1/discovery/purge`
- `GET /v1/discovery/package`
- `GET /v1/discovery/export`
- `GET /discovery-mode.js`

## ai-context-settings

- Source: [server/ai_context_routes.py](../server/ai_context_routes.py)
- Exact HTTP method/path pairs: 2
- Startup disable: not supported

- `GET /v1/ai-context`
- `POST /v1/ai-context`
