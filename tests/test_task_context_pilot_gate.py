"""Finite-cohort decision semantics and existing blinded/economics integration."""
from fractions import Fraction
import copy

import pytest
from evals import task_context_pilot_gate as gate


@pytest.mark.parametrize('values,stable,wrong', [
    ([True, True], True, True),
    ([False, False], False, False),
    ([True, None], None, True),
    ([False, None], False, None),
    ([None, None], None, None),
    ([True, False], False, True),
])
def test_replicate_semantics(values, stable, wrong):
    assert gate.all_true(values) is stable
    assert gate.any_true(values) is wrong


def test_case_level_bounds():
    assert gate.bounds([True, False, None]) == (Fraction(1, 3), Fraction(2, 3))
    assert gate.bounds([None, None]) == (0, 1)
    with pytest.raises(ValueError):
        gate.bounds([])
    with pytest.raises(ValueError):
        gate.bounds([1])


def rows(left, right, metric):
    return [{'arms': {'control': {metric: a}, 'augmented': {metric: b}}}
            for a, b in zip(left, right)]


@pytest.mark.parametrize('metric', ['stable_success', 'any_wrong'])
def test_paired_bounds_include_every_case(metric):
    a = [True, False, None, False, None, True]
    b = [False, True, False, None, None, True]
    bounds, counts = gate.paired_bounds(rows(a, b, metric), metric, 'augmented')
    assert bounds == (Fraction(-2, 6), Fraction(2, 6))
    assert counts == {'candidate_better': 1, 'candidate_worse': 1, 'equal': 1, 'unknown': 3}


def test_paired_bounds_are_sharp_by_exhaustive_enumeration():
    from itertools import product
    for left in product((False, True, None), repeat=2):
        for right in product((False, True, None), repeat=2):
            options = [[0, 1] if v is None else [int(v)] for v in left + right]
            possible = [Fraction(b + c - a - d, 2) for a, d, b, c in product(*options)]
            pair, _ = gate.paired_bounds(rows(left, right, 'stable_success'), 'stable_success', 'augmented')
            assert pair == (min(possible), max(possible))


def test_gate_boundary_and_uncertainty():
    pair = (Fraction(1, 4), Fraction(3, 4))
    assert gate.threshold(pair, Fraction(1, 4), True) == 'met'
    assert gate.threshold(pair, Fraction(3, 4), False) == 'met'
    assert gate.threshold(pair, Fraction(1, 2), True) == 'unresolved'
    assert gate.threshold(pair, Fraction(1, 2), False) == 'unresolved'
    assert gate.threshold(pair, 1, True) == 'not_met'
    assert gate.threshold(pair, 0, False) == 'not_met'


def arm(cost, upper=1):
    return {'cost_per_qualified_success_minor': gate.rational(None if cost is None else Fraction(cost)),
            'qualified_success_upper': gate.rational(Fraction(upper))}


@pytest.mark.parametrize('control,candidate,upper,expected,saving', [
    (100, 80, 1, ('met', 'met'), Fraction(1, 5)),
    (100, 81, 1, ('not_met', 'not_met'), Fraction(19, 100)),
    (0, 0, 1, ('met', 'unresolved'), None),
    (None, 80, 1, ('met', 'unresolved'), None),
    (100, None, 1, ('unresolved', 'unresolved'), None),
    (100, None, 0, ('not_met', 'not_met'), None),
])
def test_cost_gates(control, candidate, upper, expected, saving):
    spec = {'maximum_cost_per_success_minor': 80, 'minimum_relative_cost_saving_bps': 2000}
    gates, result = gate.cost_gates(arm(control), arm(candidate, upper), spec)
    assert (gates['absolute_cost_per_success'], gates['relative_cost_saving']) == expected
    assert gate.parse(result) == saving


@pytest.fixture
def dataset():
    plan = {'replicates': 2, 'cases': [{'case_id': 'a', 'fold': 'holdout'},
                                       {'case_id': 'b', 'fold': 'development'}], 'slots': []}
    report = {'slots': []}
    for c in plan['cases']:
        for arm_name in ('control', 'observed', 'augmented'):
            for rep in (1, 2):
                slot = {'case_id': c['case_id'], 'arm': arm_name, 'replicate': rep,
                        'slot_id': f"{c['case_id']}-{arm_name}-{rep}"}
                plan['slots'].append(slot)
                report['slots'].append({**slot, 'fold': c['fold'], 'status': 'completed',
                                        'qualified_success': True, 'consequential_wrong_action': False})
    return plan, report


