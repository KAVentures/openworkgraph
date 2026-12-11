"""Frozen, bounded trial matrix for local advisory exchange evaluation.

This module performs no transport. Its caller independently reproduces each
retained request and attempt. Missing, invalid and unpinned trials remain in
the frozen denominator; structural completion is not semantic correctness.
"""
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
import json
import re

SPEC = 'openworkgraph.delivery-advisory-trial-matrix.v1'
FORMAT = 'openworkgraph.delivery-advisory-trial-matrix-report.v1'
PIN = 'advisory_trial_matrix_sha256'
MAX_CASES = 16
MAX_ARMS = 8
MAX_REPLICATES = 4
MAX_TRIALS = 128
MAX_SPEC_BYTES = 128 * 1024
MAX_REPORT_BYTES = 512 * 1024
STATES = ('no_retained_attempt', 'empty_attempt_directory', 'incomplete_attempt',
          'invalid_retained_stage', 'unexpected_entries', 'complete_unpinned', 'complete_pinned')
USAGE_STATES = ('not_reported', 'unsupported_or_inconsistent', 'reported_consistent')
CASE_FIELDS = ('case_id', 'scope_sha256', 'retained_exchange_sha256', 'packet_bytes_sha256',
               'handoff_bytes_sha256', 'selected_task_count')
ARM_FIELDS = ('arm_id', 'endpoint', 'model', 'max_completion_tokens')
REQUEST_FIELDS = ('case_id', 'arm_id', 'request_sha256')
TRIAL_FIELDS = ('trial_id', 'request_sha256', 'state', 'inspection_sha256', 'approval_sha256',
                'client_result_sha256', 'transport_receipt_sha256', 'response_bytes_sha256',
                'local_transport_elapsed_ms', 'provider_declared_usage')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode('ascii')


def digest(value):
    return sha256(canonical(value)).hexdigest()


def pin(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def exact(value, fields):
    require(isinstance(value, dict) and set(value) == set(fields), 'Unexpected object fields')


def integer(value, low, high):
    require(type(value) is int and low <= value <= high, 'Invalid bounded integer')
    return value


def label(value):
    require(isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}', value) is not None,
            'Explicit bounded trial label required')
    return value


def case(case_id, scope, exchange, packet, handoff, selected_tasks):
    return dict(zip(CASE_FIELDS, (case_id, scope, exchange, packet, handoff, selected_tasks)))


def arm(arm_id, endpoint, model, max_tokens):
    return dict(zip(ARM_FIELDS, (arm_id, endpoint, model, max_tokens)))


def request(case_id, arm_id, request_pin):
    return dict(zip(REQUEST_FIELDS, (case_id, arm_id, request_pin)))


def _names(rows, field):
    values = [label(row[field]) for row in rows]
    require(len({name.casefold() for name in values}) == len(values), 'Repeated frozen population label')
    return values


def validate(value, expected):
    exact(value, ('format', 'declared_study_id', 'cases', 'arms', 'replicates', 'requests'))
    require(value['format'] == SPEC and pin(expected) and digest(value) == expected
            and len(canonical(value)) <= MAX_SPEC_BYTES, 'Independent exact frozen trial specification required')
    label(value['declared_study_id'])
    cases, arms, requests = value['cases'], value['arms'], value['requests']
    require(isinstance(cases, list) and 1 <= len(cases) <= MAX_CASES
            and isinstance(arms, list) and 1 <= len(arms) <= MAX_ARMS, 'Invalid frozen case or arm population')
    repeats = integer(value['replicates'], 1, MAX_REPLICATES)
    require(len(cases) * len(arms) * repeats <= MAX_TRIALS, 'Frozen trial population exceeds budget')
    for row in cases:
        exact(row, CASE_FIELDS)
        require(all(pin(row[key]) for key in CASE_FIELDS[1:-1]), 'Exact frozen case source identities required')
        integer(row['selected_task_count'], 1, 32)
    case_ids = _names(cases, 'case_id')
    for key in ('retained_exchange_sha256', 'packet_bytes_sha256', 'handoff_bytes_sha256'):
        require(len({row[key] for row in cases}) == len(cases), 'Repeated exact packet or exchange is not a distinct case')
    for row in arms:
        exact(row, ARM_FIELDS)
        require(isinstance(row['endpoint'], str) and row['endpoint'].startswith('https://')
                and row['endpoint'].isascii() and 1 <= len(row['endpoint']) <= 512
                and all(33 <= ord(c) <= 126 for c in row['endpoint'])
                and isinstance(row['model'], str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}', row['model']),
                'Explicit endpoint and model required; transport validator remains authoritative')
        integer(row['max_completion_tokens'], 256, 16384)
    arm_ids = _names(arms, 'arm_id')
    require(len({tuple(row[key] for key in ARM_FIELDS[1:]) for row in arms}) == len(arms),
            'Identical declared client configurations cannot form distinct arms')
    expected_pairs = [(case_id, arm_id) for case_id in case_ids for arm_id in arm_ids]
    require(isinstance(requests, list) and len(requests) == len(expected_pairs), 'Every case and arm requires exact request custody')
    for row, pair in zip(requests, expected_pairs):
        exact(row, REQUEST_FIELDS)
        require((row['case_id'], row['arm_id']) == pair and pin(row['request_sha256']), 'Frozen request order or identity differs')
    require(len({row['request_sha256'] for row in requests}) == len(requests), 'Distinct case-arm requests must have distinct digests')
    return value


