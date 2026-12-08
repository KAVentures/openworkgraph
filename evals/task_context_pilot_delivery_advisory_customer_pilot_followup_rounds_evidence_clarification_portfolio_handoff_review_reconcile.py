"""Match explicitly traced handoff jobs to the latest exact portfolio.

The prepared trace package is immutable. The current portfolio may
have advanced since preparation, including other independently
retained returns. Compare exact supplement, intake, review and trace
identities; never silently replace a retained session.

Selection order is the declared new retained arrival order, not
manifest order. The existing portfolio transition remains the
authoritative append and source-custody operation.
"""
from collections import Counter

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_continuation_portfolio as portfolio
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-handoff-reconcile-status.v1'
PIN = 'advisory_customer_pilot_clarification_handoff_reconcile_status_sha256'
SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-handoff-reconcile-selection.v1'
MAX_BYTES = 8 * 1024 * 1024
MAX_SPEC_BYTES = 128 * 1024
STATES = ('pending_exact_traced_session', 'retained_exact_traced_session',
          'retained_different_session')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def project(current, expected, trace_package_pin, jobs):
    require(matrix.pin(expected) and current.get(portfolio.PIN) == expected
            and current.get('format') == portfolio.FORMAT
            and digest({key: value for key, value in current.items() if key != portfolio.PIN}) == expected
            and current['execution_authorized'] is False
            and current['external_distribution_authorized'] is False
            and matrix.pin(trace_package_pin),
            'Independent exact current portfolio and trace package required')
    require(isinstance(jobs, list) and 1 <= len(jobs) <= 10,
            'Explicit bounded reproduced trace package job population required')
    prepared = {}
    for plan in current['plans']:
        for row in plan['supplements']:
            pin = row['supplement_sha256']
            require(pin not in prepared, 'Repeated current prepared supplement identity')
            prepared[pin] = (plan, row)
    seen, seen_supplements, rows = set(), set(), []
    counts = Counter()
    fields = ('job_ordinal', 'packet_sha256', 'supplement_sha256', 'selection_bytes_sha256',
              'clarification_intake_sha256', 'response_sha256', 'session_bytes_sha256',
              'clarification_review_sha256', 'trace_specification_bytes_sha256', 'trace_sha256')
    for job in jobs:
        matrix.exact(job, fields)
        ordinal = matrix.integer(job['job_ordinal'], 1, 10)
        require(ordinal not in seen and all(matrix.pin(job[key]) for key in fields if key != 'job_ordinal')
                and job['supplement_sha256'] not in seen_supplements,
                'Distinct exact trace package job identities required')
        seen.add(ordinal)
        seen_supplements.add(job['supplement_sha256'])
        require(job['supplement_sha256'] in prepared,
                'Traced job is not part of this current portfolio')
        plan, row = prepared[job['supplement_sha256']]
        require(all(row[key] == job[key] for key in ('packet_sha256', 'selection_bytes_sha256')),
                'Current prepared supplement differs from exact traced job')
        completion = row['retained_session']
        if row['state'] == portfolio.STATES[0]:
            require(completion is None, 'Pending prepared supplement cannot have a retained session')
            state = STATES[0]
        else:
            require(row['state'] == portfolio.STATES[1] and isinstance(completion, dict),
                    'Exact current retained session state required')
            matches = all(completion[key] == job[key] for key in
                          ('clarification_intake_sha256', 'response_sha256',
                           'clarification_review_sha256', 'trace_sha256'))
            state = STATES[1] if matches else STATES[2]
        counts[state] += 1
        rows.append({**job, 'plan_ordinal': plan['plan_ordinal'],
                     'continuation_ordinal': row['continuation_ordinal'], 'state': state,
                     'retained_session_ordinal': completion['combined_session_ordinal'] if completion else None,
                     'retained_response_sha256': completion['response_sha256'] if completion else None,
                     'retained_review_sha256': completion['clarification_review_sha256'] if completion else None,
                     'retained_trace_sha256': completion['trace_sha256'] if completion else None,
                     'selected_source_membership_count': row['selected_source_membership_count'],
                     'append_candidate': state == STATES[0], 'question_answered': False,
                     'execution_authorized': False})
    require([row['job_ordinal'] for row in rows] == sorted(seen),
            'Exact trace package job roster must retain manifest order')
    result = {'format': FORMAT, 'current_portfolio_sha256': expected,
              'current_coverage_sha256': current['current_coverage_sha256'],
              'baseline_coverage_sha256': current['baseline_coverage_sha256'],
              'trace_package_sha256': trace_package_pin, 'traced_job_count': len(rows),
              'state_counts': {state: counts[state] for state in STATES},
              'pending_traced_job_count': counts[STATES[0]],
              'remaining_session_capacity': current['remaining_session_capacity'],
              'jobs': rows, 'coverage_modified': False, 'semantic_relevance_inferred': False,
              'source_truth_verified': False, 'question_answered': False,
              'original_gate_resolved': False, 'execution_authorized': False,
              'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private traced job reconciliation status exceeds byte budget')
    return result