def test_case_rows_group_by_case_not_replicate(dataset):
    plan, report = dataset
    candidate = next(r for r in report['slots'] if r['slot_id'] == 'a-augmented-1')
    candidate.update(status='timeout', qualified_success=False, consequential_wrong_action=None)
    cases = gate.case_rows(plan, report)
    assert len(cases) == 1
    assert cases[0]['arms']['augmented']['stable_success'] is False
    assert cases[0]['arms']['augmented']['any_wrong'] is None
    assert cases[0]['arms']['control']['stable_success'] is True
    assert cases[0]['arms']['augmented']['unrecorded_attempts'] == 0
    candidate.update(status='interrupted', qualified_success=None)
    cases = gate.case_rows(plan, report)
    assert cases[0]['arms']['augmented']['stable_success'] is None
    assert cases[0]['arms']['augmented']['unrecorded_attempts'] == 1


@pytest.mark.parametrize('mutation', ['duplicate', 'missing', 'wrong-arm', 'wrong-fold', 'fake-failure', 'fake-success'])
def test_case_rows_reject_inconsistent_inventory(dataset, mutation):
    plan, report = dataset
    r = report['slots'][0]
    if mutation == 'duplicate':
        report['slots'][1] = copy.deepcopy(r)
    elif mutation == 'missing':
        report['slots'].pop()
    elif mutation == 'wrong-arm':
        r['arm'] = 'observed'
    elif mutation == 'wrong-fold':
        r['fold'] = 'development'
    elif mutation == 'fake-failure':
        r['status'] = 'timeout'
    else:
        r['consequential_wrong_action'] = True
    with pytest.raises(ValueError):
        gate.case_rows(plan, report)


def test_declared_criteria_are_not_deployment_authorization():
    from evals import task_context_ablation as ab, task_context_collector as collector
    task = 'Review exact invoice status'
    materials = {'a': {'task': task, 'rubric': 'Compare retained source',
                       'ground_truth_reviewer_id': 'ground', 'approved': True}}
    plan = ab.plan([{'case_id': 'a', 'fold': 'holdout', 'source_state_sha256': 'a'*64,
                     'task_sha256': collector.sha(task.encode()),
                     'request_sha256_by_arm': dict(zip(ab.ARMS, ['b'*64, 'c'*64, 'd'*64]))}],
                   {'model_id': 'fixture', 'settings_sha256': 'e'*64})
    spec = {'primary_arm': 'augmented', 'currency': 'SEK', 'minimum_holdout_cases': 1,
            'minimum_stable_success_bps': 10000, 'maximum_any_wrong_bps': 0,
            'maximum_stable_success_loss_bps': 0, 'maximum_any_wrong_increase_bps': 0,
            'maximum_cost_per_success_minor': 80, 'minimum_relative_cost_saving_bps': 2000}
    criteria = gate.freeze(plan, plan['plan_sha256'], materials, spec)
    assert criteria['thresholds']['primary_arm'] == 'augmented'
    assert criteria['execution_authorized'] is False
    assert criteria['prospective_registration_verified'] is False
    report = {'format': gate.econ.FORMAT, 'plan_sha256': plan['plan_sha256'], 'currency': 'SEK',
              'slots': [{**s, 'fold': 'holdout', 'status': 'completed', 'qualified_success': True,
                         'consequential_wrong_action': False} for s in plan['slots']],
              'by_fold': {'holdout': {'arms': {'control': arm(100), 'observed': arm(90), 'augmented': arm(80)}}},
              **dict.fromkeys(('execution_authorized', 'superiority_claimed', 'billing_verified', 'transport_attested'), False)}
    report['report_sha256'] = ab.digest(report)
    result = gate.assess(plan, plan['plan_sha256'], materials, criteria, criteria['criteria_sha256'], report)
    assert result['decision'] == 'declared_criteria_met_review_required'
    assert not result['execution_authorized'] and not result['population_inference_performed']
    with pytest.raises(ValueError):
        gate.assess(plan, plan['plan_sha256'], materials, criteria, '0'*64, report)
    altered = copy.deepcopy(materials); altered['a']['rubric'] = 'New rubric'
    with pytest.raises(ValueError):
        gate.assess(plan, plan['plan_sha256'], altered, criteria, criteria['criteria_sha256'], report)
    report['slots'][0]['qualified_success'] = False
    with pytest.raises(ValueError):
        gate.assess(plan, plan['plan_sha256'], materials, criteria, criteria['criteria_sha256'], report)
