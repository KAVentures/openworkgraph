"""Compact, explicitly scoped handoff of retained append evidence to external AI.

All source artifacts are independently integrity-checked by the caller.
This projection contains only enumerated states, bounded counts, local
opaque reference aliases and artifact-level bindings. Stable source
identifiers, source paths, original free text and reviewer reasons are
never exported. It does not evaluate semantic relevance, authorize
distribution or assume the retained observation is the latest.
"""
from collections import Counter

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review as view
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_append as decision
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_refresh as refresh
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SCOPE = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-handoff-scope.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-handoff.v1'
PIN = 'advisory_customer_pilot_clarification_append_handoff_sha256'
KINDS = ('ordinary_lineage', 'human_decision', 'refreshed_human_decision')
MODES = ('job_summary', 'occurrence_detail')
TASKS = ('identify_evidence_gaps', 'compare_retained_alternatives',
         'plan_further_human_review', 'summarize_retained_progress')
OUTCOMES = ('newly_retained', 'not_selected_no_human_decision_record',
            'explicitly_deferred', 'outside_human_decision_scope')
MAX_SCOPE_BYTES = 16 * 1024
MAX_BYTES = 256 * 1024
MAX_REFERENCES = 1 + view.MAX_JOBS + lineage.MAX_OCCURRENCES
FALSE_FIELDS = (*lineage.FALSE_FIELDS, 'source_paths_included', 'original_free_text_included',
                'private_stable_source_identifiers_included', 'review_reason_digests_included',
                'source_inputs_independently_reproduced', 'human_author_identity_authenticated',
                'original_human_decision_independently_reproduced',
                'retained_receipt_assertions_are_source_proof', 'external_ai_invoked',
                'actual_latest_portfolio_independently_verified', 'business_outcome_verified',
                'external_distribution_authorized_by_scope')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _job_alias(ordinal):
    return 'J%02d' % matrix.integer(ordinal, 1, view.MAX_JOBS)


def _occurrence_alias(job, local):
    return '%s-O%02d' % (_job_alias(job), matrix.integer(local, 1, lineage.MAX_PACKAGES))


def scope(kind, package_pin, status, status_pin, jobs, mode, task):
    _, by_job, _ = view.validate_report(status, status_pin)
    require(kind in KINDS and matrix.pin(package_pin) and mode in MODES and task in TASKS
            and isinstance(jobs, (list, tuple)) and 1 <= len(jobs) <= len(by_job)
            and all(type(number) is int and number in by_job for number in jobs)
            and list(jobs) == sorted(set(jobs)),
            'Explicit package identity, ordered distinct prepared jobs, disclosure mode and task required')
    result = {
        'format': SCOPE, 'package_kind': kind, 'append_package_sha256': package_pin,
        'trace_lineage_sha256': status_pin, 'detail_mode': mode, 'analysis_task': task,
        'jobs': [{'job_ordinal': number, 'lineage_job_row_sha256': digest(by_job[number])}
                 for number in jobs],
        'no_external_distribution_authorized': True,
    }
    require(len(canonical(result)) <= MAX_SCOPE_BYTES, 'Private handoff scope exceeds byte budget')
    return result


def validate_scope(kind, package_pin, status, status_pin, spec, spec_pin):
    matrix.exact(spec, ('format', 'package_kind', 'append_package_sha256',
                         'trace_lineage_sha256', 'detail_mode', 'analysis_task',
                         'jobs', 'no_external_distribution_authorized'))
    require(matrix.pin(spec_pin) and digest(spec) == spec_pin and spec['format'] == SCOPE
            and isinstance(spec['jobs'], list), 'Independent exact retained handoff scope required')
    for row in spec['jobs']:
        matrix.exact(row, ('job_ordinal', 'lineage_job_row_sha256'))
    require(scope(kind, package_pin, status, status_pin, [row['job_ordinal'] for row in spec['jobs']],
                  spec['detail_mode'], spec['analysis_task']) == spec,
            'Exact retained handoff scope differs from package and job roster')
    return spec


def _outcome(number, selected, audit_rows):
    if number in selected:
        return OUTCOMES[0]
    if audit_rows is None:
        return OUTCOMES[1]
    require(number in audit_rows, 'Exact complete retained custody job roster required')
    state = audit_rows[number]['state']
    require(state in decision.STATES[1:], 'Nonselected retained audit job has a conflicting state')
    return OUTCOMES[2] if state == decision.STATES[1] else OUTCOMES[3]


