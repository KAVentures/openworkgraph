# First-party module inventory

Generated from `server/module_registry.py`. Do not edit by hand.
Partial local API migration; not a complete feature or security boundary.
Regenerate: `python -m server.module_registry --write`.

## Event log mining

- Key: `event-log`
- Routers: server.event_log_routes, server.event_log_object_lead_time_routes, server.event_log_object_binding_routes, server.event_log_relationship_comparison_routes
- Dashboard assets: [dashboard/event_log_workspace.js](../dashboard/event_log_workspace.js)
- Dashboard script: /event-log-workspace.js
- Dashboard companions: /prediction-triage-policy.js ([dashboard/prediction_triage_policy.js](../dashboard/prediction_triage_policy.js)), /event-log-linked-attributes.js ([dashboard/event_log_linked_attributes.js](../dashboard/event_log_linked_attributes.js)), /event-log-quality-trends.js ([dashboard/event_log_quality_trends.js](../dashboard/event_log_quality_trends.js)), /event-log-case-mix.js ([dashboard/event_log_case_mix.js](../dashboard/event_log_case_mix.js)), /prediction-calibration.js ([dashboard/prediction_calibration.js](../dashboard/prediction_calibration.js)), /event-log-signals.js ([dashboard/event_log_signals.js](../dashboard/event_log_signals.js)), /event-log-predictions.js ([dashboard/event_log_predictions.js](../dashboard/event_log_predictions.js)), /event-log-domain-packs.js ([dashboard/event_log_domain_packs.js](../dashboard/event_log_domain_packs.js)), /event-log-object-review.js ([dashboard/event_log_object_review.js](../dashboard/event_log_object_review.js)), /event-log-conformance.js ([dashboard/event_log_conformance.js](../dashboard/event_log_conformance.js)), /event-log-analysis.js ([dashboard/event_log_analysis.js](../dashboard/event_log_analysis.js)), /event-log-temporal.js ([dashboard/event_log_temporal.js](../dashboard/event_log_temporal.js)), /event-log-comparison.js ([dashboard/event_log_comparison.js](../dashboard/event_log_comparison.js)), /event-log-organization.js ([dashboard/event_log_organization.js](../dashboard/event_log_organization.js)), /event-log-case-filter.js ([dashboard/event_log_case_filter.js](../dashboard/event_log_case_filter.js))
- Auxiliary static routes: none inventoried
- Dashboard mount: panel-evidence/owgEventLogCard
- Local startup disable: not yet supported
- Requires enabled modules: none declared
- Documentation: [docs/EVENT_LOG_WORKSPACE.md](../docs/EVENT_LOG_WORKSPACE.md)
- Tests: [tests/test_event_log_workspace.py](../tests/test_event_log_workspace.py)
- MCP tools: none owned in this slice

## Process model verification and conversion

- Key: `event-log-model-review`
- Routers: server.event_log_model_review_routes
- Dashboard assets: not inventoried
- Dashboard script: not inventoried
- Auxiliary static routes: none inventoried
- Dashboard mount: not inventoried
- Local startup disable: not yet supported
- Requires enabled modules: none declared
- Documentation: [docs/EVENT_LOG_WORKSPACE.md](../docs/EVENT_LOG_WORKSPACE.md)
- Tests: [tests/test_event_log_petri_soundness.py](../tests/test_event_log_petri_soundness.py), [tests/test_event_log_model_review_routes.py](../tests/test_event_log_model_review_routes.py)
- MCP tools: none owned in this slice

## Event log file preparation

- Key: `event-log-file-preparation`
- Routers: server.event_log_file_preparation_routes
- Dashboard assets: not inventoried
- Dashboard script: not inventoried
- Auxiliary static routes: none inventoried
- Dashboard mount: not inventoried
- Local startup disable: not yet supported
- Requires enabled modules: none declared
- Documentation: [docs/EVENT_LOG_WORKSPACE.md](../docs/EVENT_LOG_WORKSPACE.md)
- Tests: [tests/test_event_log_ocel_sqlite_import.py](../tests/test_event_log_ocel_sqlite_import.py), [tests/test_event_log_file_preparation_routes.py](../tests/test_event_log_file_preparation_routes.py)
- MCP tools: none owned in this slice

## Event log simulation and scenario analysis

