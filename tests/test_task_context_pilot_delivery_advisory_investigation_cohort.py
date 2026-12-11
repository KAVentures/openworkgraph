"""Frozen cohorts preserve missing outcomes, exact units and denominators."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_cohort as cohort
from evals import task_context_pilot_delivery_advisory_investigation_pair_delta as pair


def sha(label):
    return cohort.digest(label)


def make_group(name='latency', unit='milliseconds', metric='latency'):
    return cohort.group(name, metric, unit, 'decrease', 2)


def make_case(name, group='latency', operator='at_most', threshold=10):
    return cohort.case(name, group, sha(name + 'plan'), sha(name + 'protocol'), 't',
                       sha(name + 'task'), 'c1', operator, threshold)


def observation(amount, threshold, operator, pin):
    if amount is None:
        return {'declared_observed_value': None, 'disposition': 'missing_observation',
                'observation_artifact_bytes_sha256': None}
    met = amount <= threshold if operator == 'at_most' else amount >= threshold if operator == 'at_least' else amount == threshold
    return {'declared_observed_value': amount, 'disposition': 'threshold_met' if met else 'threshold_not_met',
            'observation_artifact_bytes_sha256': pin}


def outcome(original, group, left, right, *, before_missing=False, after_missing=False,
            left_pin=None, right_pin=None):
    before = None if before_missing else observation(left, original['threshold'], original['operator'],
                                                     left_pin or sha(original['case_id'] + 'left'))
    after = None if after_missing else observation(right, original['threshold'], original['operator'],
                                                   right_pin or sha(original['case_id'] + 'right'))
    row = {
        'task_id': original['task_id'], 'task_sha256': original['task_sha256'],
        'criterion_id': original['criterion_id'], 'original_criterion': {
            'criterion_id': original['criterion_id'], 'metric': group['metric'], 'unit': group['unit'],
            'operator': original['operator'], 'threshold': original['threshold'],
            'artifact_id': 'metric',
        },
        **pair.compare(before, after, group['unit'], group['direction'],
                       group['minimum_improvement'], group['require_followup_threshold_met']),
        'baseline_task_evidence_sha256': None if before_missing else sha(original['case_id'] + 'left-task'),
        'followup_task_evidence_sha256': None if after_missing else sha(original['case_id'] + 'right-task'),
        'actual_task_execution_verified': False,
    }
    value = {
        'format': cohort.OUTCOME_FORMAT,
        'investigation_plan_sha256': original['investigation_plan_sha256'],
        'protocol_bytes_sha256': original['protocol_bytes_sha256'],
        'baseline_history_sha256': sha(original['case_id'] + 'baseline'),
        'extended_history_sha256': sha(original['case_id'] + 'extended'),
        'baseline_snapshot': {
            'snapshot_number': 2, 'snapshot_id': 'before', 'declared_date': '2027-01-01',
            'evidence_sha256': None if before_missing else sha(original['case_id'] + 'before-evidence'),
            'acceptance_sha256': None,
        },
        'followup_snapshot': {
            'snapshot_number': 3, 'snapshot_id': 'after', 'declared_date': '2027-01-02',
            'evidence_sha256': None if after_missing else sha(original['case_id'] + 'after-evidence'),
            'acceptance_sha256': None,
        },
        'exact_original_baseline_prefix_preserved': True,
        'selected_criterion_count': 1, 'comparisons': [row],
        **dict.fromkeys(cohort.FALSE_FIELDS, False), 'resolved_original_action_count': 0,
    }
    return resign(value)


def resign(value):
    value[cohort.OUTCOME_PIN] = cohort.digest({k: v for k, v in value.items() if k != cohort.OUTCOME_PIN})
    return value, value[cohort.OUTCOME_PIN]


@pytest.fixture
def roster():
    group = make_group()
    cases = [make_case(name) for name in ('a', 'b', 'c', 'd', 'e')]
    value = cohort.specification([group], cases)
    sources = {
        'a': outcome(cases[0], group, 14, 8),
        'b': outcome(cases[1], group, 5, 6),
        'c': outcome(cases[2], group, 20, 15),
        'd': outcome(cases[3], group, 8, None),
    }
    return value, sources


def project(value, sources):
    return cohort.project(value, cohort.digest(value), sources)


def test_frozen_denominator_includes_missing_reports_and_observations(roster):
    value, sources = roster
    result = project(value, sources)
    group = result['groups'][0]
    assert group['declared_case_count'] == 5
    assert group['retained_report_count'] == 4
    assert group['comparable_case_count'] == 3
    assert group['noncomparable_case_count'] == 2
    assert group['disposition_counts'] == {
        'report_not_retained': 1, 'not_comparable': 1, 'minimum_change_not_met': 1,
        'followup_threshold_not_met': 1, 'declared_change_criterion_met': 1,
    }
    assert group['declared_success_fraction_all_frozen_cases'] == {'numerator': 1, 'denominator': 5}
    assert group['declared_success_fraction_comparable_cases_only'] == {'numerator': 1, 'denominator': 3}
    assert group['endpoint_state_counts']['followup']['observation_missing'] == 1
    assert group['endpoint_state_counts']['followup']['report_not_retained'] == 1
    assert result['cases'][-1]['baseline'] is None
    assert result['cases'][-2]['followup']['value'] is None
    assert not result['all_frozen_cases_comparable']
    assert not result['all_frozen_declared_change_criteria_met']
    assert not result['causal_effect_established']
    assert not result['business_outcome_verified']
    assert not result['roi_established']
    assert not result['case_independence_verified']


def test_signed_descriptive_values_are_exact_and_use_comparable_denominator(roster):
    value, sources = roster
    summary = project(value, sources)['groups'][0]['directional_improvement_descriptive']
    assert summary == {
        'denominator_comparable_cases': 3, 'sum': 10, 'minimum': -1, 'maximum': 6,
        'mean': {'numerator': 10, 'denominator': 3}, 'median': {'numerator': 5, 'denominator': 1},
        'positive_count': 2, 'zero_count': 0, 'negative_count': 1,
    }


def test_even_median_and_repeated_artifact_cross_case():
    group = make_group()
    cases = [make_case('a'), make_case('b')]
    pin = sha('reused')
    sources = {'a': outcome(cases[0], group, 10, 7, left_pin=pin),
               'b': outcome(cases[1], group, 10, 4, left_pin=pin)}
    result = project(cohort.specification([group], cases), sources)
    row = result['groups'][0]
    assert row['directional_improvement_descriptive']['median'] == {'numerator': 9, 'denominator': 2}
    assert row['cross_case_reused_observation_artifact_count'] == 1
    assert row['cross_case_reused_observation_artifact_sha256'] == [pin]
    assert row['all_frozen_declared_change_criteria_met']
    assert not row['case_independence_verified']


def test_no_retained_reports_still_have_complete_roster(roster):
    value, _ = roster
    result = project(value, {})
    row = result['groups'][0]
    assert row['declared_case_count'] == 5
    assert row['comparable_case_count'] == 0
    assert row['declared_success_fraction_all_frozen_cases'] == {'numerator': 0, 'denominator': 1}
    assert row['declared_success_fraction_comparable_cases_only'] is None
    summary = row['directional_improvement_descriptive']
    assert summary['mean'] is None and summary['median'] is None and summary['sum'] is None
    assert result['missing_report_case_count'] == 5


def test_separate_metric_groups_never_aggregate_units():
    groups = [make_group(), make_group('errors', 'count', 'error_count')]
    cases = [make_case('a'), make_case('b', 'errors')]
    sources = {'a': outcome(cases[0], groups[0], 20, 10),
               'b': outcome(cases[1], groups[1], 6, 2)}
    result = project(cohort.specification(groups, cases), sources)
    assert [row['unit'] for row in result['groups']] == ['milliseconds', 'count']
    assert [row['directional_improvement_descriptive']['sum'] for row in result['groups']] == [10, 4]
    assert not result['cross_group_numeric_aggregation_performed']


@pytest.mark.parametrize('fault', ['duplicate_case', 'case_alias', 'duplicate_exact_criterion',
                                  'unknown_group', 'empty_group', 'bad_unit', 'bad_threshold',
                                  'bad_pin', 'extra_field', 'boolean_minimum'])
def test_invalid_frozen_roster(roster, fault):
    value, sources = deepcopy(roster)
    if fault == 'duplicate_case':
        value['cases'].append(deepcopy(value['cases'][0]))
    elif fault == 'case_alias':
        value['cases'][1]['case_id'] = 'A'
    elif fault == 'duplicate_exact_criterion':
        row = deepcopy(value['cases'][0])
        row['case_id'] = 'other'
        value['cases'].append(row)
    elif fault == 'unknown_group':
        value['cases'][0]['group_id'] = 'other'
    elif fault == 'empty_group':
        value['groups'].append(make_group('other'))
    elif fault == 'bad_unit':
        value['groups'][0]['unit'] = 'seconds'
    elif fault == 'bad_threshold':
        value['cases'][0]['threshold'] = -1
    elif fault == 'bad_pin':
        value['cases'][0]['protocol_bytes_sha256'] = 'bad'
    elif fault == 'extra_field':
        value['cases'][0]['approved'] = True
    else:
        value['groups'][0]['minimum_improvement'] = True
    with pytest.raises(ValueError):
        project(value, sources)


@pytest.mark.parametrize('fault', ['report_pin', 'wrong_protocol', 'wrong_plan', 'wrong_task', 'wrong_unit',
                                  'wrong_metric', 'wrong_threshold', 'wrong_arithmetic', 'wrong_state',
                                  'invented_measurement', 'false_authority', 'duplicate_criterion',
                                  'missing_criterion', 'bad_prefix'])
def test_resigned_invalid_matched_report_refused(roster, fault):
    value, sources = deepcopy(roster)
    report, pin = sources['a']
    row = report['comparisons'][0]
    if fault == 'report_pin':
        sources['a'] = report, '0' * 64
    else:
        if fault == 'wrong_protocol':
            report['protocol_bytes_sha256'] = sha('other')
        elif fault == 'wrong_plan':
            report['investigation_plan_sha256'] = sha('other')
        elif fault == 'wrong_task':
            row['task_sha256'] = sha('other')
        elif fault == 'wrong_unit':
            row['unit'] = 'count'
        elif fault == 'wrong_metric':
            row['original_criterion']['metric'] = 'other'
        elif fault == 'wrong_threshold':
            row['original_criterion']['threshold'] = 1
        elif fault == 'wrong_arithmetic':
            row['directional_improvement'] = 999
        elif fault == 'wrong_state':
            row['baseline']['threshold_disposition'] = 'threshold_met'
        elif fault == 'invented_measurement':
            row['followup']['state'] = 'report_unobserved'
        elif fault == 'false_authority':
            report['execution_authorized'] = True
        elif fault == 'duplicate_criterion':
            report['comparisons'].append(deepcopy(row))
            report['selected_criterion_count'] += 1
        elif fault == 'missing_criterion':
            row['criterion_id'] = 'other'
        else:
            report['exact_original_baseline_prefix_preserved'] = False
        sources['a'] = resign(report)
    with pytest.raises(ValueError):
        project(value, sources)


def test_missing_reports_cannot_be_substituted_with_unknown_cases(roster):
    value, sources = roster
    sources['unknown'] = sources['a']
    with pytest.raises(ValueError):
        project(value, sources)


def test_unobserved_snapshot_and_missing_measurement_are_separate():
    group = make_group()
    cases = [make_case('a'), make_case('b')]
    sources = {'a': outcome(cases[0], group, None, 3, before_missing=True),
               'b': outcome(cases[1], group, None, 3)}
    result = project(cohort.specification([group], cases), sources)
    assert result['groups'][0]['endpoint_state_counts']['baseline'] == {
        'report_not_retained': 0, 'report_unobserved': 1, 'observation_missing': 1, 'observed': 0}
    assert all(row['directional_improvement'] is None for row in result['cases'])


def test_exact_same_endpoint_pair_cannot_be_relabelled_as_another_case():
    group = make_group()
    original = make_case('a')
    second = deepcopy(original)
    second.update(case_id='b', protocol_bytes_sha256=sha('other protocol'))
    a, _ = outcome(original, group, 10, 5)
    b = deepcopy(a)
    b['protocol_bytes_sha256'] = second['protocol_bytes_sha256']
    b['extended_history_sha256'] = sha('later enclosing history with same endpoint')
    value = cohort.specification([group], [original, second])
    with pytest.raises(ValueError):
        project(value, {'a': resign(a), 'b': resign(b)})


def test_exact_digest_and_no_input_mutation(roster):
    value, sources = roster
    saved = deepcopy(roster)
    first = project(value, sources)
    assert first == project(value, sources)
    assert (value, sources) == saved
    assert first[cohort.PIN] == cohort.digest({k: v for k, v in first.items() if k != cohort.PIN})
    with pytest.raises(ValueError):
        cohort.project(value, '0' * 64, sources)


@pytest.mark.parametrize('fault', ['missing_snapshot_pin', 'backwards_snapshot_date',
                                  'same_snapshot_id', 'wrong_task_evidence', 'unobserved_with_evidence'])
def test_exact_endpoint_provenance_rejects_resigned_report(roster, fault):
    value, sources = deepcopy(roster)
    report, _ = sources['a']
    if fault == 'missing_snapshot_pin':
        report['baseline_snapshot']['evidence_sha256'] = None
    elif fault == 'backwards_snapshot_date':
        report['followup_snapshot']['declared_date'] = '2026-01-01'
    elif fault == 'same_snapshot_id':
        report['followup_snapshot']['snapshot_id'] = 'BEFORE'
    elif fault == 'wrong_task_evidence':
        report['comparisons'][0]['baseline_task_evidence_sha256'] = 'bad'
    else:
        report['comparisons'][0]['baseline']['state'] = 'report_unobserved'
    sources['a'] = resign(report)
    with pytest.raises(ValueError):
        project(value, sources)
