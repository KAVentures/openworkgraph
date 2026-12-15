"""Byte-coverage conditions for declared joint customer-pilot economics.

This is a deterministic evidence-retention gate, not a source-authenticity
or correctness gate. A missing original source, incomplete ledger or
unresolved judgment blocks the strict full-population ratio. Declared
adverse claims remain visible regardless of evidence availability.
"""
from collections import Counter

from . import task_context_pilot_delivery_advisory_customer_pilot as pilot
from . import task_context_pilot_delivery_advisory_customer_pilot_assessment as assess
from . import task_context_pilot_delivery_advisory_customer_pilot_cost_ledger as ledger
from . import task_context_pilot_delivery_advisory_customer_pilot_custody as custody
from . import task_context_pilot_delivery_advisory_customer_pilot_joint_economics as joint
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-joint-evidence.v1'
PIN = 'advisory_customer_pilot_joint_evidence_sha256'
MAX_BYTES = 2 * 1024 * 1024
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _pinned(value, expected, field, kind):
    require(isinstance(value, dict) and value.get('format') == kind
            and matrix.pin(expected) and value.get(field) == expected
            and digest({key: item for key, item in value.items() if key != field}) == expected
            and all(value.get(key) is False for key in ('deployment_approved', 'execution_authorized',
                                                        'external_distribution_authorized')),
            'Exact nonauthorizing retained report required')


def _verified_sizes(index, sizes):
    require(isinstance(sizes, dict), 'Explicit verified evidence byte inventory required')
    available = {row['evidence_bytes_sha256'] for row in index['artifacts'] if row['path'] is not None}
    require(set(sizes) == available, 'Verified byte inventory does not match declared available sources')
    for count in sizes.values():
        matrix.integer(count, 1, custody.MAX_ARTIFACT_BYTES)
    require(sum(sizes.values()) <= custody.MAX_TOTAL_ARTIFACT_BYTES, 'Verified byte inventory exceeds budget')
    return set(sizes)


def _component_source_rows(original):
    return [('costs_microunits.' + name, original['costs_microunits'][name]['source_sha256']
             if original['costs_microunits'][name] is not None else None) for name in pilot.COSTS]


def _judgment_source_rows(original, assessment):
    values = [('reported.outcome', original['outcome']), ('reported.safety', original['safety'])]
    rows = [(role, value['source_sha256'] if value is not None else None) for role, value in values]
    for name in ('outcome', 'quality', 'safety'):
        value = assessment[name]
        rows.append(('assessment.' + name, value['evidence_sha256'] if value is not None else None))
    return rows


def _coverage(rows, available):
    result = []
    for role, pin in rows:
        result.append({'role': role, 'evidence_bytes_sha256': pin,
                       'state': 'missing_declaration' if pin is None else
                                'available_bytes' if pin in available else 'unavailable_bytes'})
    return result


def _all_available(rows):
    return bool(rows) and all(row['state'] == 'available_bytes' for row in rows)


def _arm(rows, global_ledger_coverage):
    complete = global_ledger_coverage and all(row['all_cost_source_bytes_available']
                                                and row['all_judgment_source_bytes_available']
                                                and row['reconciled_declared_cost_microunits'] is not None
                                                and row['joint_qualification_state'] != joint.STATES[2] for row in rows)
    costs = sum(row['reconciled_declared_cost_microunits'] for row in rows) if complete else None
    qualified = sum(row['joint_qualification_state'] == joint.STATES[0] for row in rows)
    return {'frozen_occurrence_count': len(rows),
            'all_cost_source_bytes_available_count': sum(row['all_cost_source_bytes_available'] for row in rows),
            'all_judgment_source_bytes_available_count': sum(row['all_judgment_source_bytes_available'] for row in rows),
            'joint_qualified_count': qualified,
            'critical_failure_declaration_count': sum(row['either_critical_failure_declared'] for row in rows),
            'strict_full_population_evidence_and_reconciliation_gate_met': complete,
            'strict_declared_cost_microunits': costs,
            'strict_declared_cost_per_joint_qualified_outcome_microunits':
                pilot._fraction(costs, qualified) if costs is not None and qualified else None,
            'no_qualified_outcome_denominator': complete and qualified == 0,
            'source_system_truth_verified': False}


