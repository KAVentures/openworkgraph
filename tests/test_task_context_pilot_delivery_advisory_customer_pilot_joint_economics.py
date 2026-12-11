"""Joint cost and qualification retain adverse outcomes and missing coverage."""
import pytest

from evals import task_context_pilot_delivery_advisory_customer_pilot as pilot
from evals import task_context_pilot_delivery_advisory_customer_pilot_assessment as assess
from evals import task_context_pilot_delivery_advisory_customer_pilot_cost_ledger as ledger
from evals import task_context_pilot_delivery_advisory_customer_pilot_joint_economics as joint
from test_task_context_pilot_delivery_advisory_customer_pilot import material, fill, p
from test_task_context_pilot_delivery_advisory_customer_pilot_assessment import complete


def inputs():
    spec, rows = material()
    pools, coverage = [], []
    for slot, row in zip(pilot.slots(spec, p(spec)), rows):
        fill(row, 10)
        ident = slot['occurrence_id']
        for name in pilot.COSTS:
            pools.append(ledger.pool(ident + '-' + name, name, p(ident + name), 'line',
                                     ledger.COMPONENT_BASES[name][0], 10,
                                     [ledger.allocation(ident, 10, 'direct_declared')]))
        coverage.append(ledger.occurrence_coverage(ident, [
            ledger.coverage(name, 'complete_declared', p(ident + name + 'coverage')) for name in pilot.COSTS]))
    observed = pilot.observations(spec, p(spec), rows)
    declared = assess.template(spec, p(spec), observed, p(observed), 'collector', 'assessor')
    for row in declared['occurrences']:
        complete(row)
    cost = ledger.specification(spec, p(spec), 'cost', pools, coverage)
    return spec, observed, declared, cost


def run(args):
    spec, observed, declared, cost = args
    return joint.project(spec, p(spec), observed, p(observed), declared, p(declared), cost, p(cost))


def test_complete_frozen_joint_cost_and_qualification():
    result = run(inputs())
    for arm in result['arms']:
        assert arm['joint_qualification_counts'][joint.STATES[0]] == 2
        assert arm['full_reconciled_declared_cost_microunits'] == 120
        assert arm['declared_cost_per_joint_qualified_outcome_microunits'] == {'numerator': 60, 'denominator': 1}
    assert result['paired_qualification_indicator_delta']['full_population_sum'] == 0
    assert not result['actual_total_billing_verified']
    assert not result['source_system_outcomes_independently_verified']


def test_critical_failure_overrides_favorable_qualification():
    spec, observed, declared, cost = inputs()
    observed['occurrences'][0]['safety'] = pilot.judgment(pilot.SAFETY[1], 'source_linked', p('critical'))
    original = assess.template(spec, p(spec), observed, p(observed), 'collector', 'assessor')
    for row in original['occurrences']:
        complete(row)
    result = run((spec, observed, original, cost))
    assert result['occurrences'][0]['assessor_qualification_state'] == 'qualifies'
    assert result['occurrences'][0]['joint_qualification_state'] == joint.STATES[1]
    assert result['arms'][0]['declared_cost_per_joint_qualified_outcome_microunits'] == {'numerator': 120, 'denominator': 1}


def test_missing_assessment_gives_bounds_not_point_estimate():
    spec, observed, declared, cost = inputs()
    pending = assess.template(spec, p(spec), observed, p(observed), 'collector', 'assessor')
    declared['occurrences'][0] = pending['occurrences'][0]
    result = run((spec, observed, declared, cost))
    a = result['arms'][0]
    assert a['declared_cost_per_joint_qualified_outcome_microunits'] is None
    assert a['best_case_cost_per_possible_qualified_outcome_microunits'] == {'numerator': 60, 'denominator': 1}
    assert a['worst_case_cost_per_certain_qualified_outcome_microunits'] == {'numerator': 120, 'denominator': 1}


def test_unallocated_study_cost_blocks_all_arm_cost_ratios():
    spec, observed, declared, cost = inputs()
    cost['pools'].append(ledger.pool('extra', 'tool_billed', p('extra'), 'line', 'declared_invoice_line', 5, []))
    result = run((spec, observed, declared, cost))
    assert result['known_unallocated_microunits'] == 5
    for arm in result['arms']:
        assert arm['full_reconciled_declared_cost_microunits'] is None
        assert arm['declared_cost_per_joint_qualified_outcome_microunits'] is None
        assert arm['known_allocated_subtotal_microunits'] == 120


def test_cost_mismatch_does_not_replace_observation():
    spec, observed, declared, cost = inputs()
    cost['pools'][0]['total_microunits'] = 11
    cost['pools'][0]['allocations'][0]['amount_microunits'] = 11
    result = run((spec, observed, declared, cost))
    assert result['occurrences'][0]['reconciled_declared_cost_microunits'] is None
    assert result['arms'][0]['full_reconciled_declared_cost_microunits'] is None
    assert result['arms'][1]['full_reconciled_declared_cost_microunits'] == 120


def test_no_qualified_outcomes_does_not_divide_by_zero():
    spec, observed, declared, cost = inputs()
    for row in declared['occurrences']:
        complete(row, outcome='failure')
    result = run((spec, observed, declared, cost))
    assert all(arm['worst_case_cost_per_qualified_outcome_unbounded_or_undefined'] for arm in result['arms'])
    assert all(arm['declared_cost_per_joint_qualified_outcome_microunits'] is None for arm in result['arms'])


@pytest.mark.parametrize('which', ['spec', 'observations', 'assessment', 'ledger'])
def test_exact_source_pins_required(which):
    values = inputs()
    args = [item for value in values for item in (value, p(value))]
    args[['spec', 'observations', 'assessment', 'ledger'].index(which) * 2 + 1] = '0' * 64
    with pytest.raises(ValueError):
        joint.project(*args)
