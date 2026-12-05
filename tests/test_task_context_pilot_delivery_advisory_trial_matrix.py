"""Frozen roster denominators remain intact across incomplete observations."""
from copy import deepcopy

import pytest
from evals import task_context_pilot_delivery_advisory_trial_matrix as matrix


def p(value):
    return matrix.digest(value)


def spec():
    cases = [matrix.case(f'c{i}', p('scope'), p(['exchange', i]), p(['packet', i]), p(['handoff', i]), 2)
             for i in range(1, 3)]
    arms = [matrix.arm(f'a{i}', 'https://api.example.com/v1/chat/completions', f'model-{i}', 4096)
            for i in range(1, 3)]
    return matrix.specification('study', cases, arms, 2,
        [matrix.request(c['case_id'], a['arm_id'], p([c['case_id'], a['arm_id']])) for c in cases for a in arms])


def usage(total):
    return {'state': 'reported_consistent' if total is not None else 'not_reported',
            'prompt_tokens': total, 'completion_tokens': 0 if total is not None else None, 'total_tokens': total}


def observed(slot, state, elapsed=None, tokens=None):
    trial_id = slot['trial_id']
    kwargs = {} if state == matrix.STATES[0] else dict(inspection_pin=p(['inspection', trial_id]), approval_pin=p('approval'))
    if state == matrix.STATES[-1]:
        kwargs.update(result_pin=p(['result', trial_id]), transport_pin=p(['transport', trial_id]),
                      response_pin=p(['response', trial_id]), elapsed_ms=elapsed, usage=usage(tokens))
    return matrix.observation(trial_id, slot['request_sha256'], state, **kwargs)


def material():
    value = spec()
    slots = matrix.trials(value, p(value))
    states = [('complete_pinned', 100, 100), ('complete_pinned', 300, None),
              ('complete_pinned', 200, 150), ('no_retained_attempt', None, None),
              ('invalid_retained_stage', None, None), ('complete_pinned', 400, 200),
              ('complete_unpinned', None, None), ('complete_pinned', 600, 300)]
    return value, [observed(slot, *item) for slot, item in zip(slots, states)]


def test_frozen_denominator_and_exact_paired_measurements():
    value, rows = material()
    report = matrix.project(value, p(value), rows)
    assert report['overall']['frozen_trial_count'] == 8
    assert report['overall']['pinned_structural_completion_count'] == 5
    assert report['overall']['pinned_structural_completion_fraction'] == {'numerator': 5, 'denominator': 8}
    assert report['overall']['usable_declared_usage_count'] == 4
    assert report['overall']['local_transport_elapsed_ms']['median'] == {'numerator': 300, 'denominator': 1}
    assert report['overall']['local_transport_elapsed_ms']['mean'] == {'numerator': 320, 'denominator': 1}
    assert report['overall']['declared_total_tokens']['sum'] == 750
    pair = report['pairwise'][0]
    assert pair['paired_completion_counts'] == {'both_pinned': 2, 'left_only_pinned': 1, 'right_only_pinned': 0, 'neither_pinned': 1}
    assert pair['right_minus_left_local_elapsed_ms_for_both_pinned']['mean'] == {'numerator': 150, 'denominator': 1}
    assert pair['right_minus_left_declared_total_tokens_for_both_reported']['mean'] == {'numerator': 75, 'denominator': 1}
    assert report['arms'][0]['pinned_structural_completion_count'] == 3
    assert report['arms'][1]['pinned_structural_completion_count'] == 2
    assert not report['semantic_correctness_verified'] and not report['provider_ranking_established']
    assert not report['nontransmission_established'] and not report['pre_registration_time_verified']


def test_all_missing_is_not_zero_latency_or_zero_usage():
    value = spec()
    rows = [observed(slot, matrix.STATES[0]) for slot in matrix.trials(value, p(value))]
    result = matrix.project(value, p(value), rows)
    assert result['overall']['pinned_structural_completion_count'] == 0
    assert result['overall']['local_transport_elapsed_ms']['sum'] is None
    assert result['overall']['declared_total_tokens']['mean'] is None
    assert result['pairwise'][0]['paired_completion_counts']['neither_pinned'] == 4


def test_identical_repeated_results_are_visible_but_not_independent_evidence():
    value, rows = material()
    rows[1] = {**deepcopy(rows[0]), 'trial_id': rows[1]['trial_id'], 'inspection_sha256': p('another inspection')}
    result = matrix.project(value, p(value), rows)
    assert result['trials'][1]['earlier_trial_with_same_result'] == 'v0001'
    assert result['trials'][1]['earlier_trial_with_same_response'] == 'v0001'
    assert result['distinct_completed_result_digest_count'] == 4
    assert result['distinct_completed_response_digest_count'] == 4
    assert result['overall']['pinned_structural_completion_count'] == 5
    assert not result['provider_independence_verified']


