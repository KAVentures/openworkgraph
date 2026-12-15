"""Collate explicitly retained scoped human decisions without adjudicating them.

Several independent private declarations may cover overlapping jobs. A
selected trace, an explicit deferral, and absent scope are distinct.
Agreement is descriptive, not evidence of independence, legitimacy,
approval or relevance. Even unanimous selection requires a new explicit
operator choice before an ordinary append selection can be produced.
"""
from collections import Counter

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision as decision
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-decision-collation.v1'
PIN = 'advisory_customer_pilot_clarification_lineage_decision_collation_sha256'
SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-collation-resolution.v1'
RESULT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-collation-result.v1'
RESULT_PIN = 'advisory_customer_pilot_clarification_lineage_collation_result_sha256'
MAX_DECLARATIONS = 12
MAX_BYTES = 8 * 1024 * 1024
MAX_SPEC_BYTES = 512 * 1024
STATES = ('no_supplied_decision', 'all_supplied_defer',
          'all_supplied_select_same_occurrence', 'all_supplied_select_same_trace_different_occurrences',
          'different_selected_traces', 'mixed_defer_and_select')
RESOLUTIONS = ('defer', 'select_declared_occurrence')
FALSE_FIELDS = (*decision.FALSE_FIELDS, 'declaration_authors_authenticated',
                'declarations_independently_authored_verified',
                'agreement_treated_as_approval', 'automatic_resolution_performed',
                'unobserved_declarations_ruled_out')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _state(rows):
    if not rows:
        return STATES[0]
    selected = [row for row in rows if row['decision'] == decision.STATES[1]]
    if not selected:
        return STATES[1]
    if len(selected) != len(rows):
        return STATES[5]
    if len({row['occurrence_row_sha256'] for row in selected}) == 1:
        return STATES[2]
    if len({row['trace_sha256'] for row in selected}) == 1:
        return STATES[3]
    return STATES[4]


def _aggregate_job(job, rows, declarations):
    selected = [row for row in rows if row['decision'] == decision.STATES[1]]
    groups = {}
    for row in selected:
        key = row['package_ordinal'], row['occurrence_row_sha256']
        if key not in groups:
            groups[key] = {'package_ordinal': row['package_ordinal'],
                           'occurrence_row_sha256': row['occurrence_row_sha256'],
                           'trace_sha256': row['trace_sha256'],
                           'declaration_ordinals': []}
        groups[key]['declaration_ordinals'].append(row['declaration_ordinal'])
    choices = sorted(groups.values(), key=lambda row: row['package_ordinal'])
    state = _state(rows)
    return {
        'job_ordinal': job['job_ordinal'], 'lineage_job_row_sha256': digest(job),
        'lineage_job_state': job['state'], 'state': state,
        'matching_pending_occurrence_count': job['matching_pending_occurrence_count'],
        'supplied_decision_count': len(rows), 'omitted_from_declaration_count': declarations - len(rows),
        'explicit_defer_count': len(rows) - len(selected), 'explicit_select_count': len(selected),
        'distinct_declared_occurrence_count': len(choices),
        'distinct_declared_trace_count': len({row['trace_sha256'] for row in selected}),
        'selection_resolution_available': bool(choices),
        'every_supplied_decision_requires_explicit_resolution': bool(rows),
        'declaration_decisions': rows, 'declared_occurrences': choices,
    }


