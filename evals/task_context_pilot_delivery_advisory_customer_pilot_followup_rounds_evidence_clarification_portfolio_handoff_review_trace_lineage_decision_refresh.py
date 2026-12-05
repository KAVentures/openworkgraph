"""Review changed lineage before explicitly refreshing retained human decisions.

Previous and current lineage are separately reproduced. A package ordinal,
occurrence row digest or portfolio status may change even if the exact
trace remains. Exact source identity is compared; equivalent semantics,
chronology, revocation and automatic decision transfer are not inferred.
"""
from collections import Counter

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review as view
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision_append as origin
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-decision-refresh.v1'
PIN = 'advisory_customer_pilot_clarification_lineage_decision_refresh_sha256'
SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-decision-refresh-selection.v1'
RESULT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-decision-refresh-result.v1'
RESULT_PIN = 'advisory_customer_pilot_clarification_lineage_decision_refresh_result_sha256'
MAX_BYTES = 16 * 1024 * 1024
MAX_SPEC_BYTES = 512 * 1024
STATES = ('outside_previous_decision_scope', 'previously_deferred',
          'previous_selection_now_retained_exact_trace',
          'previous_selection_now_retained_different_trace',
          'previous_selection_last_review_not_supplied',
          'previous_selection_last_review_changed',
          'previous_exact_package_occurrence_eligible',
          'previous_package_missing_same_trace_alternative_eligible',
          'previous_package_missing_no_same_trace_alternative')
ACTIONS = ('defer', 'select_current_occurrence')
SELECTION_RELATIONS = ('not_selected', 'explicitly_reaffirmed_exact_prior_package_occurrence',
                       'explicitly_selected_same_trace_different_package',
                       'explicitly_selected_different_trace',
                       'explicitly_selected_after_previous_deferral')
FALSE_FIELDS = (*lineage.FALSE_FIELDS, 'previous_decision_modified',
                'prior_decision_automatically_transferred', 'prior_review_revoked',
                'current_portfolio_is_independently_latest_verified',
                'portfolio_append_transition_proven', 'reviewer_identity_authenticated')
FROZEN = ('prepared_review_package_sha256', 'frozen_population_sha256', 'baseline_coverage_sha256')
JOB_IDENTITY = ('job_ordinal', 'packet_sha256', 'supplement_sha256', 'plan_ordinal', 'continuation_ordinal')
TRACE_IDENTITY = (*lineage.TRANSITION_FIELDS, 'session_bytes_sha256', 'trace_specification_bytes_sha256')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _same_trace(before, after):
    return all(before[key] == after[key] for key in TRACE_IDENTITY)


def _candidate(row, previous):
    exact_trace = previous is not None and _same_trace(previous, row)
    same_package = previous is not None and row['trace_package_sha256'] == previous['trace_package_sha256']
    if same_package:
        require(exact_trace, 'Same immutable package occurrence has inconsistent trace identity')
    return {
        'package_ordinal': row['package_ordinal'], 'occurrence_row_sha256': digest(row),
        'trace_package_sha256': row['trace_package_sha256'], 'trace_sha256': row['trace_sha256'],
        'clarification_review_sha256': row['clarification_review_sha256'],
        'state': row['state'], 'append_candidate': row['append_candidate'],
        'same_exact_prior_trace': exact_trace, 'same_exact_prior_package_occurrence': same_package,
    }


def _state(job, previous, candidates, supplied):
    if not supplied:
        return STATES[0]
    if previous is None:
        return STATES[1]
    if not job['portfolio_pending']:
        return (STATES[2] if job['retained_trace_sha256'] == previous['trace_sha256']
                and job['retained_review_sha256'] == previous['clarification_review_sha256'] else STATES[3])
    if not job['last_review_binding_supplied']:
        return STATES[4]
    if job['last_supplied_review_sha256'] != previous['clarification_review_sha256']:
        return STATES[5]
    eligible = [row for row in candidates if row['append_candidate']]
    if any(row['same_exact_prior_package_occurrence'] for row in eligible):
        return STATES[6]
    if any(row['same_exact_prior_trace'] for row in eligible):
        return STATES[7]
    return STATES[8]


