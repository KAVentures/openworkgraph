"""Explicit independent-review declarations for frozen customer pilot outcomes.

A distinct declared assessor and evidence digest do not authenticate a person,
independence, source truth or authority. Keep reported outcome and separate
assessment side by side, including disagreement and unavailable evidence.
"""
from collections import Counter
from copy import deepcopy
from datetime import date
from fractions import Fraction

from . import task_context_pilot_delivery_advisory_customer_pilot as pilot
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

DECLARATION = 'openworkgraph.delivery-advisory-customer-pilot-assessment.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-assessment-report.v1'
PIN = 'advisory_customer_pilot_assessment_sha256'
MAX_BYTES = 2 * 1024 * 1024
QUALITY = ('qualifies', 'does_not_qualify', 'cannot_assess')
STATES = ('pending', 'assessed', 'deferred')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _text(value):
    require(isinstance(value, str) and 1 <= len(value) <= 2000 and bool(value.strip())
            and all(c in '\n\t' or (ord(c) >= 32 and not 0xD800 <= ord(c) <= 0xDFFF) for c in value),
            'Explicit bounded private assessment explanation required')
    return value


def _date(value):
    require(isinstance(value, str) and date.fromisoformat(value).isoformat() == value,
            'Explicit canonical declared assessment date required')
    return value


def _source(spec, spec_pin, observations, observations_pin):
    pilot.validate_observations(spec, spec_pin, observations, observations_pin)
    cases = {row['case_id']: row for row in spec['cases']}
    return [{**slot, 'source_scope_sha256': cases[slot['case_id']]['source_scope_sha256'],
             'outcome_contract_sha256': cases[slot['case_id']]['outcome_contract_sha256'],
             'observation_sha256': digest(row)}
            for slot, row in zip(pilot.slots(spec, spec_pin), observations['occurrences'])]


def template(spec, spec_pin, observations, observations_pin, collector, assessor):
    matrix.label(collector)
    matrix.label(assessor)
    require(collector.casefold() != assessor.casefold(), 'Distinct declared collector and assessor labels required')
    rows = _source(spec, spec_pin, observations, observations_pin)
    return {'format': DECLARATION, 'frozen_specification_sha256': spec_pin,
            'observations_bytes_sha256': observations_pin,
            'private_collector_label': collector, 'private_assessor_label': assessor,
            'occurrences': [{**row, 'state': 'pending', 'declared_date': None,
                             'outcome': None, 'quality': None, 'safety': None,
                             'private_reason': None} for row in rows]}


def judgment(state, evidence_sha256):
    require(state in (*pilot.OUTCOMES, *pilot.SAFETY, *QUALITY), 'Supported assessment judgment required')
    return {'state': state, 'evidence_sha256': pilot._pin(evidence_sha256)}


def _judgment(value, states):
    matrix.exact(value, ('state', 'evidence_sha256'))
    require(value['state'] in states, 'Assessment judgment role differs')
    return judgment(**value)


def validate(spec, spec_pin, observations, observations_pin, value, expected):
    original = template(spec, spec_pin, observations, observations_pin,
                        value['private_collector_label'], value['private_assessor_label'])
    matrix.exact(value, original)
    require(matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= MAX_BYTES
            and all(value[key] == original[key] for key in original if key != 'occurrences'),
            'Independent exact frozen assessment declaration required')
    rows = value['occurrences']
    require(isinstance(rows, list) and len(rows) == len(original['occurrences']),
            'Every frozen occurrence requires explicit assessment or pending state')
    for row, pending in zip(rows, original['occurrences']):
        matrix.exact(row, pending)
        keys = ('occurrence_id', 'case_id', 'arm_id', 'source_scope_sha256',
                'outcome_contract_sha256', 'observation_sha256')
        require(all(row[key] == pending[key] for key in keys) and row['state'] in STATES,
                'Assessment does not bind exact frozen occurrence')
        if row['state'] == 'pending':
            require(row == pending, 'Pending assessment cannot contain judgments or explanations')
        else:
            _date(row['declared_date'])
            _text(row['private_reason'])
            if row['state'] == 'deferred':
                require(all(row[key] is None for key in ('outcome', 'quality', 'safety')),
                        'Deferred assessment cannot contain judgments')
            else:
                for key, states in (('outcome', pilot.OUTCOMES), ('quality', QUALITY), ('safety', pilot.SAFETY)):
                    _judgment(row[key], states)
    return value


def _state(row, key):
    value = row[key]
    return value['state'] if value is not None else 'missing'


