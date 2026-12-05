"""Matched declared endpoint arithmetic and explicit missingness."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_pair_delta as pair


def observed(value, label='a', state='threshold_met'):
    return {'declared_observed_value': value, 'disposition': state,
            'observation_artifact_bytes_sha256': label * 64}


def missing():
    return {'declared_observed_value': None, 'disposition': 'missing_observation',
            'observation_artifact_bytes_sha256': None}


@pytest.mark.parametrize('before,after,states', [
    (None, None, ('report_unobserved', 'report_unobserved')),
    (None, missing(), ('report_unobserved', 'observation_missing')),
    (missing(), None, ('observation_missing', 'report_unobserved')),
    (missing(), missing(), ('observation_missing', 'observation_missing')),
    (None, observed(0), ('report_unobserved', 'observed')),
    (observed(0), missing(), ('observed', 'observation_missing')),
])
def test_missingness_does_not_impute_zero(before, after, states):
    result = pair.compare(before, after, 'count', 'decrease', 1, True)
    assert (result['baseline']['state'], result['followup']['state']) == states
    assert result['disposition'] == 'not_comparable'
    assert result['followup_minus_baseline'] is None
    assert result['directional_improvement'] is None
    assert result['minimum_improvement_met'] is None
    assert result['followup_threshold_met'] is None
    assert not result['pair_comparable']


@pytest.mark.parametrize('direction,before,after,minimum,expected,disposition', [
    ('decrease', 8, 3, 5, 5, 'declared_change_criterion_met'),
    ('increase', 3, 8, 5, 5, 'declared_change_criterion_met'),
    ('decrease', 3, 8, 0, -5, 'minimum_change_not_met'),
    ('increase', 8, 3, 0, -5, 'minimum_change_not_met'),
    ('increase', 3, 4, 2, 1, 'minimum_change_not_met'),
    ('decrease', 0, 0, 0, 0, 'declared_change_criterion_met'),
    ('decrease', 0, 0, 1, 0, 'minimum_change_not_met'),
])
def test_exact_integer_directional_arithmetic(direction, before, after, minimum, expected, disposition):
    result = pair.compare(observed(before), observed(after, 'b'), 'count', direction, minimum, True)
    assert result['pair_comparable']
    assert result['followup_minus_baseline'] == after - before
    assert result['directional_improvement'] == expected
    assert result['disposition'] == disposition
    assert not result['measurement_truth_verified']
    assert not result['causal_effect_established']


def test_followup_threshold_requirement_is_separate():
    before, after = observed(10), observed(5, 'b', 'threshold_not_met')
    required = pair.compare(before, after, 'count', 'decrease', 5, True)
    optional = pair.compare(before, after, 'count', 'decrease', 5, False)
    assert required['minimum_improvement_met']
    assert not required['followup_threshold_met']
    assert required['disposition'] == 'followup_threshold_not_met'
    assert optional['disposition'] == 'declared_change_criterion_met'


def test_same_retained_bytes_do_not_create_independent_measurement():
    result = pair.compare(observed(4), observed(4), 'bytes', 'decrease', 0, False)
    assert result['same_observation_artifact_bytes']
    assert result['directional_improvement'] == 0
    assert not result['causal_effect_established']
    with pytest.raises(ValueError):
        pair.compare(observed(4), observed(5), 'bytes', 'decrease', 0, False)
    with pytest.raises(ValueError):
        pair.compare(observed(4), observed(4, state='threshold_not_met'), 'bytes', 'decrease', 0, False)


@pytest.mark.parametrize('unit,value', [('count', True), ('count', -1), ('count', 10 ** 12 + 1),
                                        ('basis_points', 10001), ('bytes', 1.5)])
def test_invalid_measurement_refused(unit, value):
    with pytest.raises(ValueError):
        pair.compare(observed(value), observed(0, 'b'), unit, 'decrease', 0, False)


@pytest.mark.parametrize('fault', [
    {'unit': 'unknown'}, {'direction': 'automatic'}, {'minimum': True},
    {'minimum': -1}, {'minimum': 10 ** 12 + 1}, {'required': 1},
])
def test_bad_comparison_declaration_refused(fault):
    args = {'unit': 'count', 'direction': 'decrease', 'minimum': 0, 'required': True, **fault}
    with pytest.raises(ValueError):
        pair.compare(observed(0), observed(0), *args.values())


@pytest.mark.parametrize('bad', [
    {**missing(), 'observation_artifact_bytes_sha256': 'a' * 64},
    {**observed(1), 'disposition': 'missing_observation'},
    {**observed(1), 'observation_artifact_bytes_sha256': None},
    {**observed(1), 'approved': True},
])
def test_invalid_endpoint_correspondence_refused(bad):
    with pytest.raises(ValueError):
        pair.endpoint(bad, 'count')


def test_does_not_mutate_source_observations():
    before, after = observed(2), observed(3, 'b')
    saved = deepcopy((before, after))
    assert pair.compare(before, after, 'milliseconds', 'increase', 1, False) == pair.compare(
        before, after, 'milliseconds', 'increase', 1, False)
    assert (before, after) == saved