- Key: `event-log-simulation`
- Routers: server.event_log_simulation_routes
- Dashboard assets: [dashboard/event_log_simulation.js](../dashboard/event_log_simulation.js)
- Dashboard script: /event-log-simulation.js
- Dashboard companions: /simulation-report-compare.js ([dashboard/simulation_report_compare.js](../dashboard/simulation_report_compare.js))
- Auxiliary static routes: none inventoried
- Dashboard mount: extension of event-log
- Local startup disable: supported
- Requires enabled modules: event-log
- Documentation: [docs/EVENT_LOG_WORKSPACE.md](../docs/EVENT_LOG_WORKSPACE.md)
- Tests: [tests/test_event_log_simulation.py](../tests/test_event_log_simulation.py), [tests/test_event_log_simulation_routes.py](../tests/test_event_log_simulation_routes.py), [tests/js/event_log_simulation_module.test.mjs](../tests/js/event_log_simulation_module.test.mjs)
- MCP tools: none owned in this slice

## Object-centric process review

- Key: `event-log-object-review`
- Routers: server.event_log_object_review_routes
- Dashboard assets: [dashboard/synchronized_object_replay.html](../dashboard/synchronized_object_replay.html), [dashboard/synchronized_object_replay.js](../dashboard/synchronized_object_replay.js)
- Dashboard script: not inventoried
- Auxiliary static routes: /synchronized-object-replay, /synchronized-object-replay.js
- Dashboard mount: not inventoried
- Local startup disable: not yet supported
- Requires enabled modules: event-log
- Documentation: [docs/EVENT_LOG_WORKSPACE.md](../docs/EVENT_LOG_WORKSPACE.md)
- Tests: [tests/test_event_log_object_process_model.py](../tests/test_event_log_object_process_model.py), [tests/test_event_log_object_review_routes.py](../tests/test_event_log_object_review_routes.py)
- MCP tools: none owned in this slice

## Event log cost model management

- Key: `event-log-cost-review`
- Routers: server.event_log_cost_review_routes
- Dashboard assets: [dashboard/event_log_cost_review.js](../dashboard/event_log_cost_review.js)
- Dashboard script: /event-log-cost-review.js
- Auxiliary static routes: none inventoried
- Dashboard mount: extension of event-log
- Local startup disable: not yet supported
- Requires enabled modules: event-log
- Documentation: [docs/EVENT_LOG_WORKSPACE.md](../docs/EVENT_LOG_WORKSPACE.md)
- Tests: [tests/test_event_log_cost_models.py](../tests/test_event_log_cost_models.py), [tests/test_event_log_cost_review_routes.py](../tests/test_event_log_cost_review_routes.py), [tests/js/event_log_cost_review_module.test.mjs](../tests/js/event_log_cost_review_module.test.mjs)
- MCP tools: none owned in this slice

## Optional event log cost analysis

- Key: `event-log-cost-analysis`
- Routers: server.event_log_cost_analysis_routes
- Dashboard assets: not inventoried
- Dashboard script: not inventoried
- Auxiliary static routes: none inventoried
- Dashboard mount: not inventoried
- Local startup disable: supported
- Requires enabled modules: event-log-cost-review
- Documentation: [docs/EVENT_LOG_WORKSPACE.md](../docs/EVENT_LOG_WORKSPACE.md)
- Tests: [tests/test_event_log_cost_review_routes.py](../tests/test_event_log_cost_review_routes.py)
- MCP tools: none owned in this slice

## Focus report

- Key: `focus-report`
- Routers: server.focus_report_routes
- Dashboard assets: [dashboard/focus_report.js](../dashboard/focus_report.js)
- Dashboard script: /focus-report.js
- Auxiliary static routes: none inventoried
- Dashboard mount: panel-export/owgFocusReport
- Local startup disable: supported
- Requires enabled modules: none declared
- Documentation: [docs/FOCUS_REPORT.md](../docs/FOCUS_REPORT.md)
- Tests: [tests/test_focus_report.py](../tests/test_focus_report.py)
- MCP tools: none owned in this slice

## Communications mining

