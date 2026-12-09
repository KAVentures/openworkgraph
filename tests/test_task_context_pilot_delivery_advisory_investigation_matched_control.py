"""Explicit matched control comparisons preserve incomplete pairs and fixed rosters."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_cohort as cohort
from evals import task_context_pilot_delivery_advisory_investigation_matched_control as control
from test_task_context_pilot_delivery_advisory_investigation_cohort import make_case, outcome, sha


@pytest.fixture
def study():
    left = cohort.group('control', 'latency', 'milliseconds', 'decrease', 2)
    right = cohort.group('intervention', 'latency', 'milliseconds', 'decrease', 2)
    cases = [make_case('c1', 'control'), make_case('c2', 'control'),
             make_case('c3', 'control'), make_case('i1', 'intervention'),
             make_case('i2', 'intervention'), make_case('i3', 'intervention')]
    spec = cohort.specification([left, right], cases)
    sources = {
        'c1': outcome(cases[0], left, 20, 15),
        'c2': outcome(cases[1], left, 7, 5),
        'c3': outcome(cases[2], left, 11, 9),
        'i1': outcome(cases[3], right, 21, 8),
        'i2': outcome(cases[4], right, 5, 6),
    }
    report = cohort.project(spec, cohort.digest(spec), sources)
    matches = [control.match('p' + str(n), 'c' + str(n), 'i' + str(n)) for n in range(1, 4)]
    protocol = control.protocol(spec, cohort.digest(spec), 'control', 'intervention', matches,
                                minimum_incremental_improvement=2)
    return spec, report, protocol


def compare(study):
    spec, report, protocol = study
    return control.compare(spec, cohort.digest(spec), report, report[cohort.PIN],
                           protocol, control.digest(protocol))


def resign(report):
    report[cohort.PIN] = cohort.digest({key: value for key, value in report.items() if key != cohort.PIN})


def test_matched_arithmetic_and_unresolved_sensitivity_bounds(study):
    result = compare(study)
    assert result['frozen_pair_count'] == 3
    assert result['comparable_pair_count'] == 2
    assert result['noncomparable_pair_count'] == 1
    assert result['pairs'][0]['intervention_minus_control_directional_improvement'] == 8
    assert result['pairs'][1]['intervention_minus_control_directional_improvement'] == -3
    assert result['pairs'][2]['intervention_minus_control_directional_improvement'] is None
    assert result['disposition_counts'] == {
        'not_comparable': 1, 'incremental_improvement_not_met': 1,
        'intervention_criterion_not_met': 0, 'declared_incremental_criterion_met': 1}
    assert result['declared_incremental_success_fraction_all_frozen_pairs'] == {'numerator': 1, 'denominator': 3}
    assert result['declared_incremental_success_fraction_comparable_pairs_only'] == {'numerator': 1, 'denominator': 2}
    assert result['unresolved_pair_success_sensitivity_bounds'] == {
        'lower_if_no_unresolved_pair_met_criterion': {'numerator': 1, 'denominator': 3},
        'upper_if_every_unresolved_pair_met_criterion': {'numerator': 2, 'denominator': 3},
        'not_a_statistical_confidence_interval': True}
    assert result['directional_increment_descriptive']['mean'] == {'numerator': 5, 'denominator': 2}
    assert not result['random_assignment_verified']
    assert not result['parallel_trends_established']
    assert not result['statistical_inference_performed']
    assert not result['causal_effect_established']
    assert not result['roi_established']
    assert not result['execution_authorized']


def test_empty_retained_population_never_imputes_improvement(study):
    spec, _, protocol = study
    report = cohort.project(spec, cohort.digest(spec), {})
    result = compare((spec, report, protocol))
    assert result['comparable_pair_count'] == 0
    assert result['noncomparable_pair_count'] == 3
    assert result['directional_increment_descriptive']['mean'] is None
    assert result['declared_incremental_success_fraction_comparable_pairs_only'] is None
    assert result['unresolved_pair_success_sensitivity_bounds']['upper_if_every_unresolved_pair_met_criterion'] == {
        'numerator': 1, 'denominator': 1}


def test_intervention_threshold_requirement_not_bypassed_by_control_decline():
    left = cohort.group('control', 'latency', 'milliseconds', 'decrease', 2)
    right = cohort.group('intervention', 'latency', 'milliseconds', 'decrease', 2)
    a, b = make_case('c1', 'control'), make_case('i1', 'intervention')
    spec = cohort.specification([left, right], [a, b])
    report = cohort.project(spec, cohort.digest(spec), {
        'c1': outcome(a, left, 10, 30), 'i1': outcome(b, right, 21, 18)})
    protocol = control.protocol(spec, cohort.digest(spec), 'control', 'intervention',
                                [control.match('p1', 'c1', 'i1')], minimum_incremental_improvement=2)
    result = compare((spec, report, protocol))
    assert result['pairs'][0]['intervention_minus_control_directional_improvement'] == 23
    assert result['pairs'][0]['disposition'] == 'intervention_criterion_not_met'
    protocol['require_intervention_criterion_met'] = False
    result = compare((spec, report, protocol))
    assert result['pairs'][0]['disposition'] == 'declared_incremental_criterion_met'
    assert not result['business_outcome_verified']


def test_reused_artifact_and_plan_are_explicit_not_independence():
    left = cohort.group('control', 'latency', 'milliseconds', 'decrease', 0)
    right = cohort.group('intervention', 'latency', 'milliseconds', 'decrease', 0)
    a, b = make_case('c1', 'control'), make_case('i1', 'intervention')
    b['investigation_plan_sha256'] = a['investigation_plan_sha256']
    spec = cohort.specification([left, right], [a, b])
    pin = sha('shared artifact')
    report = cohort.project(spec, cohort.digest(spec), {
        'c1': outcome(a, left, 10, 7, left_pin=pin),
        'i1': outcome(b, right, 10, 5, left_pin=pin)})
    protocol = control.protocol(spec, cohort.digest(spec), 'control', 'intervention',
                                [control.match('p1', 'c1', 'i1')])
    result = compare((spec, report, protocol))
    assert result['pairs'][0]['same_declared_investigation_plan']
    assert result['pairs'][0]['shared_observation_artifact_sha256'] == [pin]
    assert result['pairs_sharing_observation_artifacts_count'] == 1
    assert not result['case_independence_verified']


@pytest.mark.parametrize('fault', ['missing_pair', 'repeated_control', 'repeated_intervention',
                                  'alias_pair_id', 'unknown_case', 'swapped_arm',
                                  'self_control', 'extra_field', 'boolean_minimum', 'wrong_spec'])
def test_exact_pair_roster_and_protocol_refused(study, fault):
    spec, report, protocol = deepcopy(study)
    row = protocol['pairs'][0]
    if fault == 'missing_pair':
        protocol['pairs'].pop()
    elif fault == 'repeated_control':
        protocol['pairs'][1]['control_case_id'] = row['control_case_id']
    elif fault == 'repeated_intervention':
        protocol['pairs'][1]['intervention_case_id'] = row['intervention_case_id']
    elif fault == 'alias_pair_id':
        protocol['pairs'][1]['pair_id'] = row['pair_id'].upper()
    elif fault == 'unknown_case':
        row['control_case_id'] = 'unknown'
    elif fault == 'swapped_arm':
        row['control_case_id'], row['intervention_case_id'] = row['intervention_case_id'], row['control_case_id']
    elif fault == 'self_control':
        row['intervention_case_id'] = row['control_case_id']
    elif fault == 'extra_field':
        row['approved'] = True
    elif fault == 'boolean_minimum':
        protocol['minimum_incremental_improvement'] = True
    else:
        protocol['cohort_specification_sha256'] = '0' * 64
    with pytest.raises(ValueError):
        compare((spec, report, protocol))


@pytest.mark.parametrize('field,value', [('unit', 'count'), ('direction', 'increase'),
                                        ('metric', 'errors'), ('minimum_improvement', 1),
                                        ('require_followup_threshold_met', False)])
def test_groups_must_share_exact_metric_semantics(study, field, value):
    spec, _, protocol = deepcopy(study)
    spec['groups'][1][field] = value
    with pytest.raises(ValueError):
        control.protocol(spec, cohort.digest(spec), 'control', 'intervention', protocol['pairs'])


def test_matched_cases_require_equal_threshold(study):
    spec, _, protocol = deepcopy(study)
    spec['cases'][3]['threshold'] = 11
    with pytest.raises(ValueError):
        control.protocol(spec, cohort.digest(spec), 'control', 'intervention', protocol['pairs'])


@pytest.mark.parametrize('fault', ['arithmetic', 'case_identity', 'invented_missing_value',
                                  'summary', 'count', 'authority', 'missing_report_pin'])
def test_resigned_invalid_cohort_refused(study, fault):
    spec, report, protocol = deepcopy(study)
    if fault == 'arithmetic':
        report['cases'][0]['directional_improvement'] = 99
    elif fault == 'case_identity':
        report['cases'][0]['criterion_id'] = 'other'
    elif fault == 'invented_missing_value':
        report['cases'][-1]['directional_improvement'] = 0
    elif fault == 'summary':
        report['groups'][0]['comparable_case_count'] += 1
    elif fault == 'count':
        report['comparable_case_count'] += 1
    elif fault == 'authority':
        report['execution_authorized'] = True
    else:
        report['cases'][0]['outcome_report_sha256'] = None
    resign(report)
    with pytest.raises(ValueError):
        compare((spec, report, protocol))


def test_determinism_independent_pin_and_no_input_mutation(study):
    spec, report, protocol = study
    saved = deepcopy(study)
    result = compare(study)
    assert result == compare(study)
    assert study == saved
    assert result[control.PIN] == control.digest({key: value for key, value in result.items() if key != control.PIN})
    with pytest.raises(ValueError):
        control.compare(spec, cohort.digest(spec), report, report[cohort.PIN], protocol, '0' * 64)
