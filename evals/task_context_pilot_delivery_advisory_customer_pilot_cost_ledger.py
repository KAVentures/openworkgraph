"""Explicit source-line cost allocations for a frozen customer pilot.

Amounts are integer currency microunits. A declared invoice or seat source
is not authenticated billing. Each exact declared source line can enter the
ledger once. Known unallocated amounts and unknown pool totals are separate.
No missing cost, allocation, or coverage is inferred to be zero.
"""
from collections import Counter, defaultdict
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot as pilot
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-cost-ledger.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-cost-ledger-report.v1'
PIN = 'advisory_customer_pilot_cost_ledger_sha256'
MAX_BYTES = 4 * 1024 * 1024
MAX_POOLS = 1024
MAX_ALLOCATIONS = 8192
MAX_AMOUNT = 10 ** 12
BASES = ('declared_invoice_line', 'declared_seat_allocation', 'declared_labor_allocation',
         'declared_overhead_allocation', 'declared_estimate')
COVERAGE = ('complete_declared', 'incomplete_declared', 'unreviewed')
ALLOCATION = ('direct_declared', 'allocated_declared')
RECONCILIATION = ('matched', 'different', 'incomplete_ledger', 'missing_observation')
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest

COMPONENT_BASES = {
    'provider_billed': ('declared_invoice_line',),
    'allocated_seat': ('declared_seat_allocation',),
    'tool_billed': ('declared_invoice_line',),
    'owg_overhead': ('declared_overhead_allocation', 'declared_invoice_line', 'declared_estimate'),
    'human_labor': ('declared_labor_allocation', 'declared_estimate'),
    'other_declared': BASES,
}


def allocation(occurrence_id, amount_microunits, basis):
    matrix.label(occurrence_id)
    matrix.integer(amount_microunits, 1, MAX_AMOUNT)
    require(basis in ALLOCATION, 'Explicit declared allocation basis required')
    return {'occurrence_id': occurrence_id, 'amount_microunits': amount_microunits, 'basis': basis}


def pool(pool_id, component, source_bytes_sha256, source_line_id, basis, total_microunits, allocations):
    matrix.label(pool_id)
    matrix.label(source_line_id)
    pilot._pin(source_bytes_sha256)
    require(component in COMPONENT_BASES and basis in COMPONENT_BASES[component],
            'Cost component and declared source classification differ')
    if total_microunits is not None:
        matrix.integer(total_microunits, 0, MAX_AMOUNT)
    return {'pool_id': pool_id, 'component': component, 'source_bytes_sha256': source_bytes_sha256,
            'source_line_id': source_line_id, 'basis': basis, 'total_microunits': total_microunits,
            'allocations': deepcopy(list(allocations))}


def coverage(component, state, source_bytes_sha256=None):
    require(component in pilot.COSTS and state in COVERAGE, 'Explicit supported cost coverage state required')
    require((source_bytes_sha256 is None) == (state == 'unreviewed'),
            'Reviewed coverage requires explicit source evidence; unreviewed coverage cannot have it')
    if source_bytes_sha256 is not None:
        pilot._pin(source_bytes_sha256)
    return {'component': component, 'state': state, 'source_bytes_sha256': source_bytes_sha256}


def occurrence_coverage(occurrence_id, components):
    return {'occurrence_id': matrix.label(occurrence_id), 'components': deepcopy(list(components))}


def specification(spec, spec_pin, ledger_id, pools, coverage_rows):
    value = {'format': SPEC, 'frozen_specification_sha256': spec_pin,
             'ledger_id': matrix.label(ledger_id), 'currency': spec['currency'],
             'pools': deepcopy(list(pools)), 'coverage': deepcopy(list(coverage_rows))}
    validate(spec, spec_pin, value, digest(value))
    return value