def _denominator(rows):
    states = Counter(row['previous_lineage_state'] for row in rows)
    outcomes = Counter(row['retained_append_outcome'] for row in rows)
    return {
        'prepared_job_count': len(rows),
        'newly_retained_job_count': outcomes[OUTCOMES[0]],
        'previously_retained_job_count': sum(not row['previous_portfolio_pending'] for row in rows),
        'remaining_pending_job_count': sum(row['next_portfolio_pending'] for row in rows),
        'trace_occurrence_count': sum(row['trace_occurrence_count'] for row in rows),
        'matching_pending_occurrence_count_before_append':
            sum(row['matching_pending_occurrence_count_before_append'] for row in rows),
        'jobs_with_matching_pending_occurrences_before_append':
            sum(row['matching_pending_occurrence_count_before_append'] > 0 for row in rows),
        'previous_lineage_state_counts': {state: states[state] for state in lineage.JOB_STATES},
        'retained_append_outcome_counts': {state: outcomes[state] for state in OUTCOMES},
    }


def _rows(status, status_pin, selected, audit_rows, refresh_rows):
    _, jobs, by_job = view.validate_report(status, status_pin)
    chosen = {row['job_ordinal']: row for row in selected}
    require(len(chosen) == len(selected) and set(chosen) <= set(jobs),
            'Exact selected prepared job roster required')
    if audit_rows is not None:
        require(list(audit_rows) == list(jobs), 'Exact retained custody prepared job roster required')
    rows = []
    for number, job in jobs.items():
        occurrence = chosen.get(number)
        outcome = _outcome(number, chosen, audit_rows)
        previous_pending = job['portfolio_pending']
        next_pending = previous_pending and occurrence is None
        row = {
            'reference': _job_alias(number), 'job_ordinal': number,
            'previous_lineage_state': job['state'], 'retained_append_outcome': outcome,
            'previous_portfolio_pending': previous_pending, 'next_portfolio_pending': next_pending,
            'last_review_binding_supplied_before_append': job['last_review_binding_supplied'],
            'trace_occurrence_count': job['trace_occurrence_count'],
            'trace_occurrence_state_counts_before_append': dict(job['trace_occurrence_state_counts']),
            'matching_pending_occurrence_count_before_append': job['matching_pending_occurrence_count'],
            'distinct_matching_pending_trace_count_before_append': job['distinct_matching_pending_trace_count'],
            'declared_arrival_ordinal': list(chosen).index(number) + 1 if occurrence is not None else None,
            'selected_occurrence_reference': None,
            'refresh_selection_relation': None,
        }
        if audit_rows is not None:
            audit = audit_rows[number]
            require(audit['previous_portfolio_pending'] is previous_pending
                    and audit['next_portfolio_pending'] is next_pending
                    and audit['newly_retained_by_this_decision'] is (occurrence is not None),
                    'Exact retained audit and scoped append outcome differs')
        if refresh_rows is not None:
            relation = refresh_rows[number]['refreshed_selection_relation']
            require(relation is None or relation in refresh.SELECTION_RELATIONS,
                    'Exact retained refresh relation required')
            row['refresh_selection_relation'] = relation
        details = []
        for local, (item, item_pin) in enumerate(by_job[number], 1):
            alias = _occurrence_alias(number, local)
            selected_here = occurrence is not None and digest(occurrence) == item_pin
            if selected_here:
                require(row['selected_occurrence_reference'] is None, 'Repeated selected occurrence reference')
                row['selected_occurrence_reference'] = alias
            details.append({
                'reference': alias, 'job_reference': row['reference'],
                'declared_package_ordinal': item['package_ordinal'],
                'declared_observation_ordinal': item['observation_ordinal'],
                'previous_occurrence_state': item['state'],
                'previous_review_relation': item['last_review_relation'],
                'previous_portfolio_state': item['portfolio_state'],
                'structurally_eligible_before_append': item['append_candidate'],
                'selected_in_retained_append': selected_here,
                'selected_source_membership_count': item['selected_source_membership_count'],
            })
        require((row['selected_occurrence_reference'] is not None) is (occurrence is not None),
                'Exact selected occurrence is absent from original prepared job alternatives')
        rows.append((row, details))
    return rows