def selection(status, expected, choices):
    require(matrix.pin(expected) and status.get(PIN) == expected
            and digest({key: value for key, value in status.items() if key != PIN}) == expected,
            'Independent exact current traced job status required')
    require(isinstance(choices, (list, tuple))
            and 1 <= len(choices) <= min(status['pending_traced_job_count'], status['remaining_session_capacity']),
            'Explicit bounded append selection required within remaining session capacity')
    by_job = {row['job_ordinal']: row for row in status['jobs']}
    seen, selected = set(), []
    for choice in choices:
        require(isinstance(choice, (tuple, list)) and len(choice) == 2,
                'Explicit job ordinal and exact status row digest required')
        ordinal, pin = choice
        matrix.integer(ordinal, 1, 10)
        require(ordinal in by_job and ordinal not in seen and by_job[ordinal]['append_candidate']
                and matrix.pin(pin) and digest(by_job[ordinal]) == pin,
                'Selected traced job changed, is already retained, or is repeated')
        seen.add(ordinal)
        selected.append({'job_ordinal': ordinal, 'status_row_sha256': pin})
    result = {'format': SPEC, 'reconcile_status_sha256': expected, 'selected_jobs': selected,
              'selection_order_is_declared_retained_arrival_order': True}
    require(len(canonical(result)) <= MAX_SPEC_BYTES, 'Private traced job append selection exceeds byte limit')
    return result


def validate_selection(status, expected, spec, spec_pin):
    matrix.exact(spec, ('format', 'reconcile_status_sha256', 'selected_jobs',
                        'selection_order_is_declared_retained_arrival_order'))
    require(matrix.pin(spec_pin) and digest(spec) == spec_pin and spec['format'] == SPEC,
            'Independent exact traced job append selection required')
    require(isinstance(spec['selected_jobs'], list), 'Explicit traced job roster required')
    choices = []
    for row in spec['selected_jobs']:
        matrix.exact(row, ('job_ordinal', 'status_row_sha256'))
        choices.append((row['job_ordinal'], row['status_row_sha256']))
    require(selection(status, expected, choices) == spec, 'Exact retained traced job append selection differs')
    return spec


def validate_transition(status, spec, spec_pin, result, transition):
    validate_selection(status, status[PIN], spec, spec_pin)
    require(transition['previous_portfolio_sha256'] == status['current_portfolio_sha256']
            and transition['previous_coverage_sha256'] == status['current_coverage_sha256']
            and transition['current_portfolio_sha256'] == result[portfolio.PIN]
            and transition['previous_session_prefix_preserved'] is True
            and transition['previous_index_modified'] is False,
            'Exact existing portfolio transition differs from selected traced jobs')
    by_job = {row['job_ordinal']: row for row in status['jobs']}
    chosen = [by_job[row['job_ordinal']] for row in spec['selected_jobs']]
    actual = transition['newly_retained_sessions']
    require(len(actual) == len(chosen) == transition['new_session_count'],
            'Exact selected traced session population differs from transition')
    for before, after in zip(chosen, actual):
        require(all(before[key] == after[key] for key in ('plan_ordinal', 'continuation_ordinal',
                    'packet_sha256', 'supplement_sha256', 'selection_bytes_sha256',
                    'clarification_intake_sha256', 'response_sha256', 'clarification_review_sha256',
                    'trace_sha256', 'selected_source_membership_count')),
                'Portfolio transition contains a different selected traced session or arrival order')
    return chosen