- Key: `communications`
- Routers: server.communications_routes
- Dashboard assets: [dashboard/communications_mining.js](../dashboard/communications_mining.js), [dashboard/communications_response_comparison.html](../dashboard/communications_response_comparison.html), [dashboard/communications_response_comparison.js](../dashboard/communications_response_comparison.js), [dashboard/communications_response_comparison_ui.js](../dashboard/communications_response_comparison_ui.js), [dashboard/communications_label_sensitivity.js](../dashboard/communications_label_sensitivity.js), [dashboard/communications_label_sensitivity_ui.js](../dashboard/communications_label_sensitivity_ui.js)
- Dashboard script: /communications-mining.js
- Auxiliary static routes: /communications-response-comparison, /communications_response_comparison.js, /communications_response_comparison_ui.js, /communications-label-sensitivity.js, /communications-label-sensitivity-ui.js
- Dashboard mount: panel-evidence/owgCommsCard
- Local startup disable: supported
- Requires enabled modules: none declared
- Documentation: [docs/COMMUNICATIONS_MINING.md](../docs/COMMUNICATIONS_MINING.md)
- Tests: [tests/test_communications_mining.py](../tests/test_communications_mining.py)
- MCP tools: none owned in this slice

## Automation monitoring

- Key: `automation-monitoring`
- Routers: server.automation_monitoring_routes
- Dashboard assets: [dashboard/automation_monitoring.js](../dashboard/automation_monitoring.js), [dashboard/automation_incident_batch.js](../dashboard/automation_incident_batch.js), [dashboard/automation_run_concurrency.js](../dashboard/automation_run_concurrency.js)
- Dashboard script: /automation-monitoring.js
- Auxiliary static routes: /automation-incident-batch.js, /automation-run-concurrency.js
- Dashboard mount: panel-evidence/owgMonitorCard
- Local startup disable: supported
- Requires enabled modules: automation-report-channels
- Documentation: [docs/AUTOMATION_MONITORING.md](../docs/AUTOMATION_MONITORING.md)
- Tests: [tests/test_automation_monitoring.py](../tests/test_automation_monitoring.py)
- MCP tools: none owned in this slice

## Automation signed report channels

- Key: `automation-report-channels`
- Routers: server.automation_report_routes
- Dashboard assets: not inventoried
- Dashboard script: not inventoried
- Auxiliary static routes: none inventoried
- Dashboard mount: not inventoried
- Local startup disable: not yet supported
- Requires enabled modules: none declared
- Documentation: [docs/AUTOMATION_MONITORING.md](../docs/AUTOMATION_MONITORING.md)
- Tests: [tests/test_automation_report_channels.py](../tests/test_automation_report_channels.py)
- MCP tools: none owned in this slice

## Offline work declarations

- Key: `offline-work-log`
- Routers: server.offline_work_routes
- Dashboard assets: [dashboard/offline_work_log.js](../dashboard/offline_work_log.js)
- Dashboard script: /offline-work-log.js
- Auxiliary static routes: none inventoried
- Dashboard mount: panel-export/owgOfflineWorkLog
- Local startup disable: supported
- Requires enabled modules: none declared
- Documentation: [docs/OFFLINE_WORK_LOG.md](../docs/OFFLINE_WORK_LOG.md)
- Tests: [tests/test_offline_work_dashboard.py](../tests/test_offline_work_dashboard.py)
- MCP tools: none owned in this slice

## Reviewed human and agent comparisons

- Key: `human-agent-scorecard`
- Routers: server.human_agent_scorecard_routes
- Dashboard assets: [dashboard/human_agent_scorecard.js](../dashboard/human_agent_scorecard.js), [dashboard/human_agent_scorecard.html](../dashboard/human_agent_scorecard.html), [dashboard/scorecard_packet.js](../dashboard/scorecard_packet.js)
- Dashboard script: /human-agent-scorecard.js
- Auxiliary static routes: /human-agent-scorecard, /scorecard-packet.js
- Dashboard mount: panel-export/owgHumanAgentScorecard
- Local startup disable: supported
- Requires enabled modules: none declared
- Documentation: [docs/HUMAN_AGENT_SCORECARD.md](../docs/HUMAN_AGENT_SCORECARD.md)
- Tests: [tests/test_human_agent_scorecard.py](../tests/test_human_agent_scorecard.py), [tests/test_human_agent_scorecard_routes.py](../tests/test_human_agent_scorecard_routes.py), [tests/browser/human_agent_scorecard.cjs](../tests/browser/human_agent_scorecard.cjs), [tests/browser/scorecard_packet.cjs](../tests/browser/scorecard_packet.cjs)
- MCP tools: none owned in this slice

