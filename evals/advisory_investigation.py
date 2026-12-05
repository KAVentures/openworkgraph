"""Local advisory investigation CLI: one discoverable entrypoint for pilot operators.

This dispatcher does not interpret, modify or execute captured evidence. It
routes only an explicitly selected fixed command to the existing local module.
Every downstream operation retains its original confirmation and pin checks.
"""
from dataclasses import dataclass
from importlib import import_module
import sys

PREFIX = 'evals.task_context_pilot_delivery_advisory_investigation_'


@dataclass(frozen=True)
class Command:
    name: str
    module: str
    description: str
    group: str


COMMANDS = (
    Command('scope', 'lineage_scope_operator', 'Create, inspect and adopt a pinned private lineage scope.', 'Local review'),
    Command('revision', 'lineage_revision_session_operator', 'Preview, apply and inspect explicit evidence or acceptance revisions.', 'Local review'),
    Command('plan', 'lineage_plan_author_operator', 'Author exact new task contracts and adjacent amendments.', 'Local review'),
    Command('extend', 'lineage_scope_extension_operator', 'Adopt one verified new plan without inheriting acceptance.', 'Local review'),
    Command('ledger', 'lineage_ledger_operator', 'Reproduce an explicitly ordered chain of retained scope transitions.', 'Local review'),
    Command('ledger-query', 'lineage_ledger_query_operator', 'Retrieve bounded transition rows and exact retained query pages.', 'Local review'),
    Command('exchange', 'worklist_exchange_operator', 'Prepare minimized advisory packets, portable handoffs and untrusted returns.', 'Advisory exchange'),
    Command('advice-review', 'worklist_advice_review_operator', 'Declare explicit local review and compare advice freshness.', 'Advisory exchange'),
    Command('comparison', 'worklist_comparison_operator', 'Compare categorical responses to one exact retained packet.', 'Advisory exchange'),
    Command('client', 'worklist_client_operator', 'Preview or explicitly approve a request; optionally transmit once.', 'Opt-in external client'),
    Command('trials', 'worklist_trial_operator', 'Freeze and inspect every declared pilot trial without sending requests.', 'Pilot evaluation'),
    Command('customer-pilot-trial-usage-binding', 'customer_pilot_trial_usage_binding_operator', 'Verify original trial-usage derivative provenance.', 'Pilot evaluation'),
    Command('customer-pilot-trial-usage', 'customer_pilot_trial_usage_operator', 'Bridge complete pinned advisory trial token usage into normalized customer telemetry.', 'Pilot evaluation'),
    Command('customer-pilot-telemetry-binding', 'customer_pilot_telemetry_binding_operator', 'Reproduce original telemetry imports and preserve their evidence paths in later customer pilots.', 'Pilot evaluation'),
    Command('customer-pilot-telemetry-revision-history', 'customer_pilot_telemetry_revision_history_operator', 'Reproduce ordered immutable normalized selection history.', 'Pilot evaluation'),
    Command('customer-pilot-telemetry-revision', 'customer_pilot_telemetry_revision_operator', 'Apply explicit immutable normalized selection revisions.', 'Pilot evaluation'),
    Command('customer-pilot-telemetry-query', 'customer_pilot_telemetry_query_operator', 'Inspect bounded exact normalized fields and candidate pages.', 'Pilot evaluation'),
    Command('customer-pilot-telemetry', 'customer_pilot_telemetry_operator', 'Normalize exact private CSV records into frozen pilot observations.', 'Pilot evaluation'),
    Command('customer-pilot-followup-exchange', 'customer_pilot_followup_exchange_operator', 'Export exact selected reviewer-scoped local follow-up packets.', 'Pilot evaluation'),
    Command('customer-pilot-followup-return', 'customer_pilot_followup_return_operator', 'Author and verify independent local reviewer return packages.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-source-query', 'customer_pilot_followup_rounds_evidence_source_query_operator', 'Navigate exact retained source references with bounded filters and continuation.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-source-supplement', 'customer_pilot_followup_rounds_evidence_source_supplement_operator', 'Retain explicit incremental human-request-bound packet evidence supplements.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-supplement-client', 'customer_pilot_followup_rounds_evidence_supplement_client_operator', 'Export an exact incremental manual AI clarification handoff.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-supplement-response', 'customer_pilot_followup_rounds_evidence_supplement_response_operator', 'Validate untrusted cited incremental clarification responses.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-question-context', 'customer_pilot_followup_rounds_evidence_clarification_question_context_operator', 'Inspect explicitly selected original human evidence-request question and reason text locally.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-inspection', 'customer_pilot_followup_rounds_evidence_clarification_inspection_operator', 'Export a single-reproduction private human review, question trace and bounded source inspection package.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-continuation-session', 'customer_pilot_followup_rounds_evidence_clarification_continuation_session_operator', 'Initialize an exact private human review session from a prepared continuation and returned clarification.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-schema', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_schema_operator', 'Export a provider-neutral exact scoped JSON Schema and portable request byte profile.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-request-review', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_request_review_operator', 'Review explicit human dispositions of exact untrusted evidence-plan request occurrences.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-manual-collection', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_manual_collection_operator', 'Export a separately selected private manual evidence collection draft and exact return worksheet.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-excerpt-workbench', 'manual_evidence_profile_branch_excerpt_workbench_operator', 'Author exact private material text ranges with a local offline workbench.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-mask-workbench', 'manual_evidence_profile_branch_mask_workbench_operator', 'Author exact private manual masking choices in an offline workbench.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-replay', 'manual_evidence_profile_branch_replay_operator', 'Reuse exact private branch journey source bindings with fresh explicit controls.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-analysis-workbench', 'manual_evidence_profile_branch_analysis_workbench_operator', 'Author exact private portable analysis declarations locally.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-analysis-handoff', 'manual_evidence_profile_branch_analysis_handoff_operator', 'Prepare explicitly scoped portable analysis without transmission.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-batch', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_batch_operator', 'Fulfill explicitly selected gap requests with a single replay and exact updated coverage.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-batch-verify', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_batch_verification_operator', 'Verify retained compact batch packages from independently pinned prior packets without opening the full query.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-verify', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_chain_verification_operator', 'Verify the exact ordered continuity of successive private compact gap batches.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-compare', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_chain_comparison_operator', 'Compare independently verified alternatives of one exact private gap retrieval target.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-report', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_chain_comparison_report_operator', 'Produce a static private human-readable alternative-chain report after exact replay.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-select', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_chain_selection_operator', 'Retain the exact packets and remaining gap roster of one explicitly selected alternative chain.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-select-verify', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_chain_selection_verification_operator', 'Verify selected-chain packets and reconstruct exact stage-local gap scopes without original alternatives.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-continue', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_chain_selection_continuation_operator', 'Continue explicitly selected remaining requests from an exact retained selected chain and original full query.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-continue-verify', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_chain_selection_continuation_verification_operator', 'Verify selected-chain continuation bytes and exact scope lineage without opening the full query.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-continue-batch-export', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_chain_selection_continuation_bridge_operator', 'Export unchanged standard batch files from an independently verified selected-chain continuation.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_operator', 'Retain a cumulative checkpoint from an exact selected package and explicitly ordered verified batches.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-verify', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_verification_operator', 'Reconstruct exact original, selected and final checkpoint scope from retained packet bytes.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-full-query-replay', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_full_query_replay_operator', 'Independently replay every checkpoint packet projection from the original retained full query.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_operator', 'Project bounded exact target evidence and supplying packet provenance from a verified checkpoint.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-bundle', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_bundle_operator', 'Retain exact bounded checkpoint evidence pages and optional structural predicate catalog.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-bundle-integrity', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_bundle_integrity_operator', 'Check fixed evidence bundle bytes and internal arithmetic offline without claiming underlying checkpoint replay.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-normalized-context', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_normalized_context_operator', 'Normalize verified evidence rows into lossless readable tables with exact byte accounting.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-normalized-context-integrity', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_normalized_context_integrity_operator', 'Verify normalized context exact bytes and expanded consistency without original bundle replay.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-normalized-context-references', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_normalized_context_references_operator', 'Resolve explicit exact measurement and predicate row references against a pinned private context.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-normalized-context-citation-index', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_normalized_context_citation_index_operator', 'Page exact precomputed citation row digests from a pinned private context.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-normalized-context-comparison', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_normalized_context_comparison_operator', 'Compare disclosed rows across independently pinned normalized evidence contexts.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-normalized-context-citation-attachment', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_normalized_context_citation_attachment_operator', 'Audit untrusted exact citation attachments to existing claim occurrences without semantic adjudication.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-normalized-context-citation-workset', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_normalized_context_citation_workset_operator', 'Prepare explicit citation worksets and enforce exact selected claim and evidence scope.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-fulfillment', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_fulfillment_operator', 'Fulfill one exact retained gap request from independently replayed full query and prior compact packets.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-requests', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_requests_operator', 'Produce exact explicit retrieval scopes for missing compact query measurements without dispatching them.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-coverage', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_coverage_operator', 'Reconcile explicitly supplied compact query packets without inferring missing pair or joint measurements.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-verify', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_verification_operator', 'Verify standalone compact private query packet integrity and selected arithmetic without original evidence.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_operator', 'Produce explicitly scoped compact private query-result metadata with exact overlap and omission counts.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_operator', 'Run explicit bounded predicate batches over verified private membership tables.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-cohort', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_cohort_operator', 'Analyze explicitly chosen snapshot cohorts from independently verified private membership tables.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables-verify', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_verification_operator', 'Verify and page exact private membership tables without reopening original source evidence.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership-tables', 'manual_evidence_profile_branch_review_ledger_comparison_membership_tables_operator', 'Export exact private membership metadata as fixed typed relational CSV tables for local descriptive analysis.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-membership', 'manual_evidence_profile_branch_review_ledger_comparison_membership_operator', 'Partition retained distinct quote bytes by exact supplied selection membership across snapshots.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-index', 'manual_evidence_profile_branch_review_ledger_comparison_index_operator', 'Author exact private snapshot descriptors and ordered comparison indexes without opening bound evidence.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison-dashboard', 'manual_evidence_profile_branch_review_ledger_comparison_dashboard_operator', 'View exact private review snapshot pairs in an offline read-only comparison dashboard.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-comparison', 'manual_evidence_profile_branch_review_ledger_comparison_operator', 'Compare independently retained private ledger snapshots against the same exact provenance population.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger-dashboard', 'manual_evidence_profile_branch_review_ledger_dashboard_operator', 'View exact private evidence and review ledger metadata in a read-only offline dashboard.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review-ledger', 'manual_evidence_profile_branch_review_ledger_operator', 'Consolidate exact private returned evidence, selection and independently supplied human disposition metadata.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-quote-context-review-workbench', 'manual_evidence_profile_branch_quote_context_review_workbench_operator', 'Author exact private selected quotation context review choices in an offline workbench.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-quote-context-review', 'manual_evidence_profile_branch_quote_context_review_operator', 'Record explicit private human dispositions of selected quotation contexts.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-quote-context', 'manual_evidence_profile_branch_quote_context_operator', 'Retain explicitly selected private quotation contexts from exact masked candidates.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-quote-inspection-workbench', 'manual_evidence_profile_branch_quote_inspection_workbench_operator', 'Author exact private quote occurrence selections in an offline workbench.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-quote-inspection', 'manual_evidence_profile_branch_quote_inspection_operator', 'Record explicit local quote occurrence selections and exact distinct-byte coverage.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-quote-provenance', 'manual_evidence_profile_branch_quote_provenance_operator', 'Trace exact literal quotes to private original copied bytes and inserted masking markers.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-analysis-review', 'manual_evidence_profile_branch_analysis_review_operator', 'Record explicit nonauthorizing human dispositions of returned claims.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-analysis-return', 'manual_evidence_profile_branch_analysis_return_operator', 'Import untrusted manual analysis with exact request and quote checks.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-mask', 'manual_evidence_profile_branch_mask_operator', 'Apply explicit private local masking and omission choices to exact excerpts.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-excerpt', 'manual_evidence_profile_branch_excerpt_operator', 'Project explicitly selected exact private text ranges with omission accounting.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-material', 'manual_evidence_profile_branch_material_operator', 'Retain exact explicitly supplied private local material without semantic verification.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-followup', 'manual_evidence_profile_branch_followup_operator', 'Record exact human follow-up requests and unverified manual returns.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-workbench', 'manual_evidence_profile_branch_workbench_operator', 'Author exact private branch review choices and checkpoints offline.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-review', 'manual_evidence_profile_branch_review_operator', 'Retain explicitly scoped human review of exact private profile differences.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-observations', 'manual_evidence_profile_branch_observations_operator', 'Compare retained private review observations without inferring completion.', 'Pilot evaluation'),
    Command('manual-evidence-profile-branch-comparison', 'manual_evidence_profile_branch_operator', 'Compare explicitly selected private profile branches without exposing binding values.', 'Pilot evaluation'),
    Command('manual-evidence-profile-tree', 'manual_evidence_profile_tree_operator', 'Verify explicitly retained branched private source profile lineage without exposing binding values.', 'Pilot evaluation'),
    Command('manual-evidence-profile-history', 'manual_evidence_profile_history_operator', 'Verify complete retained source profile extensions without exposing binding values.', 'Pilot evaluation'),
    Command('manual-evidence-profile-worksheet', 'manual_evidence_profile_worksheet_operator', 'Author exact private source binding input using a self-contained offline worksheet.', 'Pilot evaluation'),
    Command('manual-evidence-profile', 'manual_evidence_profile_operator', 'Reuse exact private manual evidence source bindings with fresh local operation confirmation.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-returned-questions', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_questions_operator', 'Select private human-authored questions and exact returned evidence memberships.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-returned-comparison-workbench', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison_workbench_operator', 'Author exact private returned comparison review choices and incomplete checkpoints offline.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-returned-comparison-review', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison_review_operator', 'Inspect selected returned analysis claims and retain explicit human dispositions.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-returned-comparison', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_comparison_operator', 'Compare multiple exact retained analyses against the same human question context.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-returned-analysis-batch', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_analysis_batch_operator', 'Import several exact raw analyses using one common question replay and author a comparison index.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-returned-analysis', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_returned_analysis_operator', 'Validate and retain untrusted returned-evidence analysis and exact UTF-8 quote ranges.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-manual-evidence-handoff', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_manual_evidence_handoff_operator', 'Export explicitly selected metadata or bounded exact UTF-8 evidence excerpts from retained manual intake.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-manual-intake', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_manual_intake_operator', 'Retain explicitly supplied opaque evidence bytes against exact selected manual collection items.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-followup-analysis', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_followup_analysis_operator', 'Import untrusted structured external AI proposals for the exact human-selected evidence follow-up worklist.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-followup', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_followup_operator', 'Export an explicitly selected human follow-up evidence worklist without original model or review-reason text.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-compare-workbench', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare_workbench_operator', 'Author exact private comparison review choices using a self-contained offline browser workbench.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-compare-review', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare_review_operator', 'Retain explicit private human dispositions of every compared external AI claim occurrence.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-compare', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare_operator', 'Compare independently retained external AI responses to the same exact scoped handoff.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-prepare', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_prepare_operator', 'Prepare strictly validated formatted model JSON for canonical local import.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-review', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_review_operator', 'Privately inspect untrusted returned external AI claims and retain explicit human dispositions.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator', 'Produce a compact private external AI evidence handoff and validate untrusted returned analysis.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-history', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_history_operator', 'Verify an explicit chain of independently pinned retained append artifacts.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-integrity', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_integrity_operator', 'Verify private retained append artifact integrity without following source paths.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-decision-refresh-append', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh_append_operator', 'Bind a retained fresh human decision to an authoritative current portfolio append.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-decision-refresh', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh_operator', 'Explicitly refresh retained human decisions against changed source-bound lineage.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-decision-append', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_append_operator', 'Bind retained explicit human decisions to the authoritative private portfolio append.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-collation', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_collation_operator', 'Collate explicit private worksheets and require explicit conflict resolution.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-review', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator', 'Export scoped offline trace alternatives and validate explicit human decisions.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_operator', 'Reconcile explicit trace occurrences across multiple retained packages.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-reauthor', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_reauthor_operator', 'Explicitly replace stale human question traces against the last supplied review.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-guard', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_guard_operator', 'Guard traced append selection against exact last supplied human review observation.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-source-history-render', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history_render_operator', 'Export an explicitly scoped offline source history review package.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-source-history', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_source_history_operator', 'Reproduce private human review observation history and compare exact citation dispositions.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-history', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_history_operator', 'Compare independently pinned private review progress artifacts across explicit observation order.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-reconcile', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator', 'Reconcile explicitly selected traced handoff jobs against the independently current portfolio.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-batch', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_batch_operator', 'Author exact explicit per-job question traces and private next session bindings.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-progress', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress_operator', 'Inspect independently retained human review dispositions across a prepared private handoff review package.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-queue', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_queue_operator', 'Reproduce private handoff returns and initialize explicitly selected fresh human review sessions.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-returns', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_returns_operator', 'Import independently pinned raw multi-job clarification returns for later human review.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff', 'customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_operator', 'Prepare and independently inspect bounded portable pending-supplement handoffs.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-continuation-portfolio', 'customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio_operator', 'Inspect disjoint parallel continuation plans and append exact returned sessions in retained arrival order.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-continuation-status', 'customer_pilot_followup_rounds_evidence_clarification_continuation_status_operator', 'Inspect prepared, reconciled and pending continuation supplements against exact retained coverage.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-continuation-resume', 'customer_pilot_followup_rounds_evidence_clarification_continuation_resume_operator', 'Append late returns against the original continuation plan and exact current coverage prefix.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-continuation-append', 'customer_pilot_followup_rounds_evidence_clarification_continuation_append_operator', 'Retain an append-only coverage index for exact returned continuation supplements.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-continuation', 'customer_pilot_followup_rounds_evidence_clarification_continuation_operator', 'Prepare explicitly selected new supplements for previously unselected retained source memberships.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-coverage', 'customer_pilot_followup_rounds_evidence_clarification_coverage_operator', 'Reconcile exact retained source coverage across separate clarification sessions without counting repeated evidence as new.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-dossier', 'customer_pilot_followup_rounds_evidence_clarification_dossier_operator', 'Inspect a bounded private human clarification dossier with original request, claim and retained source navigation.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-trace', 'customer_pilot_followup_rounds_evidence_clarification_trace_operator', 'Retain exact question-specific human clarification associations and selected versus cited source coverage.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-session', 'customer_pilot_followup_rounds_evidence_clarification_session_operator', 'Reuse exact private source bindings for fixed local clarification review operations.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-review', 'customer_pilot_followup_rounds_evidence_clarification_review_operator', 'Record explicit human claim and citation dispositions against exact retained clarification intake.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-comparison', 'customer_pilot_followup_rounds_evidence_clarification_comparison_operator', 'Compare separate declared human clarification and citation reviews without adjudicating.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-clarification-worksheet', 'customer_pilot_followup_rounds_evidence_clarification_worksheet_operator', 'Export an exact private offline human clarification review worksheet.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-supplement-intake', 'customer_pilot_followup_rounds_evidence_supplement_intake_operator', 'Reconcile untrusted clarification citations to exact original private sources.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-source-drilldown', 'customer_pilot_followup_rounds_evidence_source_drilldown_operator', 'Inspect exact structured pilot snapshot sources for selected original review items.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-question-drilldown', 'customer_pilot_followup_rounds_evidence_question_drilldown_operator', 'Reproduce explicit human evidence requests and inspect original retained declarations.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-batch-history', 'customer_pilot_followup_rounds_evidence_batch_history_operator', 'Retain exact ordered batch response history and withdrawals.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-client-workbench', 'customer_pilot_followup_rounds_evidence_client_workbench_operator', 'Export an exact private offline single-capsule client workbench.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-client', 'customer_pilot_followup_rounds_evidence_client_operator', 'Export a bounded manual evidence handoff for an existing authorized AI client.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-batch', 'customer_pilot_followup_rounds_evidence_batch_operator', 'Plan and retain explicit byte-bounded local evidence packets.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-batch-intake', 'customer_pilot_followup_rounds_evidence_batch_intake_operator', 'Reconcile exact partial advisory batch returns.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-question-review', 'customer_pilot_followup_rounds_evidence_question_review_operator', 'Retain explicit human review of untrusted advisory questions.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence', 'customer_pilot_followup_rounds_evidence_operator', 'Export bounded local evidence-only review capsules and reconcile untrusted advisory questions.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-evidence-response', 'customer_pilot_followup_rounds_evidence_response_operator', 'Validate exact evidence-cited advisory question responses without executing them.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-revision', 'customer_pilot_followup_rounds_revision_operator', 'Retain historical reviewer context across exact pilot revisions and start a fresh review.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds-queue', 'customer_pilot_followup_rounds_queue_operator', 'Reproduce bounded private review queue across exact retained rounds.', 'Pilot evaluation'),
    Command('customer-pilot-followup-rounds', 'customer_pilot_followup_rounds_operator', 'Reproduce exact multi-round private reviewer lineage and unselected adverse candidates.', 'Pilot evaluation'),
    Command('customer-pilot-followup-assignment', 'customer_pilot_followup_assignment_operator', 'Author exact guarded assignment amendments without replacing submitted reviews.', 'Pilot evaluation'),
    Command('customer-pilot-followup-intake-decision', 'customer_pilot_followup_intake_decision_operator', 'Retain explicit coordinator concern acknowledgment and selected review source.', 'Pilot evaluation'),
    Command('customer-pilot-followup-intake-history', 'customer_pilot_followup_intake_history_operator', 'Reproduce private candidate intake history and withdrawn reviewer returns.', 'Pilot evaluation'),
    Command('customer-pilot-followup-intake', 'customer_pilot_followup_intake_operator', 'Reconcile exact reviewer returns into an unadopted candidate declaration.', 'Pilot evaluation'),
    Command('customer-pilot-followup-revision', 'customer_pilot_followup_revision_operator', 'Compare exact append-only private follow-up inventories without transferring review authority.', 'Pilot evaluation'),
    Command('customer-pilot-followup-author', 'customer_pilot_followup_author_operator', 'Author exact private follow-up inputs with explicit digest confirmation.', 'Pilot evaluation'),
    Command('customer-pilot-followup-review-history', 'customer_pilot_followup_review_history_operator', 'Reproduce private human follow-up declarations and historical disputes.', 'Pilot evaluation'),
    Command('customer-pilot-followup-view', 'customer_pilot_followup_view_operator', 'Navigate pinned private follow-up pages and export minimized offline boards.', 'Pilot evaluation'),
    Command('customer-pilot-followup', 'customer_pilot_followup_operator', 'Reproduce private pilot follow-up and explicit retained human review.', 'Pilot evaluation'),
    Command('customer-pilot-continuity', 'customer_pilot_continuity_operator', 'Compare pinned private customer pilot snapshots while preserving earlier adverse findings.', 'Pilot evaluation'),
    Command('customer-pilot-dashboard', 'customer_pilot_dashboard_operator', 'Export consolidated private retained customer review with explicit evidence and cost gaps.', 'Pilot evaluation'),
    Command('customer-pilot-package-inspect', 'customer_pilot_package_inspect_operator', 'Verify retained customer package bytes and report identity links offline.', 'Pilot evaluation'),
    Command('customer-pilot-package', 'customer_pilot_package_operator', 'Reproduce one private customer pilot package from a pinned manifest.', 'Pilot evaluation'),
    Command('customer-pilot-joint-evidence', 'customer_pilot_joint_evidence_operator', 'Gate joint cost ratios on complete declared evidence-byte coverage.', 'Pilot evaluation'),
    Command('customer-pilot-joint-economics', 'customer_pilot_joint_economics_operator', 'Join reconciled cost allocations with declared qualification and safety.', 'Pilot evaluation'),
    Command('customer-pilot-cost-ledger', 'customer_pilot_cost_ledger_operator', 'Reconcile explicit source cost lines, allocated and unallocated amounts.', 'Pilot evaluation'),
    Command('customer-pilot-review', 'customer_pilot_review_operator', 'Export an offline review of exact retained customer pilot reports.', 'Pilot evaluation'),
    Command('customer-pilot-design', 'customer_pilot_design_operator', 'Freeze an explicit common comparison environment and isolated assistance configurations.', 'Pilot evaluation'),
    Command('customer-pilot-acceptance', 'customer_pilot_acceptance_operator', 'Apply explicit private customer pilot acceptance criteria.', 'Pilot evaluation'),
    Command('customer-pilot-outcomes', 'customer_pilot_outcome_bridge_operator', 'Compare pinned investigation outcomes against exact customer pilot occurrence contracts.', 'Pilot evaluation'),
    Command('customer-pilot', 'customer_pilot_operator', 'Reproduce private customer pilot outcome, effort, cost and evidence records.', 'Pilot evaluation'),
    Command('pilot-author', 'pilot_author_operator', 'Author exact private trial, review, criteria and tariff declarations.', 'Pilot evaluation'),
    Command('pilot-manifest', 'pilot_review_manifest_operator', 'Author exact private source bindings and diagnose shallow prerequisites.', 'Pilot evaluation'),
    Command('pilot-package-review', 'pilot_review_package_review_operator', 'Retain explicit package disposition in a new immutable source manifest.', 'Pilot evaluation'),
    Command('pilot-package-inspect', 'pilot_review_package_inspect_operator', 'Check exact retained package bytes without reopening original sources.', 'Pilot evaluation'),
    Command('pilot-package', 'pilot_review_package_operator', 'Reproduce one private pilot review package from a pinned source manifest.', 'Pilot evaluation'),
    Command('trial-brief-revision', 'worklist_trial_brief_revision_operator', 'Compare pinned pilot snapshots under unchanged declared standards.', 'Pilot evaluation'),
    Command('trial-brief-html', 'worklist_trial_brief_render_operator', 'Export an exact private offline HTML pilot view.', 'Pilot evaluation'),
    Command('trial-brief', 'worklist_trial_brief_operator', 'Join pilot criteria, cost coverage and explicit human dispositions.', 'Pilot evaluation'),
    Command('trial-economics', 'worklist_trial_economics_operator', 'Calculate explicit frozen trial cost scenarios with missing coverage.', 'Pilot evaluation'),
    Command('trial-policy', 'worklist_trial_policy_operator', 'Apply explicit frozen pilot criteria with conservative missingness bounds.', 'Pilot evaluation'),
    Command('trial-resolution', 'worklist_trial_resolution_operator', 'Retain explicit discrepancy resolution without majority voting.', 'Pilot evaluation'),
    Command('trial-agreement', 'worklist_trial_agreement_operator', 'Compare separate human declarations without inferring consensus.', 'Pilot evaluation'),
    Command('trial-adjudication', 'worklist_trial_adjudication_operator', 'Prepare label-masked human review and reconcile explicit judgments.', 'Pilot evaluation'),
    Command('trial-query', 'worklist_trial_query_operator', 'Retrieve bounded frozen trial pages or reproduce source custody.', 'Pilot evaluation'),
    Command('client-metrics', 'worklist_client_metrics_operator', 'Verify local timing and declared usage/cost scenarios offline.', 'Opt-in external client'),
)
_GROUPS = ('Local review', 'Advisory exchange', 'Opt-in external client', 'Pilot evaluation')
_BY_NAME = {command.name: command for command in COMMANDS}

