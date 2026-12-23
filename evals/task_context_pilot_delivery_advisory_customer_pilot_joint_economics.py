"""Join declared qualification, safety and reconciled cost allocations.

A qualified observation is not automatically a verified business outcome.
Reported or assessed critical failures cannot be erased by qualification,
and an unavailable source is not equivalent to a zero cost or a safe event.
All calculations are exact rational descriptions of the frozen population.
"""
from collections import Counter
from copy import deepcopy
from fractions import Fraction

from . import task_context_pilot_delivery_advisory_customer_pilot as pilot
from . import task_context_pilot_delivery_advisory_customer_pilot_assessment as assess
from . import task_context_pilot_delivery_advisory_customer_pilot_cost_ledger as ledger
from . import task_context_pilot_delivery_advisory_customer_pilot_custody as custody
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-joint-economics.v1'
PIN = 'advisory_customer_pilot_joint_economics_sha256'
MAX_BYTES = 4 * 1024 * 1024
STATES = ('qualified_no_declared_critical_failure', 'not_qualified_or_critical_failure', 'unresolved')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _state(original, row):
    reported = assess._state(original, 'safety')
    assessed = assess._state({'safety': row['assessed_safety']}, 'safety')
    if pilot.SAFETY[1] in (reported, assessed) or row['quality_qualified_success_state'] == 'does_not_qualify':
        return STATES[1]
    if reported == assessed == pilot.SAFETY[0] and row['quality_qualified_success_state'] == 'qualifies':
        return STATES[0]
    return STATES[2]


def _ratio(total, denominator):
    return pilot._fraction(total, denominator) if total is not None and denominator else None


def _summary(rows, complete_study_ledger):
    n = len(rows)
    states = Counter(row['joint_qualification_state'] for row in rows)
    costs = [row['reconciled_declared_cost_microunits'] for row in rows]
    complete = complete_study_ledger and all(value is not None for value in costs)
    total = sum(costs) if complete else None
    certain = states[STATES[0]]
    possible = certain + states[STATES[2]]
    return {'frozen_occurrence_count': n, 'joint_qualification_counts': {state: states[state] for state in STATES},
            'reconciled_cost_occurrence_count': sum(value is not None for value in costs),
            'known_allocated_subtotal_microunits': sum(row['known_allocated_microunits'] for row in rows),
            'full_reconciled_declared_cost_microunits': total,
            'joint_qualification_lower_fraction': pilot._fraction(certain, n),
            'joint_qualification_upper_fraction': pilot._fraction(possible, n),
            'declared_cost_per_joint_qualified_outcome_microunits':
                _ratio(total, certain) if states[STATES[2]] == 0 else None,
            'best_case_cost_per_possible_qualified_outcome_microunits': _ratio(total, possible),
            'worst_case_cost_per_certain_qualified_outcome_microunits': _ratio(total, certain),
            'worst_case_cost_per_qualified_outcome_unbounded_or_undefined':
                total is not None and certain == 0,
            'qualification_bounds_are_statistical_confidence_intervals': False,
            'actual_billed_cost_verified': False, 'business_outcome_verified': False}