@pytest.mark.parametrize('which', ['case_id', 'case_packet', 'case_exchange', 'arm_id', 'arm_config', 'arm_model',
    'request_count', 'request_order', 'request_pin', 'duplicate_request', 'replicates_bool', 'replicates_bound',
    'case_count', 'arm_count', 'case_pin', 'selected_count', 'extra_field', 'study', 'wrong_pin'])
def test_invalid_frozen_spec_refused(which):
    value = spec()
    cases, arms, requests = value['cases'], value['arms'], value['requests']
    if which == 'case_id': cases[1]['case_id'] = 'C1'
    elif which == 'case_packet': cases[1]['packet_bytes_sha256'] = cases[0]['packet_bytes_sha256']
    elif which == 'case_exchange': cases[1]['retained_exchange_sha256'] = cases[0]['retained_exchange_sha256']
    elif which == 'arm_id': arms[1]['arm_id'] = 'A1'
    elif which == 'arm_config': arms[1] = {**arms[0], 'arm_id': 'a2'}
    elif which == 'arm_model': arms[0]['model'] = 'bad model'
    elif which == 'request_count': requests.pop()
    elif which == 'request_order': requests[0], requests[1] = requests[1], requests[0]
    elif which == 'request_pin': requests[0]['request_sha256'] = 'bad'
    elif which == 'duplicate_request': requests[1]['request_sha256'] = requests[0]['request_sha256']
    elif which == 'replicates_bool': value['replicates'] = True
    elif which == 'replicates_bound': value['replicates'] = 5
    elif which == 'case_count': cases.clear()
    elif which == 'arm_count': arms.clear()
    elif which == 'case_pin': cases[0]['scope_sha256'] = None
    elif which == 'selected_count': cases[0]['selected_task_count'] = 0
    elif which == 'extra_field': value['execution_authorized'] = True
    elif which == 'study': value['declared_study_id'] = '../study'
    expected = '0' * 64 if which == 'wrong_pin' else p(value)
    with pytest.raises(ValueError):
        matrix.validate(value, expected)


@pytest.mark.parametrize('which', ['missing', 'extra', 'order', 'request', 'state', 'partial_metrics', 'missing_approval',
    'missing_inspection', 'missing_result', 'bad_elapsed', 'bad_usage', 'usage_bool', 'missing_usage_nonnull',
    'no_attempt_with_pin', 'duplicate_conflict', 'extra_field'])
def test_invalid_observations_refused(which):
    value, rows = material()
    if which == 'missing': rows.pop()
    elif which == 'extra': rows.append(deepcopy(rows[-1]))
    elif which == 'order': rows[0], rows[1] = rows[1], rows[0]
    elif which == 'request': rows[0]['request_sha256'] = p('wrong')
    elif which == 'state': rows[0]['state'] = 'successful_business_outcome'
    elif which == 'partial_metrics': rows[4]['local_transport_elapsed_ms'] = 0
    elif which == 'missing_approval': rows[0]['approval_sha256'] = None
    elif which == 'missing_inspection': rows[0]['inspection_sha256'] = None
    elif which == 'missing_result': rows[0]['client_result_sha256'] = None
    elif which == 'bad_elapsed': rows[0]['local_transport_elapsed_ms'] = True
    elif which == 'bad_usage': rows[0]['provider_declared_usage']['total_tokens'] += 1
    elif which == 'usage_bool': rows[0]['provider_declared_usage']['completion_tokens'] = False
    elif which == 'missing_usage_nonnull': rows[1]['provider_declared_usage']['total_tokens'] = 0
    elif which == 'no_attempt_with_pin': rows[3]['inspection_sha256'] = p('invented')
    elif which == 'duplicate_conflict': rows[1]['client_result_sha256'] = rows[0]['client_result_sha256']
    else: rows[0]['execution_authorized'] = True
    with pytest.raises(ValueError):
        matrix.project(value, p(value), rows)


def test_report_determinism_and_no_aliasing():
    value, rows = material()
    saved = deepcopy((value, rows))
    result = matrix.project(value, p(value), rows)
    assert result == matrix.project(value, p(value), rows)
    result['trials'][0]['provider_declared_usage'].clear()
    assert (value, rows) == saved