def validate(spec, spec_pin, value, expected):
    slots = pilot.slots(spec, spec_pin)
    matrix.exact(value, ('format', 'frozen_specification_sha256', 'ledger_id', 'currency', 'pools', 'coverage'))
    require(value['format'] == SPEC and value['frozen_specification_sha256'] == spec_pin
            and value['currency'] == spec['currency'] and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= MAX_BYTES, 'Independent exact frozen cost ledger required')
    matrix.label(value['ledger_id'])
    known = {row['occurrence_id'] for row in slots}
    pools = value['pools']
    require(isinstance(pools, list) and len(pools) <= MAX_POOLS, 'Bounded explicit source pool population required')
    seen = set()
    pool_ids = set()
    allocation_count = 0
    for row in pools:
        matrix.exact(row, ('pool_id', 'component', 'source_bytes_sha256', 'source_line_id', 'basis',
                           'total_microunits', 'allocations'))
        pool(**row)
        pool_id = row['pool_id'].casefold()
        identity = (row['source_bytes_sha256'], row['source_line_id'].casefold())
        require(pool_id not in pool_ids and identity not in seen,
                'Duplicate cost pool or exact source-line identity')
        seen.add(identity)
        pool_ids.add(pool_id)
        allocations = row['allocations']
        require(isinstance(allocations, list), 'Explicit cost allocation list required')
        allocation_count += len(allocations)
        require(allocation_count <= MAX_ALLOCATIONS, 'Cost allocation population exceeds budget')
        ids = set()
        total = 0
        for item in allocations:
            matrix.exact(item, ('occurrence_id', 'amount_microunits', 'basis'))
            allocation(**item)
            ident = item['occurrence_id']
            require(ident in known and ident not in ids, 'Unknown or duplicate occurrence allocation within source pool')
            ids.add(ident)
            total += item['amount_microunits']
        amount = row['total_microunits']
        require((amount is not None and total <= amount) or (amount is None and not allocations),
                'Unknown source pool cannot be allocated; known pool cannot be overallocated')
        if any(item['basis'] == ALLOCATION[0] for item in allocations):
            require(len(allocations) == 1 and total == amount,
                    'A direct source-line allocation must bind the entire known line to one occurrence')
    coverage_rows = value['coverage']
    require(isinstance(coverage_rows, list) and len(coverage_rows) == len(slots),
            'Every frozen occurrence requires explicit cost coverage')
    for slot, row in zip(slots, coverage_rows):
        matrix.exact(row, ('occurrence_id', 'components'))
        require(row['occurrence_id'] == slot['occurrence_id'], 'Frozen cost coverage occurrence differs')
        components = row['components']
        require(isinstance(components, list) and len(components) == len(pilot.COSTS),
                'Every frozen occurrence requires all explicit component coverage states')
        for name, item in zip(pilot.COSTS, components):
            matrix.exact(item, ('component', 'state', 'source_bytes_sha256'))
            require(item['component'] == name, 'Frozen cost component order differs')
            coverage(**item)
    return value


def template(spec, spec_pin, ledger_id):
    return specification(spec, spec_pin, ledger_id, [], [
        occurrence_coverage(slot['occurrence_id'], [coverage(name, 'unreviewed') for name in pilot.COSTS])
        for slot in pilot.slots(spec, spec_pin)])


def source_pins(spec, spec_pin, value, expected):
    validate(spec, spec_pin, value, expected)
    return sorted({row['source_bytes_sha256'] for row in value['pools']} |
                  {item['source_bytes_sha256'] for row in value['coverage'] for item in row['components']
                   if item['source_bytes_sha256'] is not None})


def _pool_rows(value):
    rows = []
    allocated = defaultdict(int)
    allocated_sources = defaultdict(list)
    for row in value['pools']:
        total = row['total_microunits']
        assigned = sum(item['amount_microunits'] for item in row['allocations'])
        for item in row['allocations']:
            key = (item['occurrence_id'], row['component'])
            allocated[key] += item['amount_microunits']
            allocated_sources[key].append(row['pool_id'])
        rows.append({**deepcopy(row), 'allocated_microunits': assigned,
                     'unallocated_microunits': total - assigned if total is not None else None,
                     'source_total_known': total is not None})
    return rows, allocated, allocated_sources


def _pool_summary(rows):
    known = [row for row in rows if row['source_total_known']]
    allocated = sum(row['allocated_microunits'] for row in rows)
    known_total = sum(row['total_microunits'] for row in known) if known else None
    remainder = sum(row['unallocated_microunits'] for row in known) if known else None
    require(known_total is None or known_total == allocated + remainder, 'Source line allocation totals do not reconcile')
    return {'declared_pool_count': len(rows), 'known_total_pool_count': len(known),
            'unknown_total_pool_count': len(rows) - len(known),
            'known_declared_source_total_microunits': known_total,
            'known_allocated_microunits': allocated, 'known_unallocated_microunits': remainder,
            'all_declared_pool_totals_known': len(rows) == len(known),
            'all_known_source_amounts_allocated': remainder == 0 if known else None,
            'complete_actual_cost_inventory_verified': False}


def _reconcile(observed, known, state):
    if state != COVERAGE[0]:
        return RECONCILIATION[2]
    if observed is None:
        return RECONCILIATION[3]
    return RECONCILIATION[0] if observed == known else RECONCILIATION[1]


