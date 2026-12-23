"""Existing frozen cohort arithmetic is reused, not promoted to business truth."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_customer_pilot as pilot
from evals import task_context_pilot_delivery_advisory_customer_pilot_outcome_bridge as bridge
from evals import task_context_pilot_delivery_advisory_investigation_cohort as cohort
from test_task_context_pilot_delivery_advisory_investigation_cohort import make_case, outcome
from test_task_context_pilot_delivery_advisory_customer_pilot import fill, p


def material():
    group = cohort.group('latency', 'latency', 'milliseconds', 'decrease', 2)
    cases = [make_case(name) for name in ('a', 'b', 'c', 'd')]
    cs = cohort.specification([group], cases)
    cp = p(cs)
    arms = [pilot.arm('native', 'native_ai', p('native')), pilot.arm('owg', 'native_ai_plus_owg', p('owg'))]
    contracts = [bridge.contract(name, p(name + 'scope'), cp,
                                 [bridge.binding(arm, original, group)
                                  for arm, original in zip(arms, cases[i*2:i*2+2])])
                 for i, name in enumerate(('first', 'second'))]
    spec = pilot.specification('pilot', 'SEK', [
        pilot.case(row['case_id'], 'invoices', row['source_scope_sha256'], p(row)) for row in contracts], arms)
    sp = p(spec)
    rows = [pilot.observation(slot['occurrence_id'], metrics=dict.fromkeys(pilot.METRICS),
                              costs=dict.fromkeys(pilot.COSTS)) for slot in pilot.slots(spec, sp)]
    fill(rows[0], 10)
    fill(rows[1], 10)
    observed = pilot.observations(spec, sp, rows)
    report = cohort.project(cs, cp, {'a': outcome(cases[0], group, 14, 8),
                                     'b': outcome(cases[1], group, 14, 13),
                                     'c': outcome(cases[2], group, 8, None)})
    index = bridge.index(spec, sp, cs, cp, contracts)
    return [spec, sp, observed, p(observed), cs, cp, report, report[cohort.PIN], index, p(index)]


def test_reuse_existing_arithmetic_and_keep_missing_cases():
    args = material()
    result = bridge.project(*args)
    assert result['frozen_occurrence_count'] == 4
    assert [row['matched_declared_criterion_state'] for row in result['occurrences']] == [
        'met', 'not_met', 'unresolved', 'unresolved']
    assert [row['reported_outcome_and_matched_criterion_comparison'] for row in result['occurrences']] == [
        'consistent', 'different', 'not_both_assessable', 'not_both_assessable']
    assert result['arms'][0]['matched_criterion_state_counts'] == {'met': 1, 'not_met': 0, 'unresolved': 1}
    assert result['arms'][1]['matched_criterion_met_upper_fraction'] == {'numerator': 1, 'denominator': 2}
    assert not result['business_outcome_verified']
    assert not result['original_cohort_sources_reproduced']


@pytest.mark.parametrize('which', ['pin', 'contract', 'case', 'scope', 'arm_order', 'reused_case',
                                   'criterion', 'cohort_pin', 'cohort_report', 'arithmetic'])
def test_exact_original_contract_and_cohort_arithmetic_required(which):
    args = material()
    index, report = args[8], args[6]
    if which == 'contract': index['case_contracts'].pop()
    elif which == 'case': index['case_contracts'][0]['case_id'] = 'another'
    elif which == 'scope': index['case_contracts'][0]['source_scope_sha256'] = '0' * 64
    elif which == 'arm_order': index['case_contracts'][0]['arm_bindings'].reverse()
    elif which == 'reused_case': index['case_contracts'][1]['arm_bindings'][0] = deepcopy(index['case_contracts'][0]['arm_bindings'][0])
    elif which == 'criterion': index['case_contracts'][0]['arm_bindings'][0]['cohort_case_sha256'] = '0' * 64
    elif which == 'cohort_pin': args[5] = '0' * 64
    elif which == 'cohort_report': args[7] = '0' * 64
    elif which == 'arithmetic':
        report['cases'][0]['directional_improvement'] = 999
        report[cohort.PIN] = p({key: value for key, value in report.items() if key != cohort.PIN})
        args[7] = report[cohort.PIN]
    args[9] = '0' * 64 if which == 'pin' else p(index)
    with pytest.raises(ValueError):
        bridge.project(*args)


def test_deterministic_without_mutating_sources():
    args = material()
    saved = deepcopy(args)
    value = bridge.project(*args)
    assert value == bridge.project(*args)
    value['occurrences'][0]['baseline'].clear()
    assert args == saved
