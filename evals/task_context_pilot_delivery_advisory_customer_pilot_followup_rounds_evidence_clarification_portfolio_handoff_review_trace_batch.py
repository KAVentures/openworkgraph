"""Explicit batch trace authoring across independently retained human reviews.

Each trace is the existing exact same-item association model, not an
aggregate semantic judge. The batch binds a selected job to an exact
human review progress row and uses only explicitly provided associations.
An empty association list is an explicit choice, not an inferred link.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress as progress
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_trace as trace
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-handoff-trace-batch-spec.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-handoff-trace-batch.v1'
PIN = 'advisory_customer_pilot_clarification_handoff_trace_batch_sha256'
MAX_SPEC_BYTES = 2 * 1024 * 1024
MAX_BYTES = 8 * 1024 * 1024
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _context(report, expected, contexts):
    require(matrix.pin(expected) and report.get(progress.PIN) == expected
            and report.get('format') == progress.FORMAT
            and digest({key: value for key, value in report.items() if key != progress.PIN}) == expected
            and all(report.get(key) is False for key in progress.FALSE_FIELDS),
            'Exact nonauthorizing retained review progress required')
    available = {row['job_ordinal']: row for row in report['jobs'] if row['trace_authoring_inputs_available']}
    require(set(available) == set(contexts) and len(available) == report['trace_authoring_inputs_available_count'],
            'Exact retained review context roster differs')
    candidates_by_job = {}
    for ordinal, row in available.items():
        args = contexts[ordinal]
        require(isinstance(args, (tuple, list)) and len(args) == 9
                and args[1] == row['clarification_intake_sha256']
                and args[7] == row['human_declaration_bytes_sha256'],
                'Exact prepared trace source differs from retained review progress')
        candidates = trace.candidates(*args)
        require(candidates['clarification_review_sha256'] == row['clarification_review_sha256'],
                'Original retained trace candidate review differs')
        candidates_by_job[ordinal] = candidates
    return available, candidates_by_job


def candidates(report, expected, contexts):
    available, options = _context(report, expected, contexts)
    return {'review_progress_sha256': expected, 'available_job_count': len(available),
            'jobs': [{'job_ordinal': ordinal, 'progress_row_sha256': digest(row),
                      'clarification_review_sha256': row['clarification_review_sha256'],
                      'candidate_population_sha256': digest(options[ordinal]),
                      'candidate_population': options[ordinal]}
                     for ordinal, row in available.items()],
            'automatic_association_performed': False, 'semantic_relevance_inferred': False,
            'question_answered': False, 'execution_authorized': False,
            'external_distribution_authorized': False}


def specification(report, expected, contexts, choices):
    available, options = _context(report, expected, contexts)
    require(isinstance(choices, (list, tuple)) and 1 <= len(choices) <= len(available),
            'Explicit bounded selected trace job roster required')
    rows = []
    order = []
    for choice in choices:
        require(isinstance(choice, (tuple, list)) and len(choice) == 4,
                'Complete selected job, progress row, candidate population and explicit associations required')
        ordinal, row_pin, candidates_pin, links = choice
        ordinal = matrix.integer(ordinal, 1, report['original_job_count'])
        require(ordinal in available and matrix.pin(row_pin) and digest(available[ordinal]) == row_pin
                and matrix.pin(candidates_pin) and digest(options[ordinal]) == candidates_pin,
                'Selected retained review or exact candidate population changed')
        require(isinstance(links, list), 'Explicit association list required, including an explicit empty list')
        spec = trace.specification(*contexts[ordinal], links)
        rows.append({'job_ordinal': ordinal, 'progress_row_sha256': row_pin,
                     'candidate_population_sha256': candidates_pin,
                     'clarification_review_sha256': available[ordinal]['clarification_review_sha256'],
                     'trace_specification': spec, 'trace_specification_bytes_sha256': digest(spec)})
        order.append(ordinal)
    require(order == sorted(set(order)), 'Distinct selected trace jobs must retain manifest order')
    result = {'format': SPEC, 'review_progress_sha256': expected, 'jobs': rows}
    require(len(canonical(result)) <= MAX_SPEC_BYTES, 'Private batch trace specification exceeds byte limit')
    return result


def _spec(report, expected, contexts, spec, spec_pin):
    matrix.exact(spec, ('format', 'review_progress_sha256', 'jobs'))
    require(matrix.pin(spec_pin) and digest(spec) == spec_pin and spec['format'] == SPEC,
            'Independent exact batch trace specification required')
    require(isinstance(spec['jobs'], list), 'Explicit batch trace job roster required')
    choices = []
    for row in spec['jobs']:
        matrix.exact(row, ('job_ordinal', 'progress_row_sha256', 'candidate_population_sha256',
                           'clarification_review_sha256', 'trace_specification', 'trace_specification_bytes_sha256'))
        choices.append((row['job_ordinal'], row['progress_row_sha256'], row['candidate_population_sha256'],
                        row['trace_specification']['associations']))
    require(specification(report, expected, contexts, choices) == spec,
            'Exact original batch trace selection or associations differ')


def project(report, expected, contexts, spec, spec_pin):
    _spec(report, expected, contexts, spec, spec_pin)
    rows, products = [], []
    states = Counter()
    for chosen in spec['jobs']:
        ordinal = chosen['job_ordinal']
        trace_spec = chosen['trace_specification']
        trace_pin = chosen['trace_specification_bytes_sha256']
        result = trace.project(*contexts[ordinal], trace_spec, trace_pin)
        require(result['clarification_review_sha256'] == chosen['clarification_review_sha256']
                and result['clarification_intake_sha256'] == contexts[ordinal][1],
                'Private batch trace differs from retained human review')
        states.update(result['association_state_counts'])
        rows.append({'job_ordinal': ordinal, 'clarification_intake_sha256': contexts[ordinal][1],
                     'clarification_review_sha256': chosen['clarification_review_sha256'],
                     'trace_specification_bytes_sha256': trace_pin, 'trace_sha256': result[trace.PIN],
                     'selected_original_question_count': result['selected_question_count'],
                     'explicit_association_count': result['explicit_association_count'],
                     'questions_without_explicit_association_count': result['questions_without_explicit_association_count'],
                     'association_state_counts': deepcopy(result['association_state_counts']),
                     'question_answered': False, 'execution_authorized': False})
        products.append((ordinal, trace_spec, result))
    require(sum(states.values()) == sum(row['explicit_association_count'] for row in rows),
            'Exact declared association denominator differs')
    value = {'format': FORMAT, 'review_progress_sha256': expected, 'specification_bytes_sha256': spec_pin,
             'prepared_review_package_sha256': report['prepared_review_package_sha256'],
             'original_job_count': report['original_job_count'],
             'available_trace_job_count': len(contexts), 'selected_trace_job_count': len(rows),
             'available_jobs_not_selected_count': len(contexts) - len(rows),
             'selected_question_occurrence_count': sum(row['selected_original_question_count'] for row in rows),
             'explicit_association_count': sum(states.values()),
             'association_state_counts': {state: states[state] for state in trace.LINK_STATES},
             'jobs': rows, 'automatic_association_performed': False, 'semantic_relevance_inferred': False,
             'source_truth_verified': False, 'coverage_modified': False, 'question_answered': False,
             'original_gate_resolved': False, 'execution_authorized': False,
             'external_distribution_authorized': False}
    value[PIN] = digest(value)
    require(len(canonical(value)) <= MAX_BYTES, 'Private batch trace report exceeds byte budget')
    return value, products


def validate_report(report, expected, contexts, spec, spec_pin, result, result_pin):
    rebuilt, products = project(report, expected, contexts, spec, spec_pin)
    require(matrix.pin(result_pin) and result.get(PIN) == result_pin and rebuilt == result,
            'Exact retained batch trace differs from source reproduction')
    return products