def project(kind, previous_result, previous_result_pin, previous_package_pin,
            old, old_pin, old_selection, old_selection_pin, new, new_pin):
    """Compare two explicit retained observations of the same frozen jobs.

    The new portfolio is supplied independently, not proven to descend
    from the old portfolio by this function. Nonmonotone retention is
    explicitly refused: a previously retained job cannot disappear or
    silently change its retained exact session identity.
    """
    require(kind in origin.KINDS and matrix.pin(previous_package_pin),
            'Independent exact original retained human decision required')
    old_jobs, prior_outcomes, _, old_chosen = origin._outcomes(
        kind, previous_result, previous_result_pin, old, old_pin, old_selection,
        old_selection_pin, allow_empty=True)
    _, new_jobs, by_job = view.validate_report(new, new_pin)
    require(old_pin != new_pin and all(old[key] == new[key] for key in FROZEN)
            and list(old_jobs) == list(new_jobs),
            'Different explicit lineage for the same frozen prepared job population required')
    rows, counts = [], Counter()
    for number, old_job in old_jobs.items():
        new_job = new_jobs[number]
        require(all(old_job[key] == new_job[key] for key in JOB_IDENTITY),
                'Frozen prepared job changed across supplied lineage')
        if not old_job['portfolio_pending']:
            require(not new_job['portfolio_pending']
                    and all(old_job[key] == new_job[key] for key in ('retained_session_ordinal',
                        'retained_review_sha256', 'retained_trace_sha256')),
                    'Previously retained prepared job cannot be silently removed or replaced')
        prior = old_chosen.get(number)
        human = prior_outcomes.get(number)
        candidates = [_candidate(row, prior) for row, _ in by_job[number]]
        state = _state(new_job, prior, candidates, human is not None)
        counts[state] += 1
        matching = [row for row in candidates if row['append_candidate']]
        rows.append({
            'job_ordinal': number, 'supplement_sha256': old_job['supplement_sha256'],
            'previous_lineage_job_row_sha256': digest(old_job),
            'current_lineage_job_row_sha256': digest(new_job),
            'previous_human_outcome_row_sha256': digest(human) if human is not None else None,
            'previous_decision_supplied': human is not None, 'previous_selection_supplied': prior is not None,
            'previous_occurrence_row_sha256': digest(prior) if prior else None,
            'previous_trace_package_sha256': prior['trace_package_sha256'] if prior else None,
            'previous_trace_sha256': prior['trace_sha256'] if prior else None,
            'previous_selected_review_sha256': prior['clarification_review_sha256'] if prior else None,
            'previous_last_supplied_review_sha256': old_job['last_supplied_review_sha256'],
            'current_last_supplied_review_sha256': new_job['last_supplied_review_sha256'],
            'current_portfolio_pending': new_job['portfolio_pending'],
            'current_retained_session_ordinal': new_job['retained_session_ordinal'],
            'current_retained_review_sha256': new_job['retained_review_sha256'],
            'current_retained_trace_sha256': new_job['retained_trace_sha256'],
            'state': state, 'current_occurrence_count': len(candidates),
            'current_matching_pending_occurrence_count': len(matching),
            'current_matching_exact_prior_package_occurrence_count':
                sum(row['same_exact_prior_package_occurrence'] for row in matching),
            'current_matching_exact_prior_trace_occurrence_count':
                sum(row['same_exact_prior_trace'] for row in matching),
            'refresh_decision_required': human is not None,
            'selection_refresh_available': human is not None and bool(matching),
            'current_occurrences': candidates,
        })
    selectable = sum(row['selection_refresh_available'] for row in rows)
    capacity = new['remaining_session_capacity']
    result = {
        'format': FORMAT, 'previous_decision_provenance_kind': kind,
        'previous_decision_package_sha256': previous_package_pin,
        'previous_decision_result_sha256': previous_result_pin,
        'previous_ordinary_selection_bytes_sha256': old_selection_pin,
        'previous_trace_lineage_sha256': old_pin, 'current_trace_lineage_sha256': new_pin,
        'previous_portfolio_sha256': old['current_portfolio_sha256'],
        'current_portfolio_sha256': new['current_portfolio_sha256'],
        'previous_last_supplied_progress_sha256': old['last_supplied_progress_sha256'],
        'current_last_supplied_progress_sha256': new['last_supplied_progress_sha256'],
        'prepared_review_package_sha256': new['prepared_review_package_sha256'],
        'frozen_population_sha256': new['frozen_population_sha256'],
        'prepared_job_count': len(rows), 'previous_resolved_job_count': len(prior_outcomes),
        'previous_selected_job_count': len(old_chosen),
        'previous_deferred_job_count': len(prior_outcomes) - len(old_chosen),
        'previous_omitted_job_count': len(rows) - len(prior_outcomes),
        'job_state_counts': {state: counts[state] for state in STATES},
        'current_remaining_session_capacity': capacity,
        'refresh_selectable_job_count': selectable,
        'max_selectable_distinct_job_count': min(selectable, capacity),
        'jobs': rows,
        'all_previous_resolved_jobs_require_explicit_new_decisions': True,
        'outside_previous_scope_not_implicitly_added': True,
        'new_lineage_is_explicit_not_independently_latest': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private decision refresh status exceeds byte budget')
    return result


def selection(status, expected, current, current_pin, choices, arrival):
    lineage._sealed(status, PIN, expected, FORMAT)
    _, jobs, _ = view.validate_report(current, current_pin)
    require(status['current_trace_lineage_sha256'] == current_pin
            and all(status.get(key) is False for key in FALSE_FIELDS),
            'Exact nonauthorizing current refresh status required')
    lookup = lineage._lookup(current, current_pin)
    rows = [row for row in status['jobs'] if row['refresh_decision_required']]
    require(isinstance(choices, (list, tuple)) and len(choices) == len(rows)
            and len(rows) == status['previous_resolved_job_count'],
            'Every previously resolved job requires an explicit new decision')
    require(isinstance(arrival, (list, tuple)) and len(arrival) <= len(rows),
            'Explicit complete selected arrival order required')
    selected, decisions = {}, []
    for row, choice in zip(rows, choices):
        require(isinstance(choice, (list, tuple)) and len(choice) == 5,
                'Exact refresh job, status row, decision and nullable occurrence required')
        number, row_pin, action, package, occurrence_pin = choice
        matrix.integer(number, 1, view.MAX_JOBS)
        require(number == row['job_ordinal'] and number in jobs and matrix.pin(row_pin)
                and digest(row) == row_pin and digest(jobs[number]) == row['current_lineage_job_row_sha256']
                and action in ACTIONS, 'Exact ordered previously resolved job refresh required')
        if action == ACTIONS[0]:
            require(package is None and occurrence_pin is None,
                    'Explicit refresh deferral cannot select an occurrence')
        else:
            matrix.integer(package, 1, current['trace_package_count'])
            require(row['selection_refresh_available'] is True and matrix.pin(occurrence_pin)
                    and (package, number) in lookup,
                    'Exact currently eligible refresh occurrence required')
            occurrence = lookup[package, number]
            require(occurrence['append_candidate'] is True and digest(occurrence) == occurrence_pin
                    and any(item['package_ordinal'] == package
                            and item['occurrence_row_sha256'] == occurrence_pin
                            and item['append_candidate'] is True for item in row['current_occurrences']),
                    'Refreshed occurrence is stale, blocked or outside exact job alternatives')
            selected[number] = (package, number, occurrence_pin)
        decisions.append({'job_ordinal': number, 'refresh_job_row_sha256': row_pin,
                          'decision': action, 'package_ordinal': package,
                          'occurrence_row_sha256': occurrence_pin})
    require(all(type(number) is int and number in selected for number in arrival)
            and len(arrival) == len(set(arrival)) == len(selected)
            and len(selected) <= status['max_selectable_distinct_job_count'],
            'Exact distinct final selected arrival order within current capacity required')
    if selected:
        lineage.selection(current, current_pin, [selected[number] for number in arrival])
    spec = {'format': SPEC, 'decision_refresh_sha256': expected, 'current_trace_lineage_sha256': current_pin,
            'job_decisions': decisions, 'declared_arrival_job_ordinals': list(arrival),
            'selection_order_is_declared_retained_arrival_order': True}
    require(len(canonical(spec)) <= MAX_SPEC_BYTES, 'Private refresh decision exceeds byte budget')
    return spec


def validate_selection(status, expected, current, current_pin, spec, spec_pin):
    matrix.exact(spec, ('format', 'decision_refresh_sha256', 'current_trace_lineage_sha256',
                        'job_decisions', 'declared_arrival_job_ordinals',
                        'selection_order_is_declared_retained_arrival_order'))
    require(matrix.pin(spec_pin) and digest(spec) == spec_pin and spec['format'] == SPEC
            and isinstance(spec['job_decisions'], list), 'Independent exact retained refresh decisions required')
    choices = []
    fields = ('job_ordinal', 'refresh_job_row_sha256', 'decision', 'package_ordinal', 'occurrence_row_sha256')
    for row in spec['job_decisions']:
        matrix.exact(row, fields)
        choices.append(tuple(row[key] for key in fields))
    require(selection(status, expected, current, current_pin, choices,
                      spec['declared_arrival_job_ordinals']) == spec,
            'Exact retained refresh decisions differ from independently current lineage')
    return spec


def resolve(status, expected, current, current_pin, spec, spec_pin):
    validate_selection(status, expected, current, current_pin, spec, spec_pin)
    order = spec['declared_arrival_job_ordinals']
    selected = {row['job_ordinal']: row for row in spec['job_decisions'] if row['decision'] == ACTIONS[1]}
    choices = [(selected[number]['package_ordinal'], number, selected[number]['occurrence_row_sha256'])
               for number in order]
    ordinary = lineage.selection(current, current_pin, choices) if choices else None
    ordinary_pin = digest(ordinary) if ordinary is not None else None
    chosen = lineage.validate_selection(current, current_pin, ordinary, ordinary_pin) if ordinary is not None else []
    by_job = {row['job_ordinal']: row for row in status['jobs']}
    chosen_by_job = {row['job_ordinal']: row for row in chosen}
    rows, counts = [], Counter()
    for row in spec['job_decisions']:
        number = row['job_ordinal']
        previous = by_job[number]
        occurrence = chosen_by_job.get(number)
        candidate = next((item for item in previous['current_occurrences']
                          if occurrence and item['occurrence_row_sha256'] == digest(occurrence)), None)
        if candidate is None:
            relation = SELECTION_RELATIONS[0]
        elif not previous['previous_selection_supplied']:
            relation = SELECTION_RELATIONS[4]
        elif candidate['same_exact_prior_package_occurrence']:
            relation = SELECTION_RELATIONS[1]
        elif candidate['same_exact_prior_trace']:
            relation = SELECTION_RELATIONS[2]
        else:
            relation = SELECTION_RELATIONS[3]
        counts[relation] += 1
        rows.append({
            'job_ordinal': number, 'previous_refresh_state': previous['state'],
            'refresh_decision_row_sha256': digest(row), 'decision': row['decision'],
            'selection_relation': relation,
            'previous_trace_sha256': previous['previous_trace_sha256'],
            'selected_package_ordinal': occurrence['package_ordinal'] if occurrence else None,
            'selected_occurrence_row_sha256': digest(occurrence) if occurrence else None,
            'selected_trace_sha256': occurrence['trace_sha256'] if occurrence else None,
            'declared_arrival_ordinal': order.index(number) + 1 if occurrence else None,
        })
    result = {
        'format': RESULT, 'decision_refresh_sha256': expected, 'refresh_selection_bytes_sha256': spec_pin,
        'previous_decision_package_sha256': status['previous_decision_package_sha256'],
        'current_trace_lineage_sha256': current_pin,
        'ordinary_lineage_selection_bytes_sha256': ordinary_pin,
        'append_selection_available': ordinary is not None,
        'prepared_job_count': status['prepared_job_count'], 'resolved_job_count': len(rows),
        'selected_job_count': len(chosen), 'deferred_job_count': len(rows) - len(chosen),
        'outside_previous_scope_count': status['previous_omitted_job_count'],
        'selection_relation_counts': {state: counts[state] for state in SELECTION_RELATIONS},
        'declared_arrival_job_ordinals': list(order), 'jobs': rows,
        'all_previous_resolved_jobs_explicitly_refreshed': True,
        'prior_decisions_not_reapplied_automatically': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[RESULT_PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private refresh result exceeds byte budget')
    return result, ordinary