def project(spec, spec_pin, observations, observations_pin, declaration, declaration_pin,
            allocation_ledger, ledger_pin, *, evidence_index=None, evidence_index_pin=None,
            verified_sizes=None):
    """Recompute all source declarations, rather than accepting arbitrary summary rows.

    Evidence byte sizes are supplied only by the local operator. This pure
    projection does not read files and cannot attest that supplied sizes
    came from original bytes.
    """
    pilot.validate_observations(spec, spec_pin, observations, observations_pin)
    assessment = assess.project(spec, spec_pin, observations, observations_pin, declaration, declaration_pin)
    costs = ledger.project(spec, spec_pin, observations, observations_pin, allocation_ledger, ledger_pin)
    require((evidence_index is None) == (evidence_index_pin is None) == (verified_sizes is None),
            'Complete optional observation and assessment evidence custody required')
    evidence = None
    if evidence_index is not None:
        evidence = custody.project(spec, spec_pin, observations, observations_pin, evidence_index,
                                   evidence_index_pin, verified_sizes, declaration, declaration_pin)
    rows = []
    for original, a, cost in zip(observations['occurrences'], assessment['occurrences'], costs['occurrences']):
        ident = original['occurrence_id']
        require(ident == a['occurrence_id'] == cost['occurrence_id'], 'Frozen occurrence identity differs')
        amount = cost['declared_complete_allocation_microunits'] if cost[
            'all_declared_observation_components_reconciled'] else None
        state = _state(original, a)
        evidence_row = None if evidence is None else next(
            row for row in evidence['occurrences'] if row['occurrence_id'] == ident)
        rows.append({'occurrence_id': ident, 'case_id': a['case_id'], 'arm_id': a['arm_id'],
                     'observation_sha256': digest(original), 'assessment_occurrence_sha256': digest(a),
                     'cost_ledger_occurrence_sha256': digest(cost),
                     'reported_safety': a['reported_safety'], 'assessed_safety': deepcopy(a['assessed_safety']),
                     'assessor_qualification_state': a['quality_qualified_success_state'],
                     'either_critical_failure_declared': a['either_critical_failure_declared'],
                     'joint_qualification_state': state,
                     'known_allocated_microunits': cost['known_allocated_microunits'],
                     'reconciled_declared_cost_microunits': amount,
                     'all_declared_evidence_bytes_available': (
                         evidence_row['all_declared_reference_bytes_available'] if evidence_row is not None else None),
                     'source_truth_verified': False})
    arms = []
    for arm in spec['arms']:
        chosen = [row for row in rows if row['arm_id'] == arm['arm_id']]
        summary = _summary(chosen, costs['all_declared_source_pools_reconciled'])
        arms.append({'arm_id': arm['arm_id'], 'mode': arm['mode'], **summary})
    families = []
    for family in sorted({row['workflow_family'] for row in spec['cases']}):
        ids = {row['case_id'] for row in spec['cases'] if row['workflow_family'] == family}
        families.append({'workflow_family': family, 'frozen_case_count': len(ids),
                         'arms': [{'arm_id': a['arm_id'], **_summary([
                             row for row in rows if row['arm_id'] == a['arm_id'] and row['case_id'] in ids],
                             costs['all_declared_source_pools_reconciled'])} for a in spec['arms']]})
    paired = []
    for case in spec['cases']:
        by_arm = {row['arm_id']: row for row in rows if row['case_id'] == case['case_id']}
        native = next(arm for arm in spec['arms'] if arm['mode'] == 'native_ai')
        owg = next(arm for arm in spec['arms'] if arm['mode'] == 'native_ai_plus_owg')
        a, b = by_arm[native['arm_id']], by_arm[owg['arm_id']]
        x, y = a['reconciled_declared_cost_microunits'], b['reconciled_declared_cost_microunits']
        comparable = a['joint_qualification_state'] != STATES[2] and b['joint_qualification_state'] != STATES[2]
        paired.append({'case_id': case['case_id'], 'native_occurrence_id': a['occurrence_id'],
                       'owg_occurrence_id': b['occurrence_id'],
                       'native_qualification_state': a['joint_qualification_state'],
                       'owg_qualification_state': b['joint_qualification_state'],
                       'qualification_pair_comparable': comparable,
                       'owg_minus_native_qualification_indicator':
                           int(b['joint_qualification_state'] == STATES[0]) -
                           int(a['joint_qualification_state'] == STATES[0]) if comparable else None,
                       'owg_minus_native_reconciled_declared_cost_microunits':
                           y - x if x is not None and y is not None else None})
    result = {'format': FORMAT, 'frozen_specification_sha256': spec_pin,
              'observations_bytes_sha256': observations_pin,
              'assessment_declaration_bytes_sha256': declaration_pin,
              'cost_ledger_bytes_sha256': ledger_pin, 'assessment_report_sha256': assessment[assess.PIN],
              'cost_ledger_report_sha256': costs[ledger.PIN],
              'evidence_index_bytes_sha256': evidence_index_pin,
              'evidence_custody_sha256': evidence[custody.PIN] if evidence is not None else None,
              'currency': spec['currency'], 'frozen_occurrence_count': len(rows),
              'all_declared_source_pools_reconciled': costs['all_declared_source_pools_reconciled'],
              'known_unallocated_microunits': costs['pool_summary']['known_unallocated_microunits'],
              'unknown_total_pool_count': costs['pool_summary']['unknown_total_pool_count'],
              'arms': arms, 'workflow_families': families, 'occurrences': rows,
              'native_owg_pairs': paired,
              'paired_reconciled_cost_delta_microunits': pilot._scalar_summary([
                  row['owg_minus_native_reconciled_declared_cost_microunits'] for row in paired]),
              'paired_qualification_indicator_delta': pilot._scalar_summary([
                  row['owg_minus_native_qualification_indicator'] for row in paired]),
              'original_source_bytes_read_in_pure_projection': False,
              'assessor_independence_verified': False, 'source_system_outcomes_independently_verified': False,
              'actual_total_billing_verified': False, 'overlapping_underlying_charges_excluded': False,
              'cash_savings_established': False, 'causal_effect_established': False, 'roi_established': False,
              'deployment_approved': False, 'execution_authorized': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Joint economics report exceeds private byte budget')
    return result