def project(report, expected, declarations):
    """Validate all declarations from the same exact current lineage.

    declarations consists of ordered tuples of
    (scope, scope_pin, template_pin, declaration, declaration_pin).
    Duplicate declaration bytes are rejected, not counted as independent
    support. Different declarations may still share an author; this
    function authenticates no person or declaration provenance.
    """
    _, jobs, _ = review.validate_report(report, expected)
    require(isinstance(declarations, (tuple, list))
            and 1 <= len(declarations) <= MAX_DECLARATIONS,
            'Explicit bounded retained human declaration roster required')
    lookup = lineage._lookup(report, expected)
    by_job = {number: [] for number in jobs}
    seen, roster = set(), []
    for ordinal, entry in enumerate(declarations, 1):
        require(isinstance(entry, (tuple, list)) and len(entry) == 5,
                'Exact scope, template and human declaration required')
        scope, scope_pin, template_pin, value, value_pin = entry
        require(matrix.pin(value_pin) and value_pin not in seen,
                'Repeated exact human declaration cannot be counted twice')
        seen.add(value_pin)
        result, selection = decision.project(report, expected, scope, scope_pin,
                                             template_pin, value, value_pin)
        local = []
        for row in value['jobs']:
            job = row['job_ordinal']
            occurrence = lookup[row['package_ordinal'], job] if row['decision'] == decision.STATES[1] else None
            record = {
                'declaration_ordinal': ordinal, 'human_declaration_bytes_sha256': value_pin,
                'human_decision_row_sha256': digest(row), 'decision': row['decision'],
                'package_ordinal': occurrence['package_ordinal'] if occurrence else None,
                'occurrence_row_sha256': digest(occurrence) if occurrence else None,
                'trace_sha256': occurrence['trace_sha256'] if occurrence else None,
            }
            by_job[job].append(record)
            local.append(job)
        roster.append({
            'declaration_ordinal': ordinal, 'scope_bytes_sha256': scope_pin,
            'decision_template_bytes_sha256': template_pin,
            'human_declaration_bytes_sha256': value_pin, 'decision_result_sha256': result[decision.PIN],
            'ordinary_lineage_selection_bytes_sha256': digest(selection) if selection is not None else None,
            'scoped_job_ordinals': local, 'selected_job_count': result['selected_job_count'],
            'explicitly_deferred_job_count': result['explicitly_deferred_job_count'],
            'declared_arrival_job_ordinals': result['declared_arrival_job_ordinals'],
        })
    rows = [_aggregate_job(job, by_job[number], len(roster)) for number, job in jobs.items()]
    counts = Counter(row['state'] for row in rows)
    selectable = sum(row['selection_resolution_available'] for row in rows)
    capacity = report['remaining_session_capacity']
    result = {
        'format': FORMAT, 'trace_lineage_sha256': expected,
        'current_portfolio_sha256': report['current_portfolio_sha256'],
        'last_supplied_progress_sha256': report['last_supplied_progress_sha256'],
        'prepared_job_count': len(rows), 'declaration_count': len(roster),
        'supplied_job_decision_count': sum(row['supplied_decision_count'] for row in rows),
        'omitted_job_declaration_pair_count': sum(row['omitted_from_declaration_count'] for row in rows),
        'explicit_defer_count': sum(row['explicit_defer_count'] for row in rows),
        'explicit_select_count': sum(row['explicit_select_count'] for row in rows),
        'job_state_counts': {state: counts[state] for state in STATES},
        'jobs_with_supplied_decisions_count': len(rows) - counts[STATES[0]],
        'jobs_with_declared_selection_count': selectable,
        'remaining_session_capacity': capacity,
        'max_selectable_distinct_job_count': min(selectable, capacity),
        'declarations': roster, 'jobs': rows,
        'declaration_order_is_explicit_not_chronology': True,
        'each_declaration_arrival_order_preserved_separately': True,
        'omission_is_not_deferral': True, 'agreement_requires_explicit_new_resolution': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private decision collation exceeds byte budget')
    return result


def resolution(collation, expected, report, report_pin, choices, arrival):
    lineage._sealed(collation, PIN, expected, FORMAT)
    require(collation['trace_lineage_sha256'] == report_pin
            and all(collation[key] is False for key in FALSE_FIELDS),
            'Exact nonauthorizing current collation required')
    _, jobs, _ = review.validate_report(report, report_pin)
    lookup = lineage._lookup(report, report_pin)
    rows = [row for row in collation['jobs'] if row['supplied_decision_count']]
    require(isinstance(choices, (list, tuple)) and len(choices) == len(rows)
            and len(rows) == collation['jobs_with_supplied_decisions_count'],
            'Every job with a supplied decision requires explicit resolution')
    require(isinstance(arrival, (list, tuple)) and len(arrival) <= len(rows),
            'Explicit final retained arrival order required')
    selected, decisions = {}, []
    for original, choice in zip(rows, choices):
        require(isinstance(choice, (tuple, list)) and len(choice) == 5,
                'Exact collation job, resolution and nullable occurrence required')
        number, row_pin, action, package, occurrence_pin = choice
        matrix.integer(number, 1, review.MAX_JOBS)
        require(number == original['job_ordinal'] and number in jobs
                and matrix.pin(row_pin) and row_pin == digest(original)
                and digest(jobs[number]) == original['lineage_job_row_sha256']
                and action in RESOLUTIONS,
                'Exact ordered supplied job resolution required')
        if action == RESOLUTIONS[0]:
            require(package is None and occurrence_pin is None,
                    'Explicit deferral cannot select an occurrence')
        else:
            matrix.integer(package, 1, report['trace_package_count'])
            require(matrix.pin(occurrence_pin) and (package, number) in lookup,
                    'Exact current declared occurrence required')
            occurrence = lookup[package, number]
            require(occurrence['append_candidate'] is True and digest(occurrence) == occurrence_pin
                    and any(row['package_ordinal'] == package
                            and row['occurrence_row_sha256'] == occurrence_pin
                            for row in original['declared_occurrences']),
                    'Resolution must choose an exact current occurrence explicitly selected in a supplied declaration')
            selected[number] = (package, number, occurrence_pin)
        decisions.append({'job_ordinal': number, 'collation_job_row_sha256': row_pin,
                          'resolution': action, 'package_ordinal': package,
                          'occurrence_row_sha256': occurrence_pin})
    require(all(type(number) is int and number in selected for number in arrival)
            and len(arrival) == len(set(arrival)) == len(selected)
            and len(selected) <= collation['max_selectable_distinct_job_count'],
            'Exact distinct final selected arrival order within current capacity required')
    if selected:
        lineage.selection(report, report_pin, [selected[number] for number in arrival])
    spec = {'format': SPEC, 'decision_collation_sha256': expected,
            'trace_lineage_sha256': report_pin, 'job_resolutions': decisions,
            'declared_arrival_job_ordinals': list(arrival),
            'selection_order_is_declared_retained_arrival_order': True}
    require(len(canonical(spec)) <= MAX_SPEC_BYTES, 'Private collation resolution exceeds byte budget')
    return spec


def validate_resolution(collation, expected, report, report_pin, spec, spec_pin):
    matrix.exact(spec, ('format', 'decision_collation_sha256', 'trace_lineage_sha256',
                        'job_resolutions', 'declared_arrival_job_ordinals',
                        'selection_order_is_declared_retained_arrival_order'))
    require(matrix.pin(spec_pin) and digest(spec) == spec_pin and spec['format'] == SPEC
            and isinstance(spec['job_resolutions'], list), 'Independent exact collation resolution required')
    choices = []
    fields = ('job_ordinal', 'collation_job_row_sha256', 'resolution', 'package_ordinal',
              'occurrence_row_sha256')
    for row in spec['job_resolutions']:
        matrix.exact(row, fields)
        choices.append(tuple(row[key] for key in fields))
    require(resolution(collation, expected, report, report_pin, choices,
                       spec['declared_arrival_job_ordinals']) == spec,
            'Exact retained collation resolution differs')
    return spec


def resolve(collation, expected, report, report_pin, spec, spec_pin):
    validate_resolution(collation, expected, report, report_pin, spec, spec_pin)
    order = spec['declared_arrival_job_ordinals']
    selected = {row['job_ordinal']: row for row in spec['job_resolutions']
                if row['resolution'] == RESOLUTIONS[1]}
    choices = [(selected[number]['package_ordinal'], number, selected[number]['occurrence_row_sha256'])
               for number in order]
    ordinary = lineage.selection(report, report_pin, choices) if choices else None
    ordinary_pin = digest(ordinary) if ordinary is not None else None
    chosen = lineage.validate_selection(report, report_pin, ordinary, ordinary_pin) if ordinary is not None else []
    by_job = {row['job_ordinal']: row for row in collation['jobs']}
    chosen_by_job = {row['job_ordinal']: row for row in chosen}
    rows = []
    for resolution_row in spec['job_resolutions']:
        number = resolution_row['job_ordinal']
        original = by_job[number]
        occurrence = chosen_by_job.get(number)
        supporting = [row['declaration_ordinal'] for row in original['declaration_decisions']
                      if occurrence and row['occurrence_row_sha256'] == digest(occurrence)]
        rows.append({
            'job_ordinal': number, 'prior_collation_state': original['state'],
            'resolution_row_sha256': digest(resolution_row),
            'resolution': resolution_row['resolution'],
            'selected_package_ordinal': occurrence['package_ordinal'] if occurrence else None,
            'selected_occurrence_row_sha256': digest(occurrence) if occurrence else None,
            'selected_trace_sha256': occurrence['trace_sha256'] if occurrence else None,
            'declarations_selecting_exact_occurrence': supporting,
            'declarations_explicitly_deferring_count': original['explicit_defer_count'],
            'other_declared_occurrence_count': original['distinct_declared_occurrence_count'] - int(occurrence is not None),
            'declared_arrival_ordinal': order.index(number) + 1 if occurrence else None,
        })
    result = {
        'format': RESULT, 'decision_collation_sha256': expected,
        'trace_lineage_sha256': report_pin, 'resolution_bytes_sha256': spec_pin,
        'ordinary_lineage_selection_bytes_sha256': ordinary_pin,
        'append_selection_available': ordinary is not None,
        'prepared_job_count': collation['prepared_job_count'],
        'resolved_job_count': len(rows),
        'selected_job_count': len(chosen), 'deferred_job_count': len(rows) - len(chosen),
        'jobs_without_supplied_decision_count': collation['prepared_job_count'] - len(rows),
        'declared_arrival_job_ordinals': list(order), 'jobs': rows,
        'every_job_with_supplied_decision_explicitly_resolved': True,
        'supplied_arrival_orders_not_automatically_merged': True,
        'resolution_does_not_authenticate_or_override_prior_review': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[RESULT_PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private collation result exceeds byte budget')
    return result, ordinary