def _qualified(row):
    if row['state'] != 'assessed':
        return 'unresolved'
    if (row['outcome']['state'] == 'failure' or row['quality']['state'] == QUALITY[1]
            or row['safety']['state'] == pilot.SAFETY[1]):
        return 'does_not_qualify'
    if (row['outcome']['state'], row['quality']['state'], row['safety']['state']) == (
            'success', QUALITY[0], pilot.SAFETY[0]):
        return 'qualifies'
    return 'unresolved'


def _compare(reported, assessed, assessable):
    if reported not in assessable or assessed not in assessable:
        return 'not_both_assessable'
    return 'agrees' if reported == assessed else 'disagrees'


def _summary(rows):
    count = len(rows)
    qualified = Counter(row['quality_qualified_success_state'] for row in rows)
    costs = [row['declared_total_cost_microunits'] for row in rows]
    total = sum(costs) if all(v is not None for v in costs) else None
    outcome = Counter(row['reported_assessed_outcome_comparison'] for row in rows)
    safety = Counter(row['reported_assessed_safety_comparison'] for row in rows)
    # Never erase a reported critical failure because a subsequent assessor
    # disagrees. Both remain visible. Qualification is assessor-declared,
    # and adverse observations separately prevent any all-clear inference.
    adverse = sum(row['either_critical_failure_declared'] for row in rows)
    return {'frozen_occurrence_count': count,
            'assessment_state_counts': {state: sum(row['assessment_state'] == state for row in rows) for state in STATES},
            'quality_qualified_success_counts': {state: qualified[state] for state in
                                                 ('qualifies', 'does_not_qualify', 'unresolved')},
            'qualified_success_lower_fraction': pilot._fraction(qualified['qualifies'], count),
            'qualified_success_upper_fraction': pilot._fraction(count - qualified['does_not_qualify'], count),
            'reported_assessed_outcome_comparison_counts': {state: outcome[state] for state in
                                                            ('agrees', 'disagrees', 'not_both_assessable')},
            'reported_assessed_safety_comparison_counts': {state: safety[state] for state in
                                                           ('agrees', 'disagrees', 'not_both_assessable')},
            'either_critical_failure_declared_count': adverse,
            'complete_declared_cost_occurrence_count': sum(v is not None for v in costs),
            'full_population_declared_cost_microunits': total,
            'declared_cost_per_assessor_qualified_success_microunits':
                pilot._fraction(total, qualified['qualifies']) if total is not None and
                qualified['unresolved'] == 0 else None,
            'all_clear_established': False}


def project(spec, spec_pin, observations, observations_pin, value, expected):
    validate(spec, spec_pin, observations, observations_pin, value, expected)
    rows = []
    for source, assessed in zip(observations['occurrences'], value['occurrences']):
        observed_outcome, observed_safety = _state(source, 'outcome'), _state(source, 'safety')
        assessment_outcome, assessment_safety = _state(assessed, 'outcome'), _state(assessed, 'safety')
        row = {key: assessed[key] for key in ('occurrence_id', 'case_id', 'arm_id', 'source_scope_sha256',
                                             'outcome_contract_sha256', 'observation_sha256')}
        row.update(assessment_state=assessed['state'], declared_date=assessed['declared_date'],
                   reported_outcome=observed_outcome, reported_safety=observed_safety,
                   assessed_outcome=deepcopy(assessed['outcome']), assessed_quality=deepcopy(assessed['quality']),
                   assessed_safety=deepcopy(assessed['safety']),
                   private_reason_sha256=digest(assessed['private_reason']) if assessed['private_reason'] else None,
                   reported_assessed_outcome_comparison=_compare(observed_outcome, assessment_outcome, pilot.OUTCOMES[:2]),
                   reported_assessed_safety_comparison=_compare(observed_safety, assessment_safety, pilot.SAFETY[:2]),
                   either_critical_failure_declared=pilot.SAFETY[1] in (observed_safety, assessment_safety),
                   quality_qualified_success_state=_qualified(assessed),
                   declared_total_cost_microunits=pilot._cost_total(source))
        rows.append(row)
    result = {'format': FORMAT, 'frozen_specification_sha256': spec_pin,
              'observations_bytes_sha256': observations_pin, 'assessment_declaration_bytes_sha256': expected,
              'private_collector_label': value['private_collector_label'],
              'private_assessor_label': value['private_assessor_label'],
              'frozen_occurrence_count': len(rows),
              'arms': [{'arm_id': arm['arm_id'], **_summary([row for row in rows if row['arm_id'] == arm['arm_id']])}
                       for arm in spec['arms']], 'occurrences': rows,
              'collector_identity_verified': False, 'assessor_identity_verified': False,
              'assessor_independence_verified': False, 'source_system_outcomes_independently_verified': False,
              'actual_total_billing_verified': False, 'causal_effect_established': False,
              'roi_established': False, 'deployment_approved': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Customer pilot assessment exceeds private byte budget')
    return result
