"""Matched investigation outcome protocol binds exact baseline and follow-up history."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_plan as planning
from evals import task_context_pilot_delivery_advisory_investigation_history as history
from evals import task_context_pilot_delivery_advisory_investigation_outcome as outcome
from test_task_context_pilot_delivery_advisory_investigation_plan import reviewed
from test_task_context_pilot_delivery_advisory_investigation_evidence import planned
from test_task_context_pilot_delivery_advisory_investigation_history import sequence, run


@pytest.fixture
def histories(planned, sequence):
    baseline = run(planned, sequence[:3])
    extended = run(planned, sequence)
    return baseline, extended


def protocol(histories, *, minimum=1, number=5, name='s5'):
    before, after = histories
    return outcome.protocol(before, before[history.PIN], [
        outcome.selector('first', 'c1', 'decrease', minimum),
        outcome.selector('second', 'c1', 'decrease', minimum),
    ], name, followup_snapshot_number=number)


def compare(histories, value=None):
    baseline, extended = histories
    value = value or protocol(histories)
    return outcome.compare(baseline, baseline[history.PIN], extended, extended[history.PIN],
                           value, outcome.digest(value))


def test_exact_matched_population_distinguishes_criterion_from_dependency(histories):
    result = compare(histories)
    first, second = result['comparisons']
    assert first['baseline']['value'] == 1
    assert first['followup']['value'] == 0
    assert first['directional_improvement'] == 1
    assert first['disposition'] == 'declared_change_criterion_met'
    assert second['baseline']['value'] == second['followup']['value'] == 0
    assert second['same_observation_artifact_bytes']
    assert second['disposition'] == 'minimum_change_not_met'
    assert result['selected_criterion_count'] == result['comparable_criterion_count'] == 2
    assert result['same_observation_artifact_pair_count'] == 1
    assert result['all_selected_pairs_comparable']
    assert not result['all_selected_declared_change_criteria_met']
    assert not result['causal_effect_established']
    assert not result['business_outcome_verified']
    assert not result['roi_established']
    assert not result['protocol_creation_time_independently_verified']
    assert not result['execution_authorized']


def test_zero_minimum_accepts_explicit_nonregression(histories):
    result = compare(histories, protocol(histories, minimum=0))
    assert result['all_selected_declared_change_criteria_met']
    assert result['same_observation_artifact_pair_count'] == 1
    assert not result['business_outcome_verified']


@pytest.mark.parametrize('number,name,state', [(4, 's4', 'report_unobserved'),
                                               (6, 's6', 'observation_missing')])
def test_unobserved_and_explicit_missing_followup_are_distinct(histories, number, name, state):
    result = compare(histories, protocol(histories, number=number, name=name))
    assert result['noncomparable_criterion_count'] == 2
    assert result['comparable_criterion_count'] == 0
    assert result['followup_endpoint_state_counts'][state] == 2
    assert not result['all_selected_pairs_comparable']
    assert all(row['followup_minus_baseline'] is None for row in result['comparisons'])


def test_missing_baseline_is_not_imputed(planned, sequence):
    before = run(planned, sequence[:1] + [sequence[3]])
    after = run(planned, sequence[:1] + sequence[3:])
    value = outcome.protocol(before, before[history.PIN], [
        outcome.selector('first', 'c1', 'decrease', 0),
    ], 's5')
    result = compare((before, after), value)
    assert result['baseline_endpoint_state_counts']['report_unobserved'] == 1
    assert result['comparisons'][0]['followup']['value'] == 0
    assert result['comparisons'][0]['directional_improvement'] is None


def test_repeated_baseline_bytes_are_not_independent_followup(histories):
    result = compare(histories, protocol(histories, number=7, name='s7'))
    assert result['same_observation_artifact_pair_count'] == 1
    assert not result['causal_effect_established']


@pytest.mark.parametrize('fault', ['wrong_baseline', 'wrong_task', 'wrong_criterion',
                                  'wrong_definition', 'wrong_proposal', 'duplicate',
                                  'wrong_snapshot_pin', 'extra_field', 'unknown_direction'])
def test_resigned_invalid_protocol_refused(histories, fault):
    value = protocol(histories)
    row = value['selected_criteria'][0]
    if fault == 'wrong_baseline':
        value['baseline_history_sha256'] = '0' * 64
    elif fault == 'wrong_task':
        row['task_sha256'] = '0' * 64
    elif fault == 'wrong_criterion':
        row['criterion_id'] = 'missing'
    elif fault == 'wrong_definition':
        row['original_criterion']['threshold'] = 1
    elif fault == 'wrong_proposal':
        row['original_proposal_numbers'] = [2]
    elif fault == 'duplicate':
        value['selected_criteria'].append(deepcopy(row))
    elif fault == 'wrong_snapshot_pin':
        value['baseline_snapshot_sha256'] = '0' * 64
    elif fault == 'extra_field':
        row['approved'] = True
    else:
        row['direction'] = 'execute'
    with pytest.raises(ValueError):
        compare(histories, value)


def test_followup_must_match_declared_id_and_ordinal(histories):
    with pytest.raises(ValueError):
        compare(histories, protocol(histories, number=5, name='another'))
    with pytest.raises(ValueError):
        compare(histories, protocol(histories, number=12, name='future'))
    with pytest.raises(ValueError):
        protocol(histories, number=3, name='s5')
    with pytest.raises(ValueError):
        protocol(histories, number=5, name='s2')


def test_changed_baseline_history_cannot_be_substituted(histories):
    before, after = deepcopy(histories)
    value = protocol(histories)
    after['snapshots'][0]['snapshot_id'] = 'renamed'
    after[history.PIN] = history.digest({k: v for k, v in after.items() if k != history.PIN})
    with pytest.raises(ValueError):
        compare((before, after), value)


def test_new_report_without_exact_prefix_refused(planned, sequence, histories):
    changed = run(planned, sequence[1:])
    with pytest.raises(ValueError):
        compare((histories[0], changed), protocol(histories))


def test_criteria_selection_requires_original_task_criterion(histories):
    before, _ = histories
    for selection in ([], [outcome.selector('unknown', 'c1', 'decrease', 0)],
                      [outcome.selector('first', 'unknown', 'decrease', 0)]):
        with pytest.raises(ValueError):
            outcome.protocol(before, before[history.PIN], selection, 's5')


def test_exact_digest_and_no_input_mutation(histories):
    value = protocol(histories)
    saved = deepcopy((histories, value))
    first = compare(histories, value)
    assert first == compare(histories, value)
    assert (histories, value) == saved
    assert first[outcome.PIN] == outcome.digest({k: v for k, v in first.items() if k != outcome.PIN})
