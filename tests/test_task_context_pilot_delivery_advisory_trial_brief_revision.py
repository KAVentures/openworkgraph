"""Retained comparisons refuse changed criteria, tariffs or population."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_trial_brief as brief
from evals import task_context_pilot_delivery_advisory_trial_brief_revision as revision
from evals import task_context_pilot_delivery_advisory_trial_policy as policy
from evals import task_context_pilot_delivery_advisory_trial_resolution as resolve
from test_task_context_pilot_delivery_advisory_trial_brief import material, p
from test_task_context_pilot_delivery_advisory_trial_policy import inputs, review


def values():
    args = material()
    previous = brief.project(*args)
    values = inputs()
    declared = resolve.template(values[4], values[5], 'resolver')['declaration']
    for row in declared['slots']:
        row.update(state='resolved', declared_resolution_date='2027-01-08',
                   declared_judgment=review.DIMENSIONS[row['dimension']][0], private_reason='Local inspection')
    values[6:8] = [declared, p(declared)]
    updated = policy.project(*values)
    current = brief.project(args[0], args[1], updated, updated[policy.PIN], *args[4:])
    return previous, current


def run(previous, current):
    return revision.project(previous, previous[brief.PIN], current, current[brief.PIN])


def test_same_exact_snapshot_is_zero_change_not_proof_of_stability():
    previous, _ = values()
    result = run(previous, previous)
    assert result['same_exact_brief']
    assert result['criterion_state_change_count'] == 0
    assert result['original_adverse_criterion_count_decreased'] == 0
    assert all(arm['observed_scenario_subtotal_delta'] == {'numerator': 0, 'denominator': 1}
               for arm in result['arms'])
    assert all(arm['both_complete_scenario_total_delta'] is None for arm in result['arms'])
    assert not result['chronology_independently_verified']
    assert not result['semantic_improvement_established']


def test_explicit_resolution_does_not_remove_original_adverse_findings():
    previous, current = values()
    result = run(previous, current)
    assert not result['same_exact_brief']
    assert result['original_adverse_criterion_count_decreased'] == 0
    for arm in result['arms']:
        for row in arm['criteria']:
            if row['criterion'].endswith('_original_adverse_declaration'):
                assert row['known_numerator_delta'] == 0
            assert row['frozen_denominator'] > 0
    assert not result['retained_attempt_sources_reproduced_in_this_operation']
    assert not result['deployment_approved']


@pytest.mark.parametrize('which', ['criteria', 'tariff', 'specification', 'currency', 'count',
                                   'threshold', 'model', 'cost_coverage', 'authority', 'pin'])
def test_incomparable_or_invalid_snapshot_refused(which):
    previous, current = values()
    first = current['arms'][0]
    if which == 'criteria': current['criteria_specification_bytes_sha256'] = '0' * 64
    elif which == 'tariff': current['tariff_roster_bytes_sha256'] = '0' * 64
    elif which == 'specification': current['frozen_specification_sha256'] = '0' * 64
    elif which == 'currency': current['currency'] = 'EUR'
    elif which == 'count': current['frozen_trial_count'] += 1
    elif which == 'model': first['model'] = 'different-model'
    elif which == 'cost_coverage': first['cost_scenario']['unmeasured_trial_count'] += 1
    elif which == 'authority': current['deployment_approved'] = True
    elif which == 'threshold':
        row = first['criteria'][0]
        first['criteria'][0] = policy._bound(row['criterion'], row['frozen_denominator'], row['known_numerator'],
                                           row['unknown_numerator_contribution_count'], row['direction'], 0)
    first['arm_review_row_sha256'] = p({key: value for key, value in first.items() if key != 'arm_review_row_sha256'})
    current[brief.PIN] = p({key: value for key, value in current.items() if key != brief.PIN})
    if which == 'pin':
        current[brief.PIN] = '0' * 64
    with pytest.raises(ValueError):
        run(previous, current)


def test_no_mutation_and_deterministic_output():
    previous, current = values()
    saved = deepcopy((previous, current))
    result = run(previous, current)
    assert result == run(previous, current)
    result['arms'][0]['criteria'].clear()
    assert (previous, current) == saved