def project(kind, package_pin, integrity, integrity_pin, status, status_pin, selection, selection_pin,
            next_portfolio, transition, audit, spec, spec_pin):
    """Project only a caller-verified package into bounded external-AI context.

    The caller must recompute the integrity report from the original
    retained package. This module does not treat an untrusted digest
    or a report's assertion of verification as an independent source check.
    """
    validate_scope(kind, package_pin, status, status_pin, spec, spec_pin)
    lineage._sealed(integrity, 'advisory_customer_pilot_clarification_lineage_append_integrity_sha256',
                    integrity_pin, 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-append-integrity.v1')
    require(integrity['outer_receipt_sha256'] == package_pin
            and integrity['package_kind'] == kind
            and integrity['ordinary_lineage_selection_bytes_sha256'] == selection_pin
            and integrity['artifact_only_integrity_verified'] is True
            and integrity['source_inputs_reproduced'] is False
            and integrity['source_paths_followed'] is False,
            'Exact nonauthorizing retained package integrity result required')
    require(integrity['previous_portfolio_sha256'] == status['current_portfolio_sha256']
            and integrity['next_portfolio_sha256'] == transition['current_portfolio_sha256']
            and integrity['new_session_count'] == transition['new_session_count'],
            'Retained integrity and append transition identities differ')
    selected = lineage.validate_transition(status, selection, selection_pin, next_portfolio, transition)
    require(integrity['new_session_count'] == len(selected),
            'Retained selected session denominator differs')
    if kind == KINDS[0]:
        require(audit is None and integrity['retained_human_decision_audit_present'] is False,
                'Ordinary append cannot infer human decision outcomes')
        audit_rows = None
    else:
        require(isinstance(audit, dict) and integrity['retained_human_decision_audit_present'] is True,
                'Exact retained human decision audit required')
        audit_rows = {row['job_ordinal']: row for row in audit['jobs']}
        require(len(audit_rows) == len(audit['jobs']), 'Distinct retained custody job identities required')
    all_rows = _rows(status, status_pin, selected, audit_rows,
                     audit_rows if kind == KINDS[2] else None)
    selected_numbers = {row['job_ordinal'] for row in spec['jobs']}
    original = [row for row, _ in all_rows]
    scoped, omitted, references = [], [], ['S']
    for row, details in all_rows:
        if row['job_ordinal'] not in selected_numbers:
            omitted.append(row)
            continue
        visible = dict(row)
        references.append(row['reference'])
        if spec['detail_mode'] == MODES[1]:
            visible['occurrences'] = details
            references.extend(item['reference'] for item in details)
        else:
            # Even local occurrence aliases are omitted when detailed
            # alternatives were not explicitly included in this scope.
            visible.pop('selected_occurrence_reference')
        scoped.append(visible)
    require(len(references) == len(set(references)) <= MAX_REFERENCES
            and len(original) == integrity['prepared_job_count']
            and len(scoped) + len(omitted) == len(original),
            'Exact bounded local handoff references and job denominator required')
    result = {
        'format': FORMAT, 'append_package_kind': kind, 'append_package_sha256': package_pin,
        'artifact_integrity_sha256': integrity_pin, 'scope_bytes_sha256': spec_pin,
        'analysis_task': spec['analysis_task'], 'detail_mode': spec['detail_mode'],
        'scope_is_not_distribution_permission': True,
        'verification_level': 'retained_artifact_integrity_only',
        'original': _denominator(original), 'selected': _denominator(scoped), 'omitted': _denominator(omitted),
        'previous_session_count': integrity['previous_session_count'],
        'new_session_count': integrity['new_session_count'],
        'next_session_count': integrity['next_session_count'],
        'remaining_session_capacity_after_append': integrity['remaining_session_capacity'],
        'declared_package_count_before_append': status['trace_package_count'],
        'declared_observation_count_before_append': status['observation_count'],
        'retained_human_decision_audit_present': integrity['retained_human_decision_audit_present'],
        'summary_reference': 'S', 'reference_roster': references, 'jobs': scoped,
        'all_occurrences_for_scoped_jobs_included': spec['detail_mode'] == MODES[1],
        'omitted_job_details_not_included': True, 'reference_aliases_local_to_this_handoff': True,
        'source_membership_counts_not_unique_people_or_business_outcomes': True,
        'previous_eligibility_not_current_authorization': True,
        'no_business_semantic_judgment_performed': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private compact external AI handoff exceeds byte budget')
    return result