def specification(study_id, cases, arms, replicates, requests):
    value = {'format': SPEC, 'declared_study_id': study_id, 'cases': deepcopy(list(cases)),
             'arms': deepcopy(list(arms)), 'replicates': replicates, 'requests': deepcopy(list(requests))}
    return validate(value, digest(value))


def trials(value, expected):
    validate(value, expected)
    rows = []
    for request_row in value['requests']:
        for replicate in range(1, value['replicates'] + 1):
            row = {**request_row, 'replicate': replicate}
            rows.append({'trial_id': f'v{len(rows) + 1:04d}', **row})
    return rows


def observation(trial_id, request_pin, state, *, inspection_pin=None, approval_pin=None,
                result_pin=None, transport_pin=None, response_pin=None, elapsed_ms=None, usage=None):
    value = dict(zip(TRIAL_FIELDS, (trial_id, request_pin, state, inspection_pin, approval_pin,
                                    result_pin, transport_pin, response_pin, elapsed_ms, deepcopy(usage))))
    _observation(value)
    return value


def _usage(value):
    fields = ('prompt_tokens', 'completion_tokens', 'total_tokens')
    exact(value, ('state', *fields))
    require(value['state'] in USAGE_STATES, 'Explicit provider usage state required')
    if value['state'] == USAGE_STATES[-1]:
        for key in fields:
            integer(value[key], 0, 1000000000)
        require(value['prompt_tokens'] + value['completion_tokens'] == value['total_tokens'], 'Declared usage does not reconcile')
    else:
        require(all(value[key] is None for key in fields), 'Missing or inconsistent usage cannot be imputed')
    return value


def _observation(value):
    exact(value, TRIAL_FIELDS)
    require(isinstance(value['trial_id'], str) and re.fullmatch(r'v[0-9]{4}', value['trial_id'])
            and pin(value['request_sha256']) and value['state'] in STATES, 'Explicit supported trial observation required')
    state = value['state']
    if state == STATES[0]:
        require(value['inspection_sha256'] is value['approval_sha256'] is None, 'Absent attempt cannot carry observed custody')
    else:
        require(pin(value['inspection_sha256']) and pin(value['approval_sha256']), 'Existing attempt requires independent local inspection')
    complete_fields = ('client_result_sha256', 'transport_receipt_sha256', 'response_bytes_sha256',
                       'local_transport_elapsed_ms', 'provider_declared_usage')
    if state == STATES[-1]:
        require(all(pin(value[key]) for key in complete_fields[:3]), 'Pinned completion requires exact local result and response custody')
        integer(value['local_transport_elapsed_ms'], 0, 2 ** 53 - 1)
        _usage(value['provider_declared_usage'])
    else:
        require(all(value[key] is None for key in complete_fields), 'Only independently pinned completion contributes metrics')
    return value


def _fraction(value):
    return {'numerator': value.numerator, 'denominator': value.denominator}


