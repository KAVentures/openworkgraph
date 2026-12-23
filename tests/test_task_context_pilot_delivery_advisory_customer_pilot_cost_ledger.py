"""Declared cost lines reconcile without inventing allocation coverage."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_customer_pilot as pilot
from evals import task_context_pilot_delivery_advisory_customer_pilot_cost_ledger as ledger
from test_task_context_pilot_delivery_advisory_customer_pilot import material, fill, p


def inputs():
    spec, rows = material()
    fill(rows[0], 10)
    observed = pilot.observations(spec, p(spec), rows)
    value = ledger.template(spec, p(spec), 'cost-ledger')
    return spec, p(spec), observed, p(observed), value


def run(args):
    return ledger.project(*args, p(args[-1]))


def test_empty_ledger_never_imputes_zero_observed_cost():
    result = run(inputs())
    assert result['pool_summary']['known_declared_source_total_microunits'] is None
    assert result['pool_summary']['known_unallocated_microunits'] is None
    assert result['occurrences'][0]['declared_complete_allocation_microunits'] is None
    assert result['arms'][0]['fully_reconciled_declared_allocation_microunits'] is None
    assert not result['actual_total_billing_verified']


def test_shared_invoice_line_has_exact_allocated_and_unallocated_amounts():
    args = inputs()
    value = args[-1]
    value['pools'] = [ledger.pool('invoice-a', 'provider_billed', p('invoice'), 'line-1',
                                  'declared_invoice_line', 50, [
        ledger.allocation('c0001', 10, 'allocated_declared'),
        ledger.allocation('c0002', 20, 'allocated_declared')])]
    value['coverage'][0]['components'][0] = ledger.coverage('provider_billed', 'complete_declared', p('coverage'))
    result = run(args)
    assert result['pool_summary']['known_declared_source_total_microunits'] == 50
    assert result['pool_summary']['known_allocated_microunits'] == 30
    assert result['pool_summary']['known_unallocated_microunits'] == 20
    assert result['occurrences'][0]['components'][0]['reconciliation_state'] == 'matched'
    assert result['occurrences'][1]['components'][0]['reconciliation_state'] == 'incomplete_ledger'
    assert not result['all_declared_source_pools_reconciled']


def test_unknown_source_pool_blocks_complete_study_cost():
    args = inputs()
    args[-1]['pools'] = [ledger.pool('unknown', 'tool_billed', p('unknown'), 'line-1',
                                   'declared_invoice_line', None, [])]
    result = run(args)
    assert result['pool_summary']['unknown_total_pool_count'] == 1
    assert result['pool_summary']['known_declared_source_total_microunits'] is None
    assert not result['all_declared_source_pools_reconciled']


def test_explicit_coverage_zero_is_distinct_from_unreviewed():
    args = inputs()
    value = args[-1]
    value['coverage'][0]['components'][0] = ledger.coverage('provider_billed', 'complete_declared', p('zero'))
    result = run(args)
    row = result['occurrences'][0]['components'][0]
    assert row['declared_complete_allocation_microunits'] == 0
    assert row['reconciliation_state'] == 'different'
    assert row['complete_allocation_minus_observation_microunits'] == -10
    assert result['occurrences'][1]['components'][0]['declared_complete_allocation_microunits'] is None


def test_complete_disjoint_declared_pools_reconcile_full_population():
    spec, rows = material()
    for row in rows:
        fill(row, 10)
    observed = pilot.observations(spec, p(spec), rows)
    pools = []
    coverage = []
    for slot in pilot.slots(spec, p(spec)):
        ident = slot['occurrence_id']
        for name in pilot.COSTS:
            pools.append(ledger.pool(ident + '-' + name, name, p(ident + name), 'line-1',
                                     ledger.COMPONENT_BASES[name][0], 10, [
                ledger.allocation(ident, 10, 'direct_declared')]))
        coverage.append(ledger.occurrence_coverage(ident, [
            ledger.coverage(name, 'complete_declared', p(ident + name + 'coverage')) for name in pilot.COSTS]))
    value = ledger.specification(spec, p(spec), 'complete', pools, coverage)
    result = ledger.project(spec, p(spec), observed, p(observed), value, p(value))
    assert result['pool_summary']['known_declared_source_total_microunits'] == 240
    assert result['pool_summary']['known_unallocated_microunits'] == 0
    assert result['all_declared_source_pools_reconciled']
    assert result['all_frozen_occurrence_components_reconciled']
    assert all(arm['fully_reconciled_declared_allocation_microunits'] == 120 for arm in result['arms'])
    assert not result['complete_actual_cost_inventory_verified']
    assert not result['overlapping_underlying_charges_excluded']


@pytest.mark.parametrize('which', ['pin', 'currency', 'duplicate_pool', 'duplicate_source_line', 'overallocated',
                                   'unknown_allocated', 'duplicate_occurrence', 'unknown_occurrence',
                                   'partial_direct', 'wrong_classification', 'coverage_order', 'coverage_pin',
                                   'missing_coverage', 'negative', 'bool', 'extra'])
def test_invalid_or_double_counted_declared_cost_sources_refused(which):
    args = inputs()
    value = args[-1]
    row = ledger.pool('pool', 'provider_billed', p('invoice'), 'line-1', 'declared_invoice_line', 20, [
        ledger.allocation('c0001', 10, 'allocated_declared')])
    value['pools'] = [row]
    if which == 'currency': value['currency'] = 'USD'
    elif which == 'duplicate_pool':
        value['pools'].append({**deepcopy(row), 'source_line_id': 'line-2'})
    elif which == 'duplicate_source_line':
        value['pools'].append({**deepcopy(row), 'pool_id': 'another', 'component': 'tool_billed'})
    elif which == 'overallocated': row['allocations'][0]['amount_microunits'] = 21
    elif which == 'unknown_allocated': row['total_microunits'] = None
    elif which == 'duplicate_occurrence': row['allocations'].append(deepcopy(row['allocations'][0]))
    elif which == 'unknown_occurrence': row['allocations'][0]['occurrence_id'] = 'unknown'
    elif which == 'partial_direct': row['allocations'][0]['basis'] = 'direct_declared'
    elif which == 'wrong_classification': row['basis'] = 'declared_seat_allocation'
    elif which == 'coverage_order': value['coverage'][0]['components'].reverse()
    elif which == 'coverage_pin': value['coverage'][0]['components'][0]['state'] = 'complete_declared'
    elif which == 'missing_coverage': value['coverage'].pop()
    elif which == 'negative': row['total_microunits'] = -1
    elif which == 'bool': row['total_microunits'] = True
    elif which == 'extra': value['deployment_approved'] = True
    with pytest.raises(ValueError):
        ledger.project(*args, '0' * 64 if which == 'pin' else p(value))


def test_deterministic_without_mutating_sources():
    args = inputs()
    saved = deepcopy(args)
    value = run(args)
    assert value == run(args)
    value['occurrences'][0]['components'].clear()
    assert args == saved
