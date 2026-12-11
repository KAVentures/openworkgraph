"""Bind frozen customer-pilot occurrences to existing investigation cohorts.

The explicit case contract freezes one original cohort criterion per arm,
including the exact criterion, group and arm configuration identities.
The bridge checks retained cohort arithmetic via the existing validator.
It does not reproduce original attempt directories or infer business success
from a matched investigation criterion.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot as pilot
from . import task_context_pilot_delivery_advisory_investigation_cohort as cohort
from . import task_context_pilot_delivery_advisory_investigation_matched_control as control
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

CONTRACT = 'openworkgraph.delivery-advisory-customer-pilot-outcome-contract.v1'
INDEX = 'openworkgraph.delivery-advisory-customer-pilot-outcome-bridge-index.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-outcome-bridge.v1'
PIN = 'advisory_customer_pilot_outcome_bridge_sha256'
MAX_BYTES = 2 * 1024 * 1024
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def binding(arm, original, group):
    require(original['group_id'] == group['group_id'], 'Original cohort group identity differs')
    return {'arm_id': arm['arm_id'], 'configuration_sha256': pilot._pin(arm['configuration_sha256']),
            'cohort_case_id': original['case_id'], 'cohort_case_sha256': digest(original),
            'cohort_group_sha256': digest(group)}


def contract(case_id, scope_pin, cohort_spec_pin, bindings):
    return {'format': CONTRACT, 'case_id': matrix.label(case_id), 'source_scope_sha256': pilot._pin(scope_pin),
            'cohort_specification_sha256': pilot._pin(cohort_spec_pin),
            'arm_bindings': deepcopy(list(bindings))}


def index(spec, spec_pin, cohort_spec, cohort_pin, contracts):
    value = {'format': INDEX, 'frozen_specification_sha256': spec_pin,
             'cohort_specification_sha256': cohort_pin, 'case_contracts': deepcopy(list(contracts))}
    validate(spec, spec_pin, cohort_spec, cohort_pin, value, digest(value))
    return value


def validate(spec, spec_pin, cohort_spec, cohort_pin, value, expected):
    pilot.validate(spec, spec_pin)
    cohort.validate(cohort_spec)
    require(matrix.pin(cohort_pin) and digest(cohort_spec) == cohort_pin, 'Exact frozen investigation cohort required')
    matrix.exact(value, ('format', 'frozen_specification_sha256', 'cohort_specification_sha256', 'case_contracts'))
    require(value['format'] == INDEX and value['frozen_specification_sha256'] == spec_pin
            and value['cohort_specification_sha256'] == cohort_pin
            and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= MAX_BYTES, 'Exact frozen customer pilot outcome bridge index required')
    rows = value['case_contracts']
    require(isinstance(rows, list) and len(rows) == len(spec['cases']),
            'Every frozen customer case requires one exact outcome contract')
    cases = {row['case_id']: row for row in cohort_spec['cases']}
    groups = {row['group_id']: row for row in cohort_spec['groups']}
    used = set()
    for original, row in zip(spec['cases'], rows):
        matrix.exact(row, ('format', 'case_id', 'source_scope_sha256', 'cohort_specification_sha256', 'arm_bindings'))
        require(row['format'] == CONTRACT and row['case_id'] == original['case_id']
                and row['source_scope_sha256'] == original['source_scope_sha256']
                and row['cohort_specification_sha256'] == cohort_pin
                and digest(row) == original['outcome_contract_sha256'],
                'Outcome contract does not bind original frozen customer case')
        bindings = row['arm_bindings']
        require(isinstance(bindings, list) and len(bindings) == len(spec['arms']),
                'Each original case requires one explicit outcome criterion per frozen arm')
        comparison_keys = []
        for arm, item in zip(spec['arms'], bindings):
            require(isinstance(item, dict) and item.get('cohort_case_id') in cases,
                    'Unknown original investigation criterion')
            chosen = cases[item['cohort_case_id']]
            group = groups[chosen['group_id']]
            require(item == binding(arm, chosen, group), 'Original outcome criterion or arm binding differs')
            require(chosen['case_id'] not in used, 'Same cohort case cannot count for multiple customer occurrences')
            used.add(chosen['case_id'])
            comparison_keys.append((group['metric'], group['unit'], group['direction'],
                                    group['minimum_improvement'], group['require_followup_threshold_met'],
                                    chosen['operator'], chosen['threshold']))
        require(len(set(comparison_keys)) == 1, 'All arms of a customer case must use the same declared criterion semantics')
    return rows


def project(spec, spec_pin, observations, observations_pin, cohort_spec, cohort_pin,
            cohort_report, cohort_report_pin, value, expected):
    contracts = validate(spec, spec_pin, cohort_spec, cohort_pin, value, expected)
    pilot.validate_observations(spec, spec_pin, observations, observations_pin)
    available = control._source(cohort_spec, cohort_pin, cohort_report, cohort_report_pin)
    frozen = pilot.slots(spec, spec_pin)
    observed = observations['occurrences']
    rows = []
    for case_number, contract_row in enumerate(contracts):
        for arm_number, item in enumerate(contract_row['arm_bindings']):
            i = case_number * len(spec['arms']) + arm_number
            slot, claim = frozen[i], observed[i]
            original = available[item['cohort_case_id']]
            state = original['disposition']
            result = ('unresolved' if state in ('report_not_retained', 'not_comparable') else
                      'met' if state == 'declared_change_criterion_met' else 'not_met')
            claimed = claim['outcome']['state'] if claim['outcome'] is not None else 'missing'
            comparison = ('not_both_assessable' if result == 'unresolved' or claimed not in ('success', 'failure')
                          else 'consistent' if (result == 'met') == (claimed == 'success') else 'different')
            rows.append({**slot, 'outcome_contract_sha256': digest(contract_row),
                         'cohort_case_id': original['case_id'], 'cohort_case_sha256': item['cohort_case_sha256'],
                         'outcome_report_sha256': original['outcome_report_sha256'],
                         'matched_comparison_sha256': original['matched_comparison_sha256'],
                         'matched_declared_criterion_disposition': state,
                         'matched_declared_criterion_state': result, 'reported_customer_outcome': claimed,
                         'reported_outcome_and_matched_criterion_comparison': comparison,
                         'baseline': deepcopy(original['baseline']), 'followup': deepcopy(original['followup']),
                         'unit': original['unit'], 'directional_improvement': original['directional_improvement'],
                         'business_outcome_verified': False})
    arms = []
    for arm in spec['arms']:
        chosen = [row for row in rows if row['arm_id'] == arm['arm_id']]
        states = Counter(row['matched_declared_criterion_state'] for row in chosen)
        comparison = Counter(row['reported_outcome_and_matched_criterion_comparison'] for row in chosen)
        arms.append({'arm_id': arm['arm_id'], 'frozen_occurrence_count': len(chosen),
                     'matched_criterion_state_counts': {state: states[state] for state in ('met', 'not_met', 'unresolved')},
                     'reported_outcome_comparison_counts': {state: comparison[state] for state in
                                                           ('consistent', 'different', 'not_both_assessable')},
                     'matched_criterion_met_lower_fraction': pilot._fraction(states['met'], len(chosen)),
                     'matched_criterion_met_upper_fraction': pilot._fraction(len(chosen) - states['not_met'], len(chosen))})
    result = {'format': FORMAT, 'frozen_specification_sha256': spec_pin,
              'observations_bytes_sha256': observations_pin,
              'cohort_specification_sha256': cohort_pin, 'cohort_report_sha256': cohort_report_pin,
              'outcome_bridge_index_bytes_sha256': expected, 'frozen_occurrence_count': len(rows),
              'unmapped_cohort_case_count': len(available) - len(rows), 'arms': arms, 'occurrences': rows,
              'retained_cohort_arithmetic_reconciled': True, 'original_cohort_sources_reproduced': False,
              'scope_to_investigation_relationship_independently_verified': False,
              'measurement_truth_verified': False, 'business_outcome_verified': False,
              'case_independence_verified': False, 'causal_effect_established': False,
              'roi_established': False, 'deployment_approved': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Customer pilot outcome bridge exceeds private byte budget')
    return result
