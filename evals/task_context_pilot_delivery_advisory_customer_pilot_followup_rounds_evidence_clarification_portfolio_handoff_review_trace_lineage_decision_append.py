"""Bind exact human decision outcomes to independently reproduced append products.

This is local artifact custody, not reviewer authentication or business
approval. A single human declaration and a multi-declaration collation
both produce the same ordinary lineage selection format. The originating
decision, including its nonselected denominator and its explicit arrival
order, must match the ordinary selection and authoritative transition.
"""
from collections import Counter

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage as lineage
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review as view
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_decision as decision
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_collation as collation
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-lineage-decision-append-audit.v1'
PIN = 'advisory_customer_pilot_clarification_lineage_decision_append_audit_sha256'
KINDS = ('single_declaration', 'collated_declarations')
STATES = ('selected_exact_session', 'explicitly_deferred', 'outside_decision_scope')
MAX_BYTES = 8 * 1024 * 1024
FALSE_FIELDS = (*lineage.FALSE_FIELDS, 'reviewer_identity_authenticated',
                'declaration_authors_authenticated', 'agreement_treated_as_approval',
                'decision_authorizes_execution', 'semantic_relevance_verified',
                'original_review_package_modified', 'previous_index_modified',
                'atomic_source_snapshot_established')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _sealed(value, pin, field, format_name):
    lineage._sealed(value, field, pin, format_name)


def _identity_fields(kind):
    if kind == KINDS[0]:
        return decision.FORMAT, decision.PIN, 'selected_job_count', 'explicitly_deferred_job_count', 'omitted_prepared_job_count'
    require(kind == KINDS[1], 'Explicit supported human decision provenance kind required')
    return collation.RESULT, collation.RESULT_PIN, 'selected_job_count', 'deferred_job_count', 'jobs_without_supplied_decision_count'


def _outcomes(kind, result, result_pin, status, status_pin, selection, selection_pin, *, allow_empty=False):
    """Validate the source-reproduced decision outcome's exact selected identities."""
    fmt, field, selected_key, deferred_key, omitted_key = _identity_fields(kind)
    _sealed(result, result_pin, field, fmt)
    _, jobs, _ = view.validate_report(status, status_pin)
    require(result['trace_lineage_sha256'] == status_pin
            and result['ordinary_lineage_selection_bytes_sha256'] == selection_pin
            and result['append_selection_available'] is (selection is not None)
            and (selection is not None or allow_empty is True)
            and all(result.get(key) is False for key in lineage.FALSE_FIELDS),
            'Exact nonauthorizing human decision with selected occurrence required')
    flags = decision.FALSE_FIELDS if kind == KINDS[0] else collation.FALSE_FIELDS
    require(all(result.get(key) is False for key in flags),
            'Human decision outcome cannot carry inferred authorization')
    if selection is None:
        require(selection_pin is None, 'Deferred-only decision cannot bind a selection digest')
        chosen = []
    else:
        chosen = lineage.validate_selection(status, status_pin, selection, selection_pin)
    chosen_by_job = {row['job_ordinal']: row for row in chosen}
    order = [row['job_ordinal'] for row in chosen]
    require(result['declared_arrival_job_ordinals'] == order,
            'Human decision and ordinary selection arrival order differs')
    rows = result['jobs']
    require(isinstance(rows, list) and 1 <= len(rows) <= len(jobs),
            'Explicit bounded resolved human decision roster required')
    outcomes = {}
    for row in rows:
        number = matrix.integer(row['job_ordinal'], 1, view.MAX_JOBS)
        require(number in jobs and number not in outcomes, 'Distinct resolved prepared job required')
        action = row['decision'] if kind == KINDS[0] else row['resolution']
        selected_action = decision.STATES[1] if kind == KINDS[0] else collation.RESOLUTIONS[1]
        deferred_action = decision.STATES[0] if kind == KINDS[0] else collation.RESOLUTIONS[0]
        require(action in (selected_action, deferred_action),
                'Explicit selected or deferred decision required')
        occurrence = chosen_by_job.get(number)
        require((occurrence is not None) is (action == selected_action),
                'Ordinary selection silently omits or adds human-selected job')
        if occurrence is not None:
            require(row['selected_package_ordinal'] == occurrence['package_ordinal']
                    and row['selected_occurrence_row_sha256'] == digest(occurrence)
                    and row['selected_trace_sha256'] == occurrence['trace_sha256']
                    and row['declared_arrival_ordinal'] == order.index(number) + 1,
                    'Human-selected occurrence, trace or arrival identity differs')
        else:
            require(all(row[key] is None for key in ('selected_package_ordinal',
                    'selected_occurrence_row_sha256', 'selected_trace_sha256', 'declared_arrival_ordinal')),
                    'Deferred human decision cannot retain an occurrence identity')
        outcomes[number] = row
    require(list(outcomes) == sorted(outcomes) and set(chosen_by_job) <= set(outcomes),
            'Exact resolved decision manifest order or chosen job roster differs')
    selected_count = matrix.integer(result[selected_key], 0 if allow_empty else 1, len(jobs))
    deferred_count = matrix.integer(result[deferred_key], 0, len(jobs))
    omitted_count = matrix.integer(result[omitted_key], 0, len(jobs))
    require(selected_count == len(chosen)
            and selected_count + deferred_count == len(outcomes)
            and len(outcomes) + omitted_count == len(jobs),
            'Exact human decision selected, deferred and omitted denominators differ')
    if kind == KINDS[0]:
        require(result['original_prepared_job_count'] == len(jobs)
                and result['scoped_prepared_job_count'] == len(outcomes)
                and result['all_scoped_jobs_have_explicit_decisions'] is True
                and result['all_scoped_jobs_deferred'] is (selection is None),
                'Exact single-declaration scope denominator differs')
    else:
        require(result['prepared_job_count'] == len(jobs)
                and result['resolved_job_count'] == len(outcomes)
                and result['every_job_with_supplied_decision_explicitly_resolved'] is True,
                'Exact collated declaration denominator differs')
    return jobs, outcomes, chosen, chosen_by_job


