"""Strict byte coverage does not change declared adverse or qualification states."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_customer_pilot_joint_evidence as gate
from evals import task_context_pilot_delivery_advisory_customer_pilot_joint_economics as joint
from evals import task_context_pilot_delivery_advisory_customer_pilot_custody as custody
from evals import task_context_pilot_delivery_advisory_customer_pilot_cost_ledger as ledger
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_cost_ledger_operator as costop
from test_task_context_pilot_delivery_advisory_customer_pilot_joint_economics import inputs, p


def material(tmp_path, *, available=True):
    spec, observed, assessed, cost = inputs()
    args = (spec, p(spec), observed, p(observed), assessed, p(assessed), cost, p(cost))
    index = custody.template(*args[:6])
    ledger_index = {'format': costop.INDEX, 'frozen_specification_sha256': args[1],
                    'ledger_bytes_sha256': args[7], 'artifacts': [
                        custody.artifact(pin) for pin in ledger.source_pins(spec, args[1], cost, args[7])]}
    sizes, cost_sizes = {}, {}
    if available:
        for i, row in enumerate(index['artifacts']):
            row['path'] = str(tmp_path / ('obs-' + str(i)))
            sizes[row['evidence_bytes_sha256']] = 10
        for i, row in enumerate(ledger_index['artifacts']):
            row['path'] = str(tmp_path / ('cost-' + str(i)))
            cost_sizes[row['evidence_bytes_sha256']] = 10
    return args, index, sizes, ledger_index, cost_sizes


def run(args, index, sizes, ledger_index, cost_sizes):
    report = joint.project(*args, evidence_index=index, evidence_index_pin=p(index), verified_sizes=sizes)
    return gate.project(*args, report, report[joint.PIN], evidence_index=index,
                        evidence_index_pin=p(index), verified_sizes=sizes, ledger_index=ledger_index,
                        ledger_index_pin=p(ledger_index), verified_ledger_sizes=cost_sizes)


def test_all_declared_sources_available_strict_ratios(tmp_path):
    result = run(*material(tmp_path))
    assert result['all_declared_ledger_source_bytes_available_and_allocations_reconciled']
    assert all(arm['strict_full_population_evidence_and_reconciliation_gate_met'] for arm in result['arms'])
    assert all(arm['strict_declared_cost_per_joint_qualified_outcome_microunits'] == {'numerator': 60, 'denominator': 1}
               for arm in result['arms'])
    assert not result['source_system_truth_verified']
    assert not result['original_source_bytes_read_in_pure_projection']


def test_unavailable_bytes_preserve_declared_outcomes_but_block_ratios(tmp_path):
    result = run(*material(tmp_path, available=False))
    assert all(arm['joint_qualified_count'] == 2 for arm in result['arms'])
    assert all(arm['strict_declared_cost_per_joint_qualified_outcome_microunits'] is None for arm in result['arms'])
    assert not result['all_declared_ledger_source_bytes_available_and_allocations_reconciled']


def test_missing_single_ledger_source_blocks_study_ratio(tmp_path):
    args, index, sizes, costs, cost_sizes = material(tmp_path)
    row = costs['artifacts'][0]
    row['path'] = None
    cost_sizes.pop(row['evidence_bytes_sha256'])
    result = run(args, index, sizes, costs, cost_sizes)
    assert all(not arm['strict_full_population_evidence_and_reconciliation_gate_met'] for arm in result['arms'])


def test_missing_reported_safety_source_blocks_strict_ratio(tmp_path):
    args, index, sizes, costs, cost_sizes = material(tmp_path)
    pin = args[2]['occurrences'][0]['safety']['source_sha256']
    row = next(row for row in index['artifacts'] if row['evidence_bytes_sha256'] == pin)
    row['path'] = None
    sizes.pop(pin)
    result = run(args, index, sizes, costs, cost_sizes)
    assert all(arm['joint_qualified_count'] == 2 for arm in result['arms'])
    assert all(arm['strict_declared_cost_per_joint_qualified_outcome_microunits'] is None for arm in result['arms'])


def test_absent_indexes_not_inferred_complete():
    spec, observed, assessed, cost = inputs()
    args = (spec, p(spec), observed, p(observed), assessed, p(assessed), cost, p(cost))
    report = joint.project(*args)
    result = gate.project(*args, report, report[joint.PIN])
    assert not result['all_declared_ledger_source_bytes_available_and_allocations_reconciled']
    assert all(not arm['strict_full_population_evidence_and_reconciliation_gate_met'] for arm in result['arms'])


@pytest.mark.parametrize('which', ['pin', 'sizes', 'ledger_pin', 'ledger_sizes'])
def test_exact_joint_and_inventory_pins_required(tmp_path, which):
    args, index, sizes, costs, cost_sizes = material(tmp_path)
    report = joint.project(*args, evidence_index=index, evidence_index_pin=p(index), verified_sizes=sizes)
    if which == 'sizes':
        sizes.pop(next(iter(sizes)))
    if which == 'ledger_sizes':
        cost_sizes.pop(next(iter(cost_sizes)))
    with pytest.raises(ValueError):
        gate.project(*args, report, '0' * 64 if which == 'pin' else report[joint.PIN],
                     evidence_index=index, evidence_index_pin=p(index), verified_sizes=sizes,
                     ledger_index=costs, ledger_index_pin='0' * 64 if which == 'ledger_pin' else p(costs),
                     verified_ledger_sizes=cost_sizes)