## Time allocation

- Key: `time-allocation`
- Routers: server.time_allocation_routes
- Dashboard assets: [dashboard/time_allocation.js](../dashboard/time_allocation.js)
- Dashboard script: /time-allocation.js
- Auxiliary static routes: none inventoried
- Dashboard mount: panel-export/owgTimeAllocation
- Local startup disable: supported
- Requires enabled modules: none declared
- Documentation: [docs/TIME_ALLOCATION.md](../docs/TIME_ALLOCATION.md)
- Tests: [tests/test_time_allocation.py](../tests/test_time_allocation.py), [tests/browser/time_allocation.cjs](../tests/browser/time_allocation.cjs)
- MCP tools: none owned in this slice

## Automation opportunity pipeline

- Key: `automation-pipeline`
- Routers: server.automation_pipeline_routes
- Dashboard assets: [dashboard/automation_pipeline.js](../dashboard/automation_pipeline.js), [dashboard/investment_stress.js](../dashboard/investment_stress.js), [dashboard/deadline_schedule_ui.js](../dashboard/deadline_schedule_ui.js), [dashboard/deadline_schedule.js](../dashboard/deadline_schedule.js), [dashboard/deadline_windows.js](../dashboard/deadline_windows.js), [dashboard/project_source_cohort.js](../dashboard/project_source_cohort.js)
- Dashboard script: /automation-pipeline.js
- Auxiliary static routes: /investment-stress.js, /deadline-schedule-ui.js, /deadline-schedule.js, /deadline-windows.js, /project-source-cohort.js, /joint-shadow-source-review.js, /ai-implementation-campaign.js, /ai-implementation-campaign-outcomes.js, /native-skill-download.js, /ai-opportunity-handoff.js
- Dashboard mount: panel-evidence/owgPipelineCard
- Local startup disable: not yet supported
- Requires enabled modules: none declared
- Documentation: [docs/AUTOMATION_PIPELINE.md](../docs/AUTOMATION_PIPELINE.md)
- Tests: [tests/test_automation_pipeline.py](../tests/test_automation_pipeline.py), [tests/browser/automation_pipeline.cjs](../tests/browser/automation_pipeline.cjs)
- MCP tools: none owned in this slice

## Optional pipeline planning analysis

- Key: `pipeline-analysis`
- Routers: server.automation_pipeline_analysis_routes
- Dashboard assets: not inventoried
- Dashboard script: not inventoried
- Auxiliary static routes: none inventoried
- Dashboard mount: not inventoried
- Local startup disable: supported
- Requires enabled modules: automation-pipeline
- Documentation: [docs/AUTOMATION_PIPELINE.md](../docs/AUTOMATION_PIPELINE.md)
- Tests: [tests/test_automation_pipeline.py](../tests/test_automation_pipeline.py)
- MCP tools: none owned in this slice

## SAP order-to-cash connection management

- Key: `sap-o2c-management`
- Routers: server.sap_o2c_routes
- Dashboard assets: [dashboard/sap_o2c.js](../dashboard/sap_o2c.js)
- Dashboard script: /sap-o2c.js
- Auxiliary static routes: none inventoried
- Dashboard mount: panel-evidence/owgSapCard
- Local startup disable: not yet supported
- Requires enabled modules: none declared
- Documentation: [docs/SAP_ORDER_TO_CASH.md](../docs/SAP_ORDER_TO_CASH.md)
- Tests: [tests/test_sap_o2c.py](../tests/test_sap_o2c.py), [tests/browser/sap_o2c.cjs](../tests/browser/sap_o2c.cjs)
- MCP tools: none owned in this slice

## SAP order-to-cash configuration and manual read

- Key: `sap-o2c`
- Routers: server.sap_o2c_read_routes
- Dashboard assets: not inventoried
- Dashboard script: not inventoried
- Auxiliary static routes: none inventoried
- Dashboard mount: not inventoried
- Local startup disable: supported
- Requires enabled modules: sap-o2c-management
- Documentation: [docs/SAP_ORDER_TO_CASH.md](../docs/SAP_ORDER_TO_CASH.md)
- Tests: [tests/test_sap_o2c.py](../tests/test_sap_o2c.py)
- MCP tools: none owned in this slice

