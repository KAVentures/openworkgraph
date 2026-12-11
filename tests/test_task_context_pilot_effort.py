"""Implementation time accounting must preserve all planned effort cells."""
import copy
from fractions import Fraction

import pytest

from evals import task_context_ablation as ab
from evals import task_context_pilot_effort as effort
from evals import task_context_pilot_workspace as ws
from evals import task_context_pilot_gate as gate
from test_task_context_pilot_workspace import setup, prepare


@pytest.fixture
def study(setup):
    root, pin, _ = prepare(setup)
    plan = ws.open_workspace(root, pin)[1]['plan']
    return plan, pin


def cell(minutes, basis='estimated', pin=None):
    return {'person_minutes': minutes, 'basis': basis, 'source_sha256': pin}


def complete(plan, pin):
    spec = effort.template(plan, pin)
    for fold in spec['fixed_by_fold_arm'].values():
        for arm, components in fold.items():
            value = {'control': 10, 'observed': 8, 'augmented': 5}[arm]
            for key in components:
                components[key] = cell(value)
    for row in spec['cases']:
        value = {'control': 20, 'observed': 15, 'augmented': 10}[row['arm']]
        for key in row['components']:
            row['components'][key] = cell(value)
    return spec


def test_exact_full_implementation_includes_both_folds_and_fixed_cost(study):
    plan, pin = study
    spec = complete(*study)
    report = effort.evaluate(plan, pin, spec, ab.digest(spec))
    combined = report['full_implementation']
    assert combined['arms']['control']['complete_declared_person_minutes'] == 300
    assert combined['arms']['augmented']['complete_declared_person_minutes'] == 150
    assert combined['arms']['control']['component_count'] == 18
    assert gate.parse(combined['candidate_minus_control']['augmented']['relative_person_time_reduction']) == Fraction(1, 2)
    assert combined['candidate_minus_control']['augmented']['candidate_minus_control_person_minutes'] == -150
    assert effort.criterion(report, 'augmented', 5000) == 'met'
    assert effort.criterion(report, 'augmented', 5001) == 'not_met'
    assert report['by_fold']['development']['arms']['control']['complete_declared_person_minutes'] == 110
    assert report['by_fold']['holdout']['arms']['control']['complete_declared_person_minutes'] == 190
    assert not report['cash_savings_inferred']
    assert not report['runtime_economics_modified']
    assert not report['time_sources_verified']
    assert report['effort_report_sha256'] == ab.digest({k: v for k, v in report.items()
                                                       if k != 'effort_report_sha256'})


def test_missing_fixed_component_blocks_comparison(study):
    plan, pin = study
    spec = complete(*study)
    spec['fixed_by_fold_arm']['development']['augmented']['setup'] = None
    report = effort.evaluate(plan, pin, spec, ab.digest(spec))
    arm = report['full_implementation']['arms']['augmented']
    assert arm['known_person_minutes_subtotal'] == 145
    assert arm['unknown_components'] == 1
    assert arm['complete_declared_person_minutes'] is None
    assert effort.criterion(report, 'augmented', 0) == 'unresolved'
    assert report['by_fold']['holdout']['arms']['augmented']['complete_declared_person_minutes'] == 95


def test_null_template_is_unknown_not_free(study):
    plan, pin = study
    spec = effort.template(plan, pin)
    result = effort.evaluate(plan, pin, spec, ab.digest(spec))
    for arm in ab.ARMS:
        summary = result['full_implementation']['arms'][arm]
        assert summary['known_person_minutes_subtotal'] == 0
        assert summary['complete_declared_person_minutes'] is None
        assert summary['unknown_components'] == 18
    assert effort.criterion(result, 'augmented', 0) == 'unresolved'


def test_zero_control_does_not_invent_savings_ratio(study):
    plan, pin = study
    spec = complete(*study)
    for fold in spec['fixed_by_fold_arm'].values():
        for key in fold['control']:
            fold['control'][key] = cell(0, 'declared_zero')
    for row in spec['cases']:
        if row['arm'] == 'control':
            for key in row['components']:
                row['components'][key] = cell(0, 'declared_zero')
    result = effort.evaluate(plan, pin, spec, ab.digest(spec))
    delta = result['full_implementation']['candidate_minus_control']['augmented']
    assert delta['candidate_minus_control_person_minutes'] == 150
    assert delta['relative_person_time_reduction'] is None
    assert effort.criterion(result, 'augmented', 0) == 'unresolved'


@pytest.mark.parametrize('bad', [
    cell(-1), cell(True), cell(1.0), cell(10**7 + 1), cell(1, 'declared_zero'),
    cell(0, 'declared_zero', 'a'*64), cell(1, 'measured'), cell(1, 'allocated'),
    cell(1, 'invented'), cell(1, 'estimated', 'bad'),
])
def test_bad_component_refused(study, bad):
    plan, pin = study
    spec = complete(*study)
    spec['cases'][0]['components']['discovery'] = bad
    with pytest.raises(ValueError):
        effort.evaluate(plan, pin, spec, ab.digest(spec))


def test_measured_and_allocated_are_declared_bases_not_attestation(study):
    plan, pin = study
    spec = complete(*study)
    spec['cases'][0]['components']['discovery'] = cell(8, 'measured', 'a'*64)
    spec['cases'][0]['components']['skill_authoring'] = cell(8, 'allocated', 'b'*64)
    report = effort.evaluate(plan, pin, spec, ab.digest(spec))
    assert report['full_implementation']['arms']['control']['basis_counts']['measured'] == 1
    assert not report['shared_time_allocation_verified']


@pytest.mark.parametrize('bad', ['pin', 'workspace', 'plan', 'duplicate', 'missing', 'extra',
                                 'unknown-arm', 'unknown-case', 'fixed-fold', 'fixed-key', 'scope'])
def test_exact_effort_population_and_pins(study, bad):
    plan, pin = study
    spec = complete(*study)
    expected_pin = None
    if bad == 'pin':
        expected_pin = 'a'*64
    elif bad == 'workspace':
        spec['workspace_sha256'] = 'a'*64
    elif bad == 'plan':
        spec['plan_sha256'] = 'a'*64
    elif bad == 'duplicate':
        spec['cases'][1] = copy.deepcopy(spec['cases'][0])
    elif bad == 'missing':
        spec['cases'].pop()
    elif bad == 'extra':
        spec['cases'].append(copy.deepcopy(spec['cases'][0]))
    elif bad == 'unknown-arm':
        spec['cases'][0]['arm'] = 'unknown'
    elif bad == 'unknown-case':
        spec['cases'][0]['case_id'] = 'unknown'
    elif bad == 'fixed-fold':
        spec['fixed_by_fold_arm'].pop('development')
    elif bad == 'fixed-key':
        spec['fixed_by_fold_arm']['holdout']['control'].pop('setup')
    else:
        spec['scope'] = 'runtime_cost'
    with pytest.raises(ValueError):
        effort.evaluate(plan, pin, spec, expected_pin or ab.digest(spec))
