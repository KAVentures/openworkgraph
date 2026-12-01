"""Conservative criteria over the full frozen pilot population."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_trial_policy as policy
from evals import task_context_pilot_delivery_advisory_trial_adjudication as review
from evals import task_context_pilot_delivery_advisory_trial_resolution as resolve
from evals import task_context_pilot_delivery_advisory_trial_agreement as agree
from test_task_context_pilot_delivery_advisory_trial_agreement import material, run, complete, p


def inputs():
    args, left, right = material()
    complete(left['units'][0], 0)
    complete(right['units'][0], 1)
    complete(left['units'][1], 0)
    complete(right['units'][1], 0)
    complete(left['units'][2], 2)
    agreement = run(args, left, right)
    spec, spec_pin, report, report_pin = args[:4]
    criteria = policy.specification(spec, spec_pin, 'declared-pilot', [
        policy.criteria(row['arm_id'], minimum_completion_bps=7500, minimum_timely_completion_bps=5000,
                        maximum_elapsed_ms=300, minimum_usage_coverage_bps=5000,
                        minimum_favorable_bps=dict.fromkeys(review.DIMENSIONS, 7500),
                        maximum_original_adverse_bps=dict.fromkeys(review.DIMENSIONS, 0))
        for row in spec['arms']])
    return [spec, spec_pin, report, report_pin, agreement, agreement[agree.PIN], None, None, criteria, p(criteria)]


def by_name(result, arm, name):
    return next(row for row in result['arms'][arm]['criteria'] if row['criterion'] == name)


def test_fixed_snapshot_transport_denominators_and_thresholds():
    result = policy.project(*inputs())
    assert by_name(result, 0, 'pinned_structural_completion_coverage')['state'] == policy.STATES[0]
    assert by_name(result, 1, 'pinned_structural_completion_coverage')['state'] == policy.STATES[1]
    timely = by_name(result, 0, 'pinned_timely_completion_coverage')
    assert timely['frozen_denominator'] == 4 and timely['known_numerator'] == 2
    assert timely['unknown_numerator_contribution_count'] == 0
    assert not result['deployment_approved'] and not result['provider_ranking_established']


def test_all_original_adverse_findings_survive_favorable_resolution():
    args = inputs()
    original = args[4]
    value = resolve.template(original, args[5], 'resolver')['declaration']
    for row in value['slots']:
        row.update(state='resolved', declared_resolution_date='2027-01-08',
                   declared_judgment=review.DIMENSIONS[row['dimension']][0], private_reason='Explicit judgment')
    args[6:8] = [value, p(value)]
    result = policy.project(*args)
    assert sum(arm['dimensions'][0]['original_adverse_declared_count'] for arm in result['arms']) == 1
    assert sum(arm['dimensions'][0]['selected_declared_outcome_counts']['favorable'] for arm in result['arms']) == 8
    for arm in result['arms']:
        dimension = arm['dimensions'][0]
        assert dimension['frozen_task_occurrence_count'] == 8
        assert sum(dimension[key] for key in ('original_adverse_declared_count',
                   'original_adverse_known_absent_count', 'original_adverse_unknown_count')) == 8
    assert any(by_name(result, i, 'grounding_original_adverse_declaration')['state'] == policy.STATES[1]
               for i in range(2))
    assert result['all_original_adverse_declarations_preserved']


def test_unresolved_and_cannot_assess_are_not_negative_labels():
    args = inputs()
    result = policy.project(*args)
    for arm in result['arms']:
        gate = next(row for row in arm['criteria'] if row['criterion'] == 'grounding_favorable_declaration')
        assert gate['frozen_denominator'] == 8
        assert gate['unknown_numerator_contribution_count'] > 0
        assert gate['state'] == policy.STATES[2]
    value = resolve.template(args[4], args[5], 'resolver')['declaration']
    value['slots'][0].update(state='resolved', declared_resolution_date='2027-01-08',
                             declared_judgment='cannot_assess', private_reason='Evidence unavailable')
    args[6:8] = [value, p(value)]
    result = policy.project(*args)
    assert sum(arm['dimensions'][0]['selected_declared_outcome_counts']['cannot_assess'] for arm in result['arms']) == 1


@pytest.mark.parametrize('population,known,unknown,direction,threshold,state', [
    (4, 3, 0, 'minimum', 7500, 0), (4, 2, 0, 'minimum', 7500, 1),
    (4, 2, 1, 'minimum', 7500, 2), (4, 1, 0, 'maximum', 2500, 0),
    (4, 1, 0, 'maximum', 2499, 1), (4, 0, 1, 'maximum', 0, 2),
    (3, 1, 0, 'minimum', 3333, 0), (3, 1, 0, 'minimum', 3334, 1),
    (3, 1, 0, 'maximum', 3333, 1), (3, 1, 0, 'maximum', 3334, 0),
    (4, 0, 4, 'minimum', 0, 0), (4, 0, 4, 'maximum', 10000, 0),
])
def test_exact_interval_boundary(population, known, unknown, direction, threshold, state):
    value = policy._bound('test', population, known, unknown, direction, threshold)
    assert value['state'] == policy.STATES[state]
    assert value['lower_possible_numerator'] == known
    assert value['upper_possible_numerator'] == known + unknown
    assert not value['statistical_confidence_interval']


@pytest.mark.parametrize('which', ['pin', 'spec', 'order', 'missing', 'extra', 'bool', 'threshold', 'latency',
                                   'dimension', 'agreement', 'trial_report', 'partial_resolution'])
def test_unrelated_or_invalid_policy_refused(which):
    args = inputs()
    value = args[-2]
    first = value['arm_criteria'][0]
    if which == 'spec': value['frozen_specification_sha256'] = '0' * 64
    elif which == 'order': value['arm_criteria'].reverse()
    elif which == 'missing': value['arm_criteria'].pop()
    elif which == 'extra': first['deployment_approved'] = True
    elif which == 'bool': first['minimum_completion_bps'] = True
    elif which == 'threshold': first['minimum_timely_completion_bps'] = 10001
    elif which == 'latency': first['maximum_elapsed_ms'] = -1
    elif which == 'dimension': first['minimum_favorable_bps'].pop('grounding')
    elif which == 'agreement': args[5] = '0' * 64
    elif which == 'trial_report': args[3] = '0' * 64
    elif which == 'partial_resolution': args[7] = '0' * 64
    args[-1] = '0' * 64 if which == 'pin' else p(value)
    with pytest.raises(ValueError):
        policy.project(*args)


def test_no_input_mutation_and_deterministic_exact_output():
    args = inputs()
    saved = deepcopy(args)
    value = policy.project(*args)
    assert value == policy.project(*args)
    value['arms'][0]['dimensions'].clear()
    assert args == saved