## Process document package

- Key: `process-pdd`
- Routers: server.process_pdd_routes
- Dashboard assets: [dashboard/process_pdd.js](../dashboard/process_pdd.js)
- Dashboard script: /process-pdd.js
- Auxiliary static routes: none inventoried
- Dashboard mount: panel-evidence/owgPddCard
- Local startup disable: supported
- Requires enabled modules: none declared
- Documentation: [docs/PDD_PACKAGE.md](../docs/PDD_PACKAGE.md)
- Tests: [tests/test_process_pdd_package.py](../tests/test_process_pdd_package.py), [tests/test_process_pdd_catalog.py](../tests/test_process_pdd_catalog.py), [tests/browser/process_pdd.cjs](../tests/browser/process_pdd.cjs)
- MCP tools: none owned in this slice

## Agent procurement

- Key: `agent-procurement`
- Routers: server.agent_procurement_routes
- Dashboard assets: not inventoried
- Dashboard script: not inventoried
- Auxiliary static routes: none inventoried
- Dashboard mount: not inventoried
- Local startup disable: not yet supported
- Requires enabled modules: procurement-producer
- Documentation: [docs/AGENT_PROCUREMENT.md](../docs/AGENT_PROCUREMENT.md), [docs/AGENT_PROCUREMENT_HTTP.md](../docs/AGENT_PROCUREMENT_HTTP.md)
- Tests: [tests/test_agent_procurement_routes.py](../tests/test_agent_procurement_routes.py)
- MCP tools: none owned in this slice

## Procurement monitoring producer transport

- Key: `procurement-producer`
- Routers: server.agent_procurement_producer_routes
- Dashboard assets: not inventoried
- Dashboard script: not inventoried
- Auxiliary static routes: none inventoried
- Dashboard mount: not inventoried
- Local startup disable: not yet supported
- Requires enabled modules: none declared
- Documentation: [docs/AGENT_PROCUREMENT_HTTP.md](../docs/AGENT_PROCUREMENT_HTTP.md)
- Tests: [tests/test_agent_procurement_monitor_telemetry.py](../tests/test_agent_procurement_monitor_telemetry.py), [tests/test_agent_procurement_routes.py](../tests/test_agent_procurement_routes.py)
- MCP tools: none owned in this slice

## Procurement workforce governance

- Key: `procurement-workforce`
- Routers: server.agent_procurement_workforce_routes
- Dashboard assets: not inventoried
- Dashboard script: not inventoried
- Auxiliary static routes: none inventoried
- Dashboard mount: not inventoried
- Local startup disable: not yet supported
- Requires enabled modules: none declared
- Documentation: [docs/AGENT_PROCUREMENT_HTTP.md](../docs/AGENT_PROCUREMENT_HTTP.md)
- Tests: [tests/test_agent_procurement_routes.py](../tests/test_agent_procurement_routes.py), [tests/test_agent_procurement_workforce_exchange.py](../tests/test_agent_procurement_workforce_exchange.py)
- MCP tools: none owned in this slice

## Human handoff review and revocation

- Key: `review-choice`
- Routers: server.review_choice_routes
- Dashboard assets: [dashboard/review_choice_workbench.js](../dashboard/review_choice_workbench.js)
- Dashboard script: /review-choice-workbench.js
- Auxiliary static routes: none inventoried
- Dashboard mount: panel-evidence/owgReviewChoiceWorkbench
- Local startup disable: not yet supported
- Requires enabled modules: automation-pipeline
- Documentation: [docs/AUTOMATION_PIPELINE.md](../docs/AUTOMATION_PIPELINE.md)
- Tests: [tests/test_review_choice_workbench.py](../tests/test_review_choice_workbench.py)
- MCP tools: none owned in this slice

## Process intelligence and agent sharing controls