# Fixed aliases keep the existing canonical registry and module bindings intact.
ALIASES = {
    'gap-checkpoint': 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint',
    'gap-checkpoint-verify': 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-verify',
    'gap-checkpoint-replay': 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-full-query-replay',
    'gap-checkpoint-evidence': 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence',
    'gap-checkpoint-bundle': 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-bundle',
    'gap-checkpoint-bundle-integrity': 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-bundle-integrity',
    'gap-checkpoint-context': 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-normalized-context',
    'gap-checkpoint-context-integrity': 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-normalized-context-integrity',
    'gap-checkpoint-context-refs': 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-normalized-context-references',
    'gap-checkpoint-citations': 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-normalized-context-citation-index',
    'gap-checkpoint-context-compare': 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-normalized-context-comparison',
    'gap-checkpoint-citation-audit': 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-normalized-context-citation-attachment',
    'gap-checkpoint-citation-workset': 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-checkpoint-target-evidence-normalized-context-citation-workset',
    'gap-chain-select': 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-select',
    'gap-chain-select-verify': 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-select-verify',
    'gap-chain-continue': 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-continue',
    'gap-chain-continue-verify': 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-continue-verify',
    'gap-chain-batch-export': 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-continue-batch-export',
    'gap-chain-compare': 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-compare',
    'gap-chain-report': 'manual-evidence-profile-branch-review-ledger-comparison-membership-tables-query-compact-gap-chain-report',
}