def _stats(values):
    if not values:
        return {'observed_count': 0, 'minimum': None, 'maximum': None, 'median': None, 'mean': None, 'sum': None}
    ordered = sorted(values)
    n = len(ordered)
    middle = Fraction(ordered[(n - 1) // 2] + ordered[n // 2], 2)
    return {'observed_count': n, 'minimum': ordered[0], 'maximum': ordered[-1], 'median': _fraction(middle),
            'mean': _fraction(Fraction(sum(ordered), n)), 'sum': sum(ordered)}


def _summary(rows):
    counts = dict.fromkeys(STATES, 0)
    counts.update(Counter(row['state'] for row in rows))
    completed = [row for row in rows if row['state'] == STATES[-1]]
    usage = [row['provider_declared_usage'] for row in completed]
    reported = [row for row in usage if row['state'] == USAGE_STATES[-1]]
    usage_counts = dict.fromkeys(USAGE_STATES, 0)
    usage_counts.update(Counter(row['state'] for row in usage))
    return {'frozen_trial_count': len(rows), 'trial_state_counts': counts,
            'pinned_structural_completion_count': len(completed),
            'pinned_structural_completion_fraction': _fraction(Fraction(len(completed), len(rows))),
            'usable_declared_usage_count': len(reported), 'completed_usage_state_counts': usage_counts,
            'local_transport_elapsed_ms': _stats([row['local_transport_elapsed_ms'] for row in completed]),
            'declared_prompt_tokens': _stats([row['prompt_tokens'] for row in reported]),
            'declared_completion_tokens': _stats([row['completion_tokens'] for row in reported]),
            'declared_total_tokens': _stats([row['total_tokens'] for row in reported])}


def project(value, expected, observations):
    roster = trials(value, expected)
    require(isinstance(observations, list) and len(observations) == len(roster), 'Every frozen trial requires an explicit observation')
    rows = []
    first_results, first_responses = {}, {}
    result_bindings = {}
    for slot, item in zip(roster, observations):
        _observation(item)
        require(item['trial_id'] == slot['trial_id'] and item['request_sha256'] == slot['request_sha256'],
                'Trial observation does not bind exact frozen slot and request')
        row = {**slot, **deepcopy(item), 'earlier_trial_with_same_result': None, 'earlier_trial_with_same_response': None}
        if item['state'] == STATES[-1]:
            result_pin = item['client_result_sha256']
            response_pin = item['response_bytes_sha256']
            binding = tuple(digest(item[key]) for key in ('request_sha256', 'approval_sha256', 'transport_receipt_sha256',
                            'response_bytes_sha256', 'local_transport_elapsed_ms', 'provider_declared_usage'))
            require(result_pin not in result_bindings or result_bindings[result_pin] == binding,
                    'Same exact result digest cannot bind conflicting retained observations')
            result_bindings[result_pin] = binding
            row['earlier_trial_with_same_result'] = first_results.get(result_pin)
            row['earlier_trial_with_same_response'] = first_responses.get(response_pin)
            first_results.setdefault(result_pin, row['trial_id'])
            first_responses.setdefault(response_pin, row['trial_id'])
        rows.append(row)
    arms = [{'arm_id': arm_row['arm_id'], **_summary([row for row in rows if row['arm_id'] == arm_row['arm_id']])}
            for arm_row in value['arms']]
    cases = [{'case_id': case_row['case_id'], **_summary([row for row in rows if row['case_id'] == case_row['case_id']])}
             for case_row in value['cases']]
    indexed = {(row['case_id'], row['replicate'], row['arm_id']): row for row in rows}
    pairs = []
    for i, left in enumerate(value['arms']):
        for right in value['arms'][i + 1:]:
            counts = dict.fromkeys(('both_pinned', 'left_only_pinned', 'right_only_pinned', 'neither_pinned'), 0)
            elapsed_differences, token_differences = [], []
            for case_row in value['cases']:
                for replicate in range(1, value['replicates'] + 1):
                    a = indexed[case_row['case_id'], replicate, left['arm_id']]
                    b = indexed[case_row['case_id'], replicate, right['arm_id']]
                    completed = (a['state'] == STATES[-1], b['state'] == STATES[-1])
                    key = {(True, True): 'both_pinned', (True, False): 'left_only_pinned',
                           (False, True): 'right_only_pinned', (False, False): 'neither_pinned'}[completed]
                    counts[key] += 1
                    if completed == (True, True):
                        elapsed_differences.append(b['local_transport_elapsed_ms'] - a['local_transport_elapsed_ms'])
                        au, bu = a['provider_declared_usage'], b['provider_declared_usage']
                        if au['state'] == bu['state'] == USAGE_STATES[-1]:
                            token_differences.append(bu['total_tokens'] - au['total_tokens'])
            pairs.append({'left_arm_id': left['arm_id'], 'right_arm_id': right['arm_id'],
                          'frozen_case_replicate_count': len(value['cases']) * value['replicates'],
                          'paired_completion_counts': counts,
                          'right_minus_left_local_elapsed_ms_for_both_pinned': _stats(elapsed_differences),
                          'right_minus_left_declared_total_tokens_for_both_reported': _stats(token_differences)})
    report = {'format': FORMAT, 'frozen_specification_sha256': expected,
              'declared_study_id': value['declared_study_id'], 'case_count': len(cases), 'arm_count': len(arms),
              'replicates_per_case_arm': value['replicates'], 'overall': _summary(rows),
              'arms': arms, 'cases': cases, 'pairwise': pairs, 'trials': rows,
              'distinct_completed_result_digest_count': len(first_results),
              'distinct_completed_response_digest_count': len(first_responses),
              'all_declared_trials_accounted_for': True, 'historical_completeness_verified': False,
              'pre_registration_time_verified': False, 'provider_identity_verified': False,
              'provider_independence_verified': False, 'provider_usage_independently_verified': False,
              'local_elapsed_independently_verified': False, 'nontransmission_established': False,
              'semantic_correctness_verified': False, 'provider_ranking_established': False,
              'business_outcome_verified': False, 'execution_authorized': False,
              'external_distribution_authorized': False}
    report[PIN] = digest(report)
    require(len(canonical(report)) <= MAX_REPORT_BYTES, 'Private trial report exceeds byte budget')
    return report