- Key: `process-intelligence`
- Routers: server.process_intelligence_routes
- Dashboard assets: not inventoried
- Dashboard script: not inventoried
- Auxiliary static routes: none inventoried
- Dashboard mount: not inventoried
- Local startup disable: not yet supported
- Requires enabled modules: event-log
- Documentation: [docs/PROCESS_INTELLIGENCE_FOR_AGENTS.md](../docs/PROCESS_INTELLIGENCE_FOR_AGENTS.md), [docs/EVENT_LOG_WORKSPACE.md](../docs/EVENT_LOG_WORKSPACE.md)
- Tests: [tests/test_module_registry_usage.py](../tests/test_module_registry_usage.py)
- MCP tools: align_process_case, check_process_compliance, compare_process_cases, compare_process_cohorts, compare_process_logs, compare_process_models, compare_process_scenarios, estimate_process_automation_benefit, explain_process_case, find_similar_process_cases, get_process_activity_glossary, get_process_activity_profile, get_process_attributes, get_process_automation_candidates, get_process_batching, get_process_breakdown, get_process_brief, get_process_cooccurrence, get_process_costs, get_process_data_quality, get_process_decision_rules, get_process_deviation_causes, get_process_deviations, get_process_drift, get_process_due_dates, get_process_duration_distribution, get_process_footprints, get_process_funnel, get_process_handovers, get_process_heuristics_net, get_process_insights, get_process_intervention_impact, get_process_map, get_process_model, get_process_model_change, get_process_model_quality, get_process_next_steps, get_process_object_map, get_process_overview, get_process_overview_for_cases, get_process_performance_spectrum, get_process_reference_deviations, get_process_rework, get_process_roles, get_process_root_cause, get_process_signal_scorecard, get_process_signals, get_process_temporal_profile, get_process_time_patterns, get_process_trace_clusters, get_process_variants, get_process_waiting_times, get_process_work_in_progress, get_slowest_process_cases, get_stuck_process_cases, get_unusual_process_cases, list_process_filter_sets, list_process_logs, list_process_reference_nets, predict_next_process_activity, predict_open_process_cases, preview_process_signal, simulate_process_scenario, tag_process_cases

## Microsoft 365 operator audit and recovery

- Key: `m365-operator-audit`
- Routers: server.m365_operator_audit_routes
- Dashboard assets: not inventoried
- Dashboard script: not inventoried
- Auxiliary static routes: none inventoried
- Dashboard mount: not inventoried
- Local startup disable: not yet supported
- Requires enabled modules: none declared
- Documentation: [docs/MODULE_COMPOSITION_PILOT.md](../docs/MODULE_COMPOSITION_PILOT.md)
- Tests: [tests/test_m365_operator_audit_routes.py](../tests/test_m365_operator_audit_routes.py)
- MCP tools: none owned in this slice

## Reviewed process catalog dashboard

- Key: `process-catalog`
- Routers: existing registrar; dashboard-only inventory
- Dashboard assets: [dashboard/process_catalog.js](../dashboard/process_catalog.js)
- Dashboard script: /process-catalog.js
- Dashboard companions: /process-graph.js ([gateway/process_graph.js](../gateway/process_graph.js)), /process-rule-editor.js ([gateway/process_rule_editor.js](../gateway/process_rule_editor.js)), /process-decision-editor.js ([gateway/process_decision_editor.js](../gateway/process_decision_editor.js)), /process-catalog-workforce.js ([dashboard/process_catalog_workforce.js](../dashboard/process_catalog_workforce.js))
- Auxiliary static routes: none inventoried
- Dashboard mount: panel-evidence/owgProcessCatalog
- Local startup disable: not yet supported
- Requires enabled modules: none declared
- Documentation: [docs/MODULE_COMPOSITION_PILOT.md](../docs/MODULE_COMPOSITION_PILOT.md)
- Tests: [tests/test_process_catalog.py](../tests/test_process_catalog.py)
- MCP tools: none owned in this slice

## Reviewed workflow groupings dashboard

- Key: `workflow-groupings`
- Routers: existing registrar; dashboard-only inventory
- Dashboard assets: [dashboard/workflow_groupings.js](../dashboard/workflow_groupings.js)
- Dashboard script: /workflow-groupings.js
- Auxiliary static routes: none inventoried
- Dashboard mount: panel-overview/owgWorkflowGroups
- Local startup disable: not yet supported
- Requires enabled modules: none declared
- Documentation: [docs/MODULE_COMPOSITION_PILOT.md](../docs/MODULE_COMPOSITION_PILOT.md)
- Tests: [tests/test_workflow_groupings.py](../tests/test_workflow_groupings.py)
- MCP tools: none owned in this slice