def help_text():
    lines = ['Usage: python -m evals.advisory_investigation COMMAND [OPERATION AND OPTIONS]', '',
             'Private local pilot workflow. No command is selected by default.',
             'All source digests and explicit local confirmations remain required.',
             'Use COMMAND --help for the existing operation-specific arguments.', '']
    for group in _GROUPS:
        lines.append(group + ':')
        for command in COMMANDS:
            if command.group == group:
                lines.append(f'  {command.name:<16} {command.description}')
        lines.append('')
    lines.append('Short private gap workflow aliases (same confirmations and digests):')
    for alias, name in ALIASES.items():
        lines.append(f'  {alias:<30} {_BY_NAME[name].description}')
    lines.append('')
    lines.extend(['External transmission is available only through the explicit client send operation.',
                  'The client requires separate exact disclosure and transmission confirmations.',
                  'Do not include provider credentials in command-line arguments.',
                  'No model output authorizes a task, policy, acceptance, or deployment.'])
    return '\n'.join(lines)


def main(argv=None):
    values = list(sys.argv[1:] if argv is None else argv)
    if not values or values == ['--help'] or values == ['-h']:
        print(help_text())
        return 0
    if values == ['commands']:
        print('\n'.join([*(command.name for command in COMMANDS), *ALIASES]))
        return 0
    command = _BY_NAME.get(ALIASES.get(values[0], values[0]))
    if command is None:
        # Do not echo arbitrary arguments, including accidental credentials
        # or private source paths, in the top-level error message.
        print('Unknown advisory investigation command; use --help.', file=sys.stderr)
        return 2
    remainder = values[1:] or ['--help']
    # The module name is selected only from the fixed registry. Never
    # construct a module or shell command from a user-controlled token.
    module = import_module(PREFIX + command.module)
    return module.main(remainder)


if __name__ == '__main__':
    raise SystemExit(main())
