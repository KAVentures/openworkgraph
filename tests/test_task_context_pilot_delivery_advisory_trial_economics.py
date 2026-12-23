"""Exact frozen economics scenarios preserve missing usage and duplicate receipts."""
from copy import deepcopy
from fractions import Fraction

import pytest

from evals import task_context_pilot_delivery_advisory_trial_economics as economics
from evals import task_context_pilot_delivery_advisory_trial_matrix as matrix
from evals import task_context_pilot_delivery_advisory_review_client_metrics as metrics
from test_task_context_pilot_delivery_advisory_trial_matrix import material, p, observed


def inputs():
    spec, observations = material()
    report = matrix.project(spec, p(spec), observations)
    tariffs = []
    for i, arm in enumerate(spec['arms'], 1):
        price = metrics.tariff(arm['endpoint'], arm['model'], 'USD', '2027-01-08', i * 1000000, 0)
        tariffs.append(economics.arm_tariff(arm['arm_id'], price, p(price)))
    value = economics.specification(spec, p(spec), 'scenario', tariffs)
    return [spec, p(spec), report, report[matrix.PIN], value, p(value)]


def fraction(n, d):
    value = Fraction(n, d)
    return {'numerator': value.numerator, 'denominator': value.denominator}


def test_exact_cost_and_full_frozen_coverage():
    result = economics.project(*inputs())
    assert result['overall']['frozen_trial_count'] == 8
    assert result['overall']['frozen_task_occurrence_count'] == 16
    assert result['overall']['computed_scenario_trial_count'] == 4
    assert result['overall']['unmeasured_trial_count'] == 4
    assert result['overall']['observed_occurrence_cost_statistics']['sum'] == fraction(1200, 1000000)
    assert result['overall']['observed_subtotal_per_measured_task_occurrence'] == fraction(1200, 8000000)
    assert result['overall']['observed_subtotal_divided_by_all_frozen_task_occurrences'] == fraction(1200, 16000000)
    assert result['overall']['all_frozen_trial_scenario_cost'] is None
    assert not result['actual_billed_cost_verified'] and not result['roi_established']
    assert result['trials'][1]['state'] == economics.STATES[1]
    assert result['trials'][1]['scenario_currency_units'] is None


def test_paired_comparable_costs_keep_missing_pairs():
    result = economics.project(*inputs())
    pair = result['pairwise'][0]
    assert pair['frozen_case_replicate_count'] == 4
    assert pair['paired_scenario_coverage_counts'] == {'both_measured': 2, 'left_only_measured': 0,
                                                       'right_only_measured': 0, 'neither_measured': 2}
    assert pair['right_minus_left_scenario_cost_for_both_measured']['mean'] == fraction(300, 1000000)
    assert [row['right_minus_left_currency_units'] for row in pair['pairs']] == [
        fraction(200, 1000000), None, None, fraction(400, 1000000)]


def test_missing_usage_is_not_zero_even_with_zero_tariff():
    args = inputs()
    value = args[-2]
    for row in value['arm_tariffs']:
        row['tariff']['input_microunits_per_million_tokens'] = 0
        row['tariff_bytes_sha256'] = p(row['tariff'])
    args[-1] = p(value)
    result = economics.project(*args)
    assert result['overall']['observed_occurrence_cost_statistics']['sum'] == fraction(0, 1)
    assert result['overall']['all_frozen_trial_scenario_cost'] is None
    assert result['trials'][1]['scenario_currency_units'] is None


def test_all_missing_is_not_a_zero_cost_scenario():
    args = inputs()
    report = matrix.project(args[0], args[1], [
        observed(slot, matrix.STATES[0]) for slot in matrix.trials(args[0], args[1])])
    args[2:4] = [report, report[matrix.PIN]]
    result = economics.project(*args)
    assert result['overall']['computed_scenario_trial_count'] == 0
    assert result['overall']['observed_occurrence_cost_statistics']['sum'] is None
    assert result['overall']['distinct_result_tariff_scenario_subtotal'] is None
    assert result['overall']['observed_subtotal_per_measured_task_occurrence'] is None


def test_duplicate_result_cost_is_distinct_from_occurrence_subtotal():
    args = inputs()
    spec, observations = material()
    observations[1] = {**deepcopy(observations[0]), 'trial_id': observations[1]['trial_id'],
                       'inspection_sha256': p('separate inspection')}
    report = matrix.project(spec, p(spec), observations)
    args[2:4] = [report, report[matrix.PIN]]
    result = economics.project(*args)
    overall = result['overall']
    assert overall['computed_scenario_trial_count'] == 5
    assert overall['distinct_measured_result_tariff_binding_count'] == 4
    assert overall['repeated_measured_result_tariff_occurrence_count'] == 1
    assert overall['observed_occurrence_cost_statistics']['sum'] == fraction(1300, 1000000)
    assert overall['distinct_result_tariff_scenario_subtotal'] == fraction(1200, 1000000)


def test_all_complete_has_exact_scenario_total_not_actual_bill():
    args = inputs()
    report = matrix.project(args[0], args[1], [
        observed(slot, matrix.STATES[-1], 100, 100) for slot in matrix.trials(args[0], args[1])])
    args[2:4] = [report, report[matrix.PIN]]
    result = economics.project(*args)
    assert result['overall']['all_frozen_trial_scenario_costs_known']
    assert result['overall']['all_frozen_trial_scenario_cost'] == fraction(1200, 1000000)
    assert not result['actual_billed_cost_verified']


@pytest.mark.parametrize('which', ['pin', 'spec', 'order', 'missing', 'extra', 'tariff_pin', 'endpoint',
                                   'model', 'currency', 'negative', 'bool', 'date', 'report'])
def test_invalid_or_unrelated_tariff_roster_refused(which):
    args = inputs()
    value = args[-2]
    first = value['arm_tariffs'][0]
    tariff = first['tariff']
    if which == 'spec': value['frozen_specification_sha256'] = '0' * 64
    elif which == 'order': value['arm_tariffs'].reverse()
    elif which == 'missing': value['arm_tariffs'].pop()
    elif which == 'extra': first['actual_billed_cost_verified'] = True
    elif which == 'endpoint': tariff['endpoint'] = 'https://other.example.com/v1/chat/completions'
    elif which == 'model': tariff['model'] = 'other-model'
    elif which == 'currency': tariff['currency'] = 'EUR'
    elif which == 'negative': tariff['input_microunits_per_million_tokens'] = -1
    elif which == 'bool': tariff['output_microunits_per_million_tokens'] = True
    elif which == 'date': tariff['declared_rate_date'] = '2027-02-30'
    elif which == 'report': args[3] = '0' * 64
    first['tariff_bytes_sha256'] = '0' * 64 if which == 'tariff_pin' else p(tariff)
    args[-1] = '0' * 64 if which == 'pin' else p(value)
    with pytest.raises(ValueError):
        economics.project(*args)


def test_projection_does_not_mutate_exact_sources():
    args = inputs()
    original = deepcopy(args)
    result = economics.project(*args)
    assert result == economics.project(*args)
    result['trials'][0]['provider_declared_usage'].clear()
    assert args == original