## Reviewed agent project preflight dashboard

- Key: `agent-preflight`
- Routers: existing registrar; dashboard-only inventory
- Dashboard assets: [dashboard/agent_preflight.js](../dashboard/agent_preflight.js)
- Dashboard script: /agent-preflight.js
- Auxiliary static routes: none inventoried
- Dashboard mount: panel-evidence/owgAgentPreflight
- Local startup disable: not yet supported
- Requires enabled modules: none declared
- Documentation: [docs/AGENT_STARTER.md](../docs/AGENT_STARTER.md)
- Tests: [tests/test_module_registry_usage.py](../tests/test_module_registry_usage.py)
- MCP tools: none owned in this slice

## Rules and procedures saved for AI apps dashboard

- Key: `saved-knowledge`
- Routers: existing registrar; dashboard-only inventory
- Dashboard assets: [dashboard/saved_knowledge.js](../dashboard/saved_knowledge.js)
- Dashboard script: /saved-knowledge.js
- Auxiliary static routes: none inventoried
- Dashboard mount: panel-connect/owgSavedKnowledge
- Local startup disable: not yet supported
- Requires enabled modules: none declared
- Documentation: [docs/REMEMBERED_RULES.md](../docs/REMEMBERED_RULES.md), [docs/WORK_BRIEFING.md](../docs/WORK_BRIEFING.md), [docs/JOB_FREEDOM.md](../docs/JOB_FREEDOM.md)
- Tests: [tests/test_remembered_rules.py](../tests/test_remembered_rules.py), [tests/test_work_briefing.py](../tests/test_work_briefing.py), [tests/test_learning_access.py](../tests/test_learning_access.py), [tests/test_setting_change.py](../tests/test_setting_change.py), [tests/test_ai_setup.py](../tests/test_ai_setup.py), [tests/test_job_freedom.py](../tests/test_job_freedom.py), [tests/test_job_notes.py](../tests/test_job_notes.py), [tests/test_job_reasons.py](../tests/test_job_reasons.py)
- MCP tools: none owned in this slice

## Reviewed open work dependencies dashboard

- Key: `open-work-dependencies`
- Routers: existing registrar; dashboard-only inventory
- Dashboard assets: [dashboard/open_work_dependencies.js](../dashboard/open_work_dependencies.js)
- Dashboard script: /open_work_dependencies.js
- Auxiliary static routes: none inventoried
- Dashboard mount: panel-evidence/owgDurableDependencyView
- Local startup disable: not yet supported
- Requires enabled modules: none declared
- Documentation: [docs/MODULE_COMPOSITION_PILOT.md](../docs/MODULE_COMPOSITION_PILOT.md)
- Tests: [tests/test_module_registry_usage.py](../tests/test_module_registry_usage.py)
- MCP tools: none owned in this slice

## Local process mining workbench dashboard

- Key: `process-mining`
- Routers: existing registrar; dashboard-only inventory
- Dashboard assets: [dashboard/process_mining.js](../dashboard/process_mining.js)
- Dashboard script: /process-mining.js
- Dashboard companions: /process-csv-mapping.js ([dashboard/process_csv_mapping.js](../dashboard/process_csv_mapping.js)), /process-case-join.js ([dashboard/process_case_join.js](../dashboard/process_case_join.js)), /process-designer.js ([dashboard/process_designer.js](../dashboard/process_designer.js)), /process-decisions.js ([dashboard/process_decisions.js](../dashboard/process_decisions.js)), /agent-starter.js ([dashboard/agent_starter.js](../dashboard/agent_starter.js)), /opportunity-review.js ([dashboard/opportunity_review.js](../dashboard/opportunity_review.js))
- Auxiliary static routes: none inventoried
- Dashboard mount: panel-evidence/owgProcessCSV
- Local startup disable: not yet supported
- Requires enabled modules: none declared
- Documentation: [docs/MODULE_COMPOSITION_PILOT.md](../docs/MODULE_COMPOSITION_PILOT.md)
- Tests: [tests/test_module_registry_usage.py](../tests/test_module_registry_usage.py)
- MCP tools: none owned in this slice