def project(kind, decision_result, decision_result_pin, decision_package_pin,
            status, status_pin, selection, selection_pin, next_portfolio, transition):
    """Bind the final transition to the exact human decisions and frozen job roster.

    Both original decision package and authoritative append are independently
    reproduced by the source-bound caller. This function does not accept a
    digest alone as evidence that the underlying source was verified.
    """
    require(kind in KINDS and matrix.pin(decision_package_pin),
            'Independent exact original decision package identity required')
    jobs, outcomes, chosen, chosen_by_job = _outcomes(
        kind, decision_result, decision_result_pin, status, status_pin, selection, selection_pin)
    rows, counts = _transition_rows(status, selection, selection_pin, next_portfolio, transition,
                                     jobs, outcomes, chosen, chosen_by_job)
    result = {
        'format': FORMAT, 'decision_provenance_kind': kind,
        'original_decision_package_sha256': decision_package_pin,
        'original_decision_result_sha256': decision_result_pin,
        'trace_lineage_sha256': status_pin, 'ordinary_lineage_selection_bytes_sha256': selection_pin,
        'previous_portfolio_sha256': status['current_portfolio_sha256'],
        'next_portfolio_sha256': next_portfolio[portfolio.PIN],
        'previous_coverage_sha256': status['current_coverage_sha256'],
        'next_coverage_sha256': next_portfolio['current_coverage_sha256'],
        'portfolio_transition_sha256': transition[portfolio.TRANSITION_PIN],
        'prepared_job_count': len(rows), 'job_state_counts': {state: counts[state] for state in STATES},
        'new_session_count': len(chosen), 'explicitly_deferred_job_count': counts[STATES[1]],
        'outside_decision_scope_count': counts[STATES[2]],
        'previous_session_capacity': status['remaining_session_capacity'],
        'next_session_capacity': next_portfolio['remaining_session_capacity'],
        'declared_arrival_job_ordinals': [row['job_ordinal'] for row in chosen],
        'jobs': rows, 'all_selected_occurrences_matched_transition': True,
        'nonselected_job_retention_preserved': True,
        'previous_session_prefix_preserved': True,
        'selection_order_is_declared_retained_arrival_order': True,
        'no_unobserved_review_inference': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private human decision append audit exceeds byte budget')
    return result


def _transition_rows(status, selection, selection_pin, next_portfolio, transition,
                     jobs, outcomes, chosen, chosen_by_job):
    """Check exact append and nonselected frozen job retention for validated outcomes."""
    _sealed(next_portfolio, next_portfolio[portfolio.PIN], portfolio.PIN, portfolio.FORMAT)
    require(transition.get('format') == portfolio.TRANSITION_FORMAT
            and transition['current_coverage_sha256'] == next_portfolio['current_coverage_sha256']
            and transition.get(portfolio.TRANSITION_PIN) is not None
            and matrix.pin(transition[portfolio.TRANSITION_PIN])
            and digest({key: value for key, value in transition.items() if key != portfolio.TRANSITION_PIN})
                == transition[portfolio.TRANSITION_PIN],
            'Exact authoritative portfolio transition digest required')
    require(lineage.validate_transition(status, selection, selection_pin, next_portfolio, transition) == chosen,
            'Exact authoritative portfolio append does not match chosen human decisions')
    require(next_portfolio['execution_authorized'] is False
            and next_portfolio['external_distribution_authorized'] is False,
            'Nonauthorizing next portfolio required')
    current_jobs = {}
    for plan in next_portfolio['plans']:
        for row in plan['supplements']:
            pin = row['supplement_sha256']
            require(matrix.pin(pin) and pin not in current_jobs, 'Repeated next portfolio supplement')
            current_jobs[pin] = (plan, row)
    appended = dict(zip([row['job_ordinal'] for row in chosen], transition['newly_retained_sessions']))
    require(len(appended) == len(chosen), 'Distinct exact appended prepared jobs required')
    rows, counts = [], Counter()
    for number, job in jobs.items():
        pin = job['supplement_sha256']
        require(pin in current_jobs, 'Frozen prepared job is absent from next portfolio')
        plan, row = current_jobs[pin]
        require(plan['plan_ordinal'] == job['plan_ordinal']
                and row['continuation_ordinal'] == job['continuation_ordinal']
                and row['packet_sha256'] == job['packet_sha256'],
                'Next portfolio prepared job identity changed')
        completion = row['retained_session']
        require((row['state'] == portfolio.STATES[0] and completion is None)
                or (row['state'] == portfolio.STATES[1] and isinstance(completion, dict)),
                'Exact next portfolio session state required')
        occurrence, human = chosen_by_job.get(number), outcomes.get(number)
        if occurrence is not None:
            after = appended[number]
            require(job['portfolio_pending'] is True and completion is not None
                    and completion == after
                    and completion['trace_sha256'] == occurrence['trace_sha256']
                    and completion['clarification_review_sha256'] == occurrence['clarification_review_sha256']
                    and completion['clarification_intake_sha256'] == occurrence['clarification_intake_sha256']
                    and completion['response_sha256'] == occurrence['response_sha256'],
                    'Next retained session differs from exact human-selected trace')
            state = STATES[0]
            arrival = [value['job_ordinal'] for value in chosen].index(number) + 1
        else:
            require(number not in appended, 'Nonselected prepared job unexpectedly appended')
            # A pre-existing retained session is not an append by this decision.
            require(job['portfolio_pending'] is (completion is None),
                    'Nonselected prepared job retention changed during selected append')
            if completion is not None:
                require(completion['combined_session_ordinal'] == job['retained_session_ordinal']
                        and completion['clarification_review_sha256'] == job['retained_review_sha256']
                        and completion['trace_sha256'] == job['retained_trace_sha256'],
                        'Pre-existing retained session identity changed')
            state = STATES[1] if human is not None else STATES[2]
            arrival = None
        counts[state] += 1
        rows.append({
            'job_ordinal': number, 'supplement_sha256': pin, 'state': state,
            'human_outcome_row_sha256': digest(human) if human is not None else None,
            'original_lineage_job_row_sha256': digest(job),
            'selected_occurrence_row_sha256': digest(occurrence) if occurrence else None,
            'selected_trace_package_sha256': occurrence['trace_package_sha256'] if occurrence else None,
            'selected_trace_sha256': occurrence['trace_sha256'] if occurrence else None,
            'declared_arrival_ordinal': arrival,
            'previous_portfolio_pending': job['portfolio_pending'],
            'next_portfolio_pending': completion is None,
            'next_retained_session_ordinal': completion['combined_session_ordinal'] if completion else None,
            'next_retained_review_sha256': completion['clarification_review_sha256'] if completion else None,
            'next_retained_trace_sha256': completion['trace_sha256'] if completion else None,
            'newly_retained_by_this_decision': occurrence is not None,
            'question_answered': False, 'execution_authorized': False,
        })
    require(counts[STATES[0]] == transition['new_session_count'] == len(chosen)
            and next_portfolio['remaining_session_capacity']
                == status['remaining_session_capacity'] - len(chosen),
            'Exact selected append denominator or remaining capacity differs')
    return rows, counts