def project(spec, spec_pin, observations, observations_pin, declaration, declaration_pin,
            allocation_ledger, ledger_pin, joint_report, joint_pin, *,
            evidence_index=None, evidence_index_pin=None, verified_sizes=None,
            ledger_index=None, ledger_index_pin=None, verified_ledger_sizes=None):
    """Gate exact declarations using explicit available-byte inventories.

    This pure projection receives sizes, not file handles; caller must verify
    original bytes. Cost index validation is shared with the existing local
    cost-ledger operator to retain identical role and digest semantics.
    """
    from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_cost_ledger_operator as costop

    _pinned(joint_report, joint_pin, joint.PIN, joint.FORMAT)
    expected = joint.project(spec, spec_pin, observations, observations_pin, declaration, declaration_pin,
                             allocation_ledger, ledger_pin, evidence_index=evidence_index,
                             evidence_index_pin=evidence_index_pin, verified_sizes=verified_sizes)
    require(expected == joint_report, 'Joint economics does not reproduce original declared inputs')
    require((ledger_index is None) == (ledger_index_pin is None) == (verified_ledger_sizes is None),
            'Complete optional cost-ledger evidence binding required')
    obs_available = set() if evidence_index is None else _verified_sizes(evidence_index, verified_sizes)
    ledger_available = set()
    if ledger_index is not None:
        costop._index(spec, spec_pin, allocation_ledger, ledger_pin, ledger_index, ledger_index_pin)
        ledger_available = _verified_sizes(ledger_index, verified_ledger_sizes)
    required_ledger = set(ledger.source_pins(spec, spec_pin, allocation_ledger, ledger_pin))
    global_ledger_coverage = (ledger_index is not None and bool(required_ledger)
                              and required_ledger == ledger_available
                              and joint_report['all_declared_source_pools_reconciled'])
    pools = allocation_ledger['pools']
    rows = []
    for slot, original, assessed, cost, result in zip(
            pilot.slots(spec, spec_pin), observations['occurrences'], declaration['occurrences'],
            allocation_ledger['coverage'], joint_report['occurrences']):
        ident = slot['occurrence_id']
        reported_cost = _coverage(_component_source_rows(original), obs_available)
        judgments = _coverage(_judgment_source_rows(original, assessed), obs_available)
        coverage_sources = _coverage([
            ('ledger.coverage.' + row['component'], row['source_bytes_sha256'])
            for row in cost['components']], ledger_available)
        allocated_sources = _coverage([
            ('ledger.pool.' + row['pool_id'], row['source_bytes_sha256'])
            for row in pools if any(a['occurrence_id'] == ident for a in row['allocations'])], ledger_available)
        all_cost = (_all_available(reported_cost) and _all_available(coverage_sources)
                    and all(row['state'] == 'available_bytes' for row in allocated_sources))
        rows.append({**slot, 'reported_cost_sources': reported_cost, 'judgment_sources': judgments,
                     'ledger_coverage_sources': coverage_sources, 'allocated_pool_sources': allocated_sources,
                     'all_cost_source_bytes_available': all_cost,
                     'all_judgment_source_bytes_available': _all_available(judgments),
                     'joint_qualification_state': result['joint_qualification_state'],
                     'either_critical_failure_declared': result['either_critical_failure_declared'],
                     'reconciled_declared_cost_microunits': result['reconciled_declared_cost_microunits']})
    arms = [{'arm_id': arm['arm_id'], **_arm([row for row in rows if row['arm_id'] == arm['arm_id']],
                                           global_ledger_coverage)} for arm in spec['arms']]
    report = {'format': FORMAT, 'frozen_specification_sha256': spec_pin,
              'observations_bytes_sha256': observations_pin,
              'assessment_declaration_bytes_sha256': declaration_pin,
              'ledger_bytes_sha256': ledger_pin, 'joint_economics_sha256': joint_pin,
              'observation_evidence_index_bytes_sha256': evidence_index_pin,
              'ledger_evidence_index_bytes_sha256': ledger_index_pin,
              'declared_ledger_distinct_source_count': len(required_ledger),
              'available_ledger_distinct_source_count': len(ledger_available),
              'all_declared_ledger_source_bytes_available_and_allocations_reconciled': global_ledger_coverage,
              'arms': arms, 'occurrences': rows,
              'verified_sizes_supplied_by_caller': True,
              'original_source_bytes_read_in_pure_projection': False,
              'invoice_authenticity_verified': False, 'source_system_truth_verified': False,
              'assessor_independence_verified': False, 'causal_effect_established': False,
              'actual_total_billing_verified': False, 'roi_established': False,
              'deployment_approved': False, 'execution_authorized': False, 'external_distribution_authorized': False}
    report[PIN] = digest(report)
    require(len(canonical(report)) <= MAX_BYTES, 'Joint evidence coverage report exceeds private byte budget')
    return report