def project(spec, spec_pin, observations, observations_pin, value, expected):
    pilot.validate_observations(spec, spec_pin, observations, observations_pin)
    validate(spec, spec_pin, value, expected)
    pools, allocated, sources = _pool_rows(value)
    rows = []
    for slot, original, declared in zip(pilot.slots(spec, spec_pin), observations['occurrences'], value['coverage']):
        ident = slot['occurrence_id']
        components = []
        for item in declared['components']:
            name = item['component']
            observed = original['costs_microunits'][name]
            amount = observed['value'] if observed is not None else None
            known = allocated[ident, name]
            state = _reconcile(amount, known, item['state'])
            components.append({**deepcopy(item), 'allocated_pool_ids': sources[ident, name],
                               'known_allocated_microunits': known,
                               'declared_complete_allocation_microunits': known if item['state'] == COVERAGE[0] else None,
                               'observed_declared_cost_microunits': amount,
                               'observed_cost_source_bytes_sha256': observed['source_sha256'] if observed else None,
                               'known_allocated_exceeds_declared_observation': known > amount if amount is not None else None,
                               'reconciliation_state': state,
                               'complete_allocation_minus_observation_microunits': known - amount
                                   if item['state'] == COVERAGE[0] and amount is not None else None})
        complete = all(item['state'] == COVERAGE[0] for item in components)
        reconciled = all(item['reconciliation_state'] == RECONCILIATION[0] for item in components)
        rows.append({**slot, 'components': components,
                     'known_allocated_microunits': sum(item['known_allocated_microunits'] for item in components),
                     'declared_complete_allocation_microunits': sum(
                         item['known_allocated_microunits'] for item in components) if complete else None,
                     'observed_declared_cost_microunits': pilot._cost_total(original),
                     'all_component_coverage_declared_complete': complete,
                     'all_declared_observation_components_reconciled': reconciled})
    summary = _pool_summary(pools)
    require(sum(row['known_allocated_microunits'] for row in rows) == summary['known_allocated_microunits'],
            'Source pool and occurrence allocation totals do not reconcile')
    complete = summary['all_declared_pool_totals_known'] and summary['known_unallocated_microunits'] in (None, 0)
    arms = []
    for arm in spec['arms']:
        chosen = [row for row in rows if row['arm_id'] == arm['arm_id']]
        values = [item for row in chosen for item in row['components']]
        counts = Counter(item['reconciliation_state'] for item in values)
        # Study-wide unallocated or unknown costs cannot be assigned to an
        # arm by guessing. Retain the arm's descriptive allocated subtotal.
        eligible = complete and all(row['all_declared_observation_components_reconciled'] for row in chosen)
        arms.append({'arm_id': arm['arm_id'], 'frozen_occurrence_count': len(chosen),
                     'known_allocated_subtotal_microunits': sum(row['known_allocated_microunits'] for row in chosen),
                     'complete_coverage_occurrence_count': sum(row['all_component_coverage_declared_complete'] for row in chosen),
                     'reconciled_occurrence_count': sum(row['all_declared_observation_components_reconciled'] for row in chosen),
                     'component_reconciliation_counts': {state: counts[state] for state in RECONCILIATION},
                     'fully_reconciled_declared_allocation_microunits': sum(
                         row['known_allocated_microunits'] for row in chosen) if eligible else None,
                     'actual_arm_cost_verified': False})
    result = {'format': FORMAT, 'frozen_specification_sha256': spec_pin,
              'observations_bytes_sha256': observations_pin, 'ledger_bytes_sha256': expected,
              'ledger_id': value['ledger_id'], 'currency': spec['currency'],
              'frozen_occurrence_count': len(rows), 'pool_summary': summary,
              'components': [{'component': name, **_pool_summary([row for row in pools if row['component'] == name])}
                             for name in pilot.COSTS],
              'pools': pools, 'occurrences': rows, 'arms': arms,
              'all_declared_source_pools_reconciled': complete,
              'all_frozen_occurrence_components_reconciled': all(
                  row['all_declared_observation_components_reconciled'] for row in rows),
              'source_line_identity_deduplicated_within_declared_ledger': True,
              'invoice_authenticity_verified': False, 'overlapping_underlying_charges_excluded': False,
              'complete_actual_cost_inventory_verified': False, 'actual_total_billing_verified': False,
              'roi_established': False, 'deployment_approved': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Customer cost ledger report exceeds private byte budget')
    return result
