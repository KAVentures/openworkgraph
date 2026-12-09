"""Explicit private decision worksheet for scoped lineage review.

The blank worksheet has no selected trace and no declared arrival order.
Import requires a separate complete human declaration: every scoped job
must be explicitly deferred or select exactly one eligible occurrence.
The ordinary lineage selector remains authoritative. A declaration to
defer all jobs is valid but cannot produce an append selection.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review as view
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

TEMPLATE = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-decision-template.v1'
DECLARATION = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-human-decision.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-decision-result.v1'
PIN = 'advisory_customer_pilot_clarification_lineage_decision_result_sha256'
MAX_BYTES = 2 * 1024 * 1024
MAX_TEMPLATE_BYTES = 512 * 1024
MAX_DECLARATION_BYTES = 512 * 1024
STATES = ('defer', 'select_occurrence')
FIELDS = ('job_ordinal', 'lineage_job_row_sha256', 'decision', 'package_ordinal',
          'occurrence_row_sha256')
FALSE_FIELDS = (*lineage.FALSE_FIELDS, 'reviewer_identity_authenticated',
                'semantic_relevance_verified', 'decision_authorizes_execution',
                'reviewed_source_truth_established', 'prior_index_modified')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def template(report, expected, scope, scope_pin):
    scoped = view.project(report, expected, scope, scope_pin)
    require(scoped['decision_authoring_available'] is True
            and scope['disclosure_mode'] == view.MODES[1],
            'Exact-identity scoped review required for human decision template')
    jobs = []
    for row in scoped['jobs']:
        jobs.append({
            'job_ordinal': row['job_ordinal'],
            'lineage_job_row_sha256': row['lineage_job_row_sha256'],
            'decision': None, 'package_ordinal': None, 'occurrence_row_sha256': None,
        })
    result = {
        'format': TEMPLATE, 'trace_lineage_sha256': expected,
        'scope_bytes_sha256': scope_pin, 'scoped_view_sha256': scoped[view.PIN],
        'remaining_session_capacity': scoped['remaining_session_capacity'],
        'jobs': jobs, 'declared_arrival_job_ordinals': [],
        'human_decision_required_for_every_scoped_job': True,
        'automatic_selection_performed': False, 'execution_authorized': False,
        'external_distribution_authorized': False,
    }
    require(len(canonical(result)) <= MAX_TEMPLATE_BYTES,
            'Private blank lineage decision template exceeds byte budget')
    return result


def declaration(report, expected, scope, scope_pin, template_pin, choices, arrival):
    blank = template(report, expected, scope, scope_pin)
    require(matrix.pin(template_pin) and digest(blank) == template_pin,
            'Independent exact blank review worksheet digest required')
    require(isinstance(choices, (list, tuple)) and len(choices) == len(blank['jobs']),
            'Every scoped prepared job requires one explicit human decision')
    require(isinstance(arrival, (list, tuple)) and len(arrival) <= len(choices),
            'Explicit complete selected arrival order required')
    by_job = {row['job_ordinal']: row for row in report['jobs']}
    by_occurrence = lineage._lookup(report, expected)
    rows, selected = [], {}
    for original, choice in zip(blank['jobs'], choices):
        require(isinstance(choice, (tuple, list)) and len(choice) == len(FIELDS),
                'Explicit job identity, decision and nullable occurrence required')
        row = dict(zip(FIELDS, choice))
        job = matrix.integer(row['job_ordinal'], 1, view.MAX_JOBS)
        require(job == original['job_ordinal']
                and row['lineage_job_row_sha256'] == original['lineage_job_row_sha256']
                and row['decision'] in STATES,
                'Exact ordered scoped job decision required')
        package, pin = row['package_ordinal'], row['occurrence_row_sha256']
        if row['decision'] == STATES[0]:
            require(package is None and pin is None, 'Deferred job cannot retain an occurrence selection')
        else:
            matrix.integer(package, 1, report['trace_package_count'])
            require(matrix.pin(pin) and (package, job) in by_occurrence,
                    'Exact selected package and occurrence required')
            occurrence = by_occurrence[package, job]
            require(occurrence['append_candidate'] is True and occurrence['state'] == lineage.STATES[0]
                    and digest(occurrence) == pin
                    and pin in by_job[job]['matching_occurrence_row_sha256s'],
                    'Selected trace is stale, blocked or outside exact current alternatives')
            selected[job] = (package, job, pin)
        rows.append(row)
    require(all(type(job) is int and job in selected for job in arrival)
            and len(arrival) == len(set(arrival)) == len(selected),
            'Arrival roster must contain every selected job exactly once and no deferred jobs')
    require(len(selected) <= report['max_selectable_distinct_job_count'],
            'Explicit decisions exceed independently current remaining capacity')
    if selected:
        lineage.selection(report, expected, [selected[job] for job in arrival])
    result = {
        'format': DECLARATION, 'trace_lineage_sha256': expected,
        'scope_bytes_sha256': scope_pin, 'decision_template_bytes_sha256': template_pin,
        'jobs': rows, 'declared_arrival_job_ordinals': list(arrival),
        'selection_order_is_declared_retained_arrival_order': True,
        'automatic_selection_performed': False, 'execution_authorized': False,
        'external_distribution_authorized': False,
    }
    require(len(canonical(result)) <= MAX_DECLARATION_BYTES,
            'Private human lineage declaration exceeds byte budget')
    return result


def validate_declaration(report, expected, scope, scope_pin, template_pin, value, value_pin):
    matrix.exact(value, ('format', 'trace_lineage_sha256', 'scope_bytes_sha256',
                         'decision_template_bytes_sha256', 'jobs', 'declared_arrival_job_ordinals',
                         'selection_order_is_declared_retained_arrival_order',
                         'automatic_selection_performed', 'execution_authorized',
                         'external_distribution_authorized'))
    require(matrix.pin(value_pin) and digest(value) == value_pin
            and value['format'] == DECLARATION and isinstance(value['jobs'], list),
            'Independent exact retained human lineage declaration required')
    choices = []
    for row in value['jobs']:
        matrix.exact(row, FIELDS)
        choices.append(tuple(row[key] for key in FIELDS))
    rebuilt = declaration(report, expected, scope, scope_pin, template_pin,
                          choices, value['declared_arrival_job_ordinals'])
    require(rebuilt == value, 'Exact retained human lineage declaration differs')
    return rebuilt


def project(report, expected, scope, scope_pin, template_pin, value, value_pin):
    validated = validate_declaration(report, expected, scope, scope_pin, template_pin, value, value_pin)
    scoped = view.project(report, expected, scope, scope_pin)
    by_job = {row['job_ordinal']: row for row in scoped['jobs']}
    decisions = Counter(row['decision'] for row in validated['jobs'])
    selected = {row['job_ordinal']: row for row in validated['jobs'] if row['decision'] == STATES[1]}
    order = validated['declared_arrival_job_ordinals']
    choices = [(selected[job]['package_ordinal'], job, selected[job]['occurrence_row_sha256'])
               for job in order]
    spec = lineage.selection(report, expected, choices) if choices else None
    pin = digest(spec) if spec is not None else None
    chosen = lineage.validate_selection(report, expected, spec, pin) if spec is not None else []
    selected_by_job = {row['job_ordinal']: row for row in chosen}
    rows = []
    for row in validated['jobs']:
        job = by_job[row['job_ordinal']]
        occurrence = selected_by_job.get(row['job_ordinal'])
        rows.append({
            'job_ordinal': row['job_ordinal'], 'human_decision_row_sha256': digest(row),
            'decision': row['decision'],
            'matching_pending_occurrence_count': job['matching_pending_occurrence_count'],
            'distinct_matching_pending_trace_count': job['distinct_matching_pending_trace_count'],
            'selected_package_ordinal': occurrence['package_ordinal'] if occurrence else None,
            'selected_occurrence_row_sha256': digest(occurrence) if occurrence else None,
            'selected_trace_sha256': occurrence['trace_sha256'] if occurrence else None,
            'declared_arrival_ordinal': order.index(row['job_ordinal']) + 1 if occurrence else None,
            'other_matching_pending_occurrences_not_selected_count':
                job['matching_pending_occurrence_count'] - int(occurrence is not None),
        })
    count = len(selected)
    result = {
        'format': FORMAT, 'trace_lineage_sha256': expected, 'scope_bytes_sha256': scope_pin,
        'scoped_view_sha256': scoped[view.PIN], 'decision_template_bytes_sha256': template_pin,
        'human_declaration_bytes_sha256': value_pin, 'ordinary_lineage_selection_bytes_sha256': pin,
        'append_selection_available': spec is not None,
        'all_scoped_jobs_have_explicit_decisions': True,
        'all_scoped_jobs_deferred': count == 0,
        'original_prepared_job_count': scoped['original']['prepared_job_count'],
        'scoped_prepared_job_count': scoped['selected']['prepared_job_count'],
        'omitted_prepared_job_count': scoped['omitted']['prepared_job_count'],
        'selected_job_count': count, 'explicitly_deferred_job_count': decisions[STATES[0]],
        'deferred_jobs_with_matching_pending_occurrences_count':
            sum(row['decision'] == STATES[0] and row['matching_pending_occurrence_count'] > 0 for row in rows),
        'remaining_session_capacity_at_inspection': scoped['remaining_session_capacity'],
        'hypothetical_remaining_capacity_after_selected_append':
            scoped['remaining_session_capacity'] - count,
        'declared_arrival_job_ordinals': list(order), 'jobs': rows,
        'deferred_jobs_not_treated_as_rejected_or_retained': True,
        'omitted_jobs_have_no_inferred_decision': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private human lineage decision result exceeds byte budget')
    return result, deepcopy(spec)
