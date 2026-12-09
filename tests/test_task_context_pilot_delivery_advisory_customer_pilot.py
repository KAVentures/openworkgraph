"""Frozen customer-pilot measurements preserve missingness and claims."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_customer_pilot as pilot

p = pilot.digest


def material():
    spec = pilot.specification('customer-pilot', 'SEK', [
        pilot.case('case-a', 'invoicing', p('scope-a'), p('contract-a')),
        pilot.case('case-b', 'support', p('scope-b'), p('contract-b'))], [
        pilot.arm('native', 'native_ai', p('native')),
        pilot.arm('owg', 'native_ai_plus_owg', p('owg'))])
    rows = []
    for slot in pilot.slots(spec, p(spec)):
        rows.append(pilot.observation(slot['occurrence_id'], metrics=dict.fromkeys(pilot.METRICS),
                                      costs=dict.fromkeys(pilot.COSTS)))
    return spec, rows


def fill(row, amount, *, state='success'):
    row['metrics'] = {name: pilot.measurement(amount, 'human_declared', p(name)) for name in pilot.METRICS}
    row['costs_microunits'] = {name: pilot.measurement(amount, 'source_linked', p(name)) for name in pilot.COSTS}
    row['outcome'] = pilot.judgment(state, 'source_linked', p('outcome'))
    row['safety'] = pilot.judgment('no_critical_failure_observed', 'human_declared', p('safety'))
    row['implementation_artifact_sha256'] = p('artifact')


def report(spec, rows):
    value = pilot.observations(spec, p(spec), rows)
    return pilot.project(spec, p(spec), value, p(value))


def test_all_missing_is_not_zero_cost_or_failure():
    spec, rows = material()
    value = report(spec, rows)
    assert value['frozen_occurrence_count'] == 4
    for arm in value['arms']:
        assert arm['outcome_counts']['missing'] == 2
        assert arm['outcome_counts']['failure'] == 0
        assert arm['reported_success_fraction_lower'] == {'numerator': 0, 'denominator': 1}
        assert arm['reported_success_fraction_upper'] == {'numerator': 1, 'denominator': 1}
        assert arm['declared_total_cost_microunits']['observed_sum'] is None
        assert arm['reported_cost_per_success_microunits'] is None
    assert not value['source_system_outcomes_independently_verified']
    assert not value['roi_established']


def test_complete_measurements_keep_full_cost_and_paired_effort():
    spec, rows = material()
    for row, amount in zip(rows, (20, 10, 30, 15)):
        fill(row, amount)
    value = report(spec, rows)
    a, b = value['arms']
    assert a['declared_total_human_minutes']['full_population_sum'] == 200
    assert b['declared_total_human_minutes']['full_population_sum'] == 100
    assert a['declared_total_cost_microunits']['full_population_sum'] == 300
    assert b['reported_cost_per_success_microunits'] == {'numerator': 75, 'denominator': 1}
    pair = value['pairwise'][0]
    assert pair['paired_human_minutes_delta']['full_population_sum'] == -100
    assert pair['paired_cost_microunits_delta']['full_population_sum'] == -150
    assert pair['both_reported_outcomes_assessable_count'] == 2
    assert not pair['causal_effect_established']
    assert not a['actual_total_billing_verified']


def test_missing_single_cost_component_refuses_full_cost_per_success():
    spec, rows = material()
    for row in rows:
        fill(row, 10)
    rows[1]['costs_microunits']['tool_billed'] = None
    result = report(spec, rows)
    arm = result['arms'][1]
    assert arm['declared_total_cost_microunits']['observed_count'] == 1
    assert arm['declared_total_cost_microunits']['full_population_sum'] is None
    assert arm['reported_cost_per_success_microunits'] is None
    assert result['pairwise'][0]['paired_cost_microunits_delta']['missing_count'] == 1


def test_declared_zero_and_missing_are_distinct():
    spec, rows = material()
    fill(rows[0], 0)
    result = report(spec, rows)
    arm = result['arms'][0]
    assert arm['declared_total_cost_microunits']['observed_sum'] == 0
    assert arm['declared_total_cost_microunits']['full_population_sum'] is None
    assert arm['source_linked_success_count'] == 1
    assert not arm['source_system_outcomes_independently_verified']


def test_safety_and_failure_remain_separate_from_cost():
    spec, rows = material()
    fill(rows[0], 5, state='failure')
    rows[0]['safety'] = pilot.judgment('critical_failure_observed', 'source_linked', p('critical'))
    result = report(spec, rows)
    assert result['arms'][0]['safety_counts']['critical_failure_observed'] == 1
    assert result['arms'][0]['outcome_counts']['failure'] == 1
    assert result['arms'][0]['reported_success_fraction_upper'] == {'numerator': 1, 'denominator': 2}


@pytest.mark.parametrize('which', ['order', 'missing', 'extra', 'negative', 'bool', 'basis', 'pin',
                                   'safety', 'outcome', 'artifact', 'wrong_spec'])
def test_observation_contract_rejects_invalid_or_unrelated_rows(which):
    spec, rows = material()
    fill(rows[0], 10)
    if which == 'order': rows.reverse()
    elif which == 'missing': rows.pop()
    elif which == 'extra': rows[0]['execution_authorized'] = True
    elif which == 'negative': rows[0]['metrics'][pilot.METRICS[0]]['value'] = -1
    elif which == 'bool': rows[0]['metrics'][pilot.METRICS[0]]['value'] = True
    elif which == 'basis': rows[0]['metrics'][pilot.METRICS[0]]['basis'] = 'verified'
    elif which == 'pin': rows[0]['metrics'][pilot.METRICS[0]]['source_sha256'] = 'wrong'
    elif which == 'safety': rows[0]['safety']['state'] = 'success'
    elif which == 'outcome': rows[0]['outcome']['state'] = 'approved'
    elif which == 'artifact': rows[0]['implementation_artifact_sha256'] = 'bad'
    if which == 'wrong_spec':
        value = pilot.observations(spec, p(spec), rows)
        with pytest.raises(ValueError):
            pilot.project(spec, '0' * 64, value, p(value))
    else:
        with pytest.raises(ValueError):
            report(spec, rows)


@pytest.mark.parametrize('which', ['duplicate_case', 'duplicate_scope', 'mode', 'currency', 'duplicate_config'])
def test_frozen_population_validation(which):
    spec, _ = material()
    if which == 'duplicate_case': spec['cases'][1]['case_id'] = 'CASE-A'
    elif which == 'duplicate_scope': spec['cases'][1]['source_scope_sha256'] = spec['cases'][0]['source_scope_sha256']
    elif which == 'mode': spec['arms'][1]['mode'] = 'native_ai_plus_raw_evidence'
    elif which == 'currency': spec['currency'] = 'sek'
    elif which == 'duplicate_config': spec['arms'][1]['configuration_sha256'] = spec['arms'][0]['configuration_sha256']
    with pytest.raises(ValueError):
        pilot.validate(spec, p(spec))


def test_deterministic_and_nonmutating():
    spec, rows = material()
    fill(rows[0], 10)
    original = deepcopy((spec, rows))
    result = report(spec, rows)
    assert result == report(spec, rows)
    result['occurrences'][0]['metrics'].clear()
    assert (spec, rows) == original
