"""Frozen customer-pilot acceptance criteria and conservative missingness bounds.

Descriptive gates do not establish deployment approval, causal effects, or
commercial readiness. A reported adverse finding is never overridden by a
favorable assessment or a matched investigation criterion.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot as pilot
from . import task_context_pilot_delivery_advisory_customer_pilot_assessment as assess
from . import task_context_pilot_delivery_advisory_customer_pilot_custody as custody
from . import task_context_pilot_delivery_advisory_customer_pilot_outcome_bridge as bridge
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-acceptance-spec.v1'
FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-acceptance.v1'
PIN = 'advisory_customer_pilot_acceptance_sha256'
MAX_BYTES = 2 * 1024 * 1024
STATES = ('meets_declared_criterion', 'does_not_meet_declared_criterion', 'unresolved')
MINIMUMS = ('assessor_qualified_success', 'complete_declared_cost', 'complete_declared_effort',
            'assessment_evidence_byte_coverage', 'matched_outcome_criterion_met')
MAXIMUMS = ('either_critical_failure_declared', 'reported_assessed_outcome_disagreement',
            'reported_matched_outcome_disagreement')
METRICS = (*MINIMUMS, *MAXIMUMS)
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def arm_thresholds(arm_id, thresholds):
    matrix.label(arm_id)
    matrix.exact(thresholds, METRICS)
    for value in thresholds.values():
        matrix.integer(value, 0, 10000)
    return {'arm_id': arm_id, 'threshold_basis_points': deepcopy(thresholds)}


def specification(spec, spec_pin, criteria_id, arms):
    value = {'format': SPEC, 'frozen_specification_sha256': spec_pin,
             'criteria_id': matrix.label(criteria_id), 'arms': deepcopy(list(arms))}
    validate(spec, spec_pin, value, digest(value))
    return value


def validate(spec, spec_pin, value, expected):
    pilot.validate(spec, spec_pin)
    matrix.exact(value, ('format', 'frozen_specification_sha256', 'criteria_id', 'arms'))
    require(value['format'] == SPEC and value['frozen_specification_sha256'] == spec_pin
            and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= MAX_BYTES, 'Independent exact frozen acceptance criteria required')
    matrix.label(value['criteria_id'])
    rows = value['arms']
    require(isinstance(rows, list) and len(rows) == len(spec['arms']),
            'Every frozen arm requires explicit criteria')
    for arm, row in zip(spec['arms'], rows):
        matrix.exact(row, ('arm_id', 'threshold_basis_points'))
        require(row['arm_id'] == arm['arm_id'], 'Frozen arm criterion identity differs')
        arm_thresholds(row['arm_id'], row['threshold_basis_points'])
    return value


def _report(value, field, kind, expected, spec_pin, observations_pin):
    if value is None:
        require(expected is None, 'Complete optional report identity required')
        return
    require(isinstance(value, dict) and value.get('format') == kind
            and matrix.pin(expected) and value.get(field) == expected
            and digest({key: item for key, item in value.items() if key != field}) == expected
            and value['frozen_specification_sha256'] == spec_pin
            and value['observations_bytes_sha256'] == observations_pin
            and all(value.get(key) is False for key in ('deployment_approved', 'execution_authorized',
                                                        'external_distribution_authorized')),
            'Exact nonauthorizing frozen source report required')


def _rows(spec, spec_pin, report, key):
    if report is None:
        return {}
    values = report[key]
    slots = pilot.slots(spec, spec_pin)
    require(isinstance(values, list) and len(values) == len(slots),
            'Retained frozen occurrence population differs')
    for row, slot in zip(values, slots):
        require(all(row[k] == v for k, v in slot.items()), 'Retained occurrence identity differs')
    return {row['occurrence_id']: row for row in values}


def _evidence_coverage(spec, spec_pin, assessment, evidence):
    if assessment is None or evidence is None:
        return {}
    require(evidence['assessment_declaration_bytes_sha256'] == assessment['assessment_declaration_bytes_sha256'],
            'Evidence custody does not bind exact assessment declaration')
    available = {}
    for row in evidence['references']:
        if not row['role'].startswith('assessment.'):
            continue
        key = (row['occurrence_id'], row['role'])
        require(key not in available and row['artifact_state'] in custody.STATES,
                'Repeated or invalid assessment evidence reference')
        available[key] = row
    result = {}
    for slot, row in zip(pilot.slots(spec, spec_pin), assessment['occurrences']):
        ident = slot['occurrence_id']
        if row['assessment_state'] != 'assessed':
            continue
        selected = []
        for field in ('outcome', 'quality', 'safety'):
            source = available.get((ident, 'assessment.' + field))
            require(source is not None
                    and source['evidence_bytes_sha256'] == row['assessed_' + field]['evidence_sha256']
                    and all(source[k] == v for k, v in slot.items()),
                    'Assessment evidence reference differs from original judgment')
            selected.append(source['artifact_state'] == 'verified_bytes')
        result[ident] = all(selected)
    require(len(available) == len(result) * 3, 'Unexpected assessment evidence reference population')
    return result


def _outcome(row):
    if row is None:
        return None
    state = row['quality_qualified_success_state']
    require(state in ('qualifies', 'does_not_qualify', 'unresolved'), 'Invalid qualification state')
    return None if state == 'unresolved' else state == 'qualifies'


def _disagreement(row, field, comparable, adverse):
    if row is None:
        return None
    state = row[field]
    require(state in (*comparable, 'not_both_assessable'), 'Invalid outcome comparison state')
    return None if state == 'not_both_assessable' else state == adverse


def _critical(observed, assessment):
    reported = observed['safety']['state'] if observed['safety'] is not None else 'missing'
    assessed = assessment['assessed_safety']['state'] if assessment is not None and assessment['assessed_safety'] else 'missing'
    if pilot.SAFETY[1] in (reported, assessed):
        return True
    if reported == assessed == pilot.SAFETY[0]:
        return False
    return None


def _state(matched):
    if matched is None:
        return None
    state = matched['matched_declared_criterion_state']
    require(state in ('met', 'not_met', 'unresolved'), 'Invalid matched criterion state')
    return None if state == 'unresolved' else state == 'met'


def _gate(values, name, threshold):
    count = len(values)
    yes = sum(value is True for value in values)
    no = sum(value is False for value in values)
    unknown = count - yes - no
    lower, upper = yes * 10000, (yes + unknown) * 10000
    target = threshold * count
    if name in MINIMUMS:
        disposition = STATES[0] if lower >= target else STATES[1] if upper < target else STATES[2]
        direction = 'at_least'
    else:
        disposition = STATES[0] if upper <= target else STATES[1] if lower > target else STATES[2]
        direction = 'at_most'
    return {'criterion': name, 'direction': direction, 'threshold_basis_points': threshold,
            'frozen_occurrence_count': count, 'observed_yes_count': yes, 'observed_no_count': no,
            'unresolved_count': unknown, 'lower_fraction': pilot._fraction(yes, count),
            'upper_fraction': pilot._fraction(yes + unknown, count), 'state': disposition}


def project(spec, spec_pin, observations, observations_pin, criteria, criteria_pin, *,
            assessment=None, assessment_pin=None, evidence=None, evidence_pin=None,
            matched=None, matched_pin=None):
    pilot.validate_observations(spec, spec_pin, observations, observations_pin)
    validate(spec, spec_pin, criteria, criteria_pin)
    _report(assessment, assess.PIN, assess.FORMAT, assessment_pin, spec_pin, observations_pin)
    _report(evidence, custody.PIN, custody.FORMAT, evidence_pin, spec_pin, observations_pin)
    _report(matched, bridge.PIN, bridge.FORMAT, matched_pin, spec_pin, observations_pin)
    assessment_rows = _rows(spec, spec_pin, assessment, 'occurrences')
    matched_rows = _rows(spec, spec_pin, matched, 'occurrences')
    coverage = _evidence_coverage(spec, spec_pin, assessment, evidence)
    rows = []
    for slot, observation in zip(pilot.slots(spec, spec_pin), observations['occurrences']):
        ident = slot['occurrence_id']
        a, b = assessment_rows.get(ident), matched_rows.get(ident)
        if a is not None:
            require(a['observation_sha256'] == digest(observation), 'Assessment source observation differs')
        if b is not None:
            require(b['reported_customer_outcome'] == (observation['outcome']['state']
                    if observation['outcome'] is not None else 'missing'), 'Matched outcome source observation differs')
        row = {**slot, 'criteria_values': {
            'assessor_qualified_success': _outcome(a),
            'complete_declared_cost': pilot._cost_total(observation) is not None,
            'complete_declared_effort': pilot._effort_total(observation) is not None,
            'assessment_evidence_byte_coverage': coverage.get(ident),
            'matched_outcome_criterion_met': _state(b),
            'either_critical_failure_declared': _critical(observation, a),
            'reported_assessed_outcome_disagreement': _disagreement(
                a, 'reported_assessed_outcome_comparison', ('agrees', 'disagrees'), 'disagrees'),
            'reported_matched_outcome_disagreement': _disagreement(
                b, 'reported_outcome_and_matched_criterion_comparison', ('consistent', 'different'), 'different')}}
        rows.append(row)
    arms = []
    for arm, threshold in zip(spec['arms'], criteria['arms']):
        chosen = [row for row in rows if row['arm_id'] == arm['arm_id']]
        gates = [_gate([row['criteria_values'][name] for row in chosen], name,
                       threshold['threshold_basis_points'][name]) for name in METRICS]
        counts = Counter(row['state'] for row in gates)
        arms.append({'arm_id': arm['arm_id'], 'criteria': gates,
                     'criterion_state_counts': {state: counts[state] for state in STATES},
                     'all_declared_criteria_met': counts[STATES[0]] == len(METRICS),
                     'any_declared_criterion_not_met': counts[STATES[1]] > 0,
                     'any_declared_criterion_unresolved': counts[STATES[2]] > 0,
                     'reported_or_assessed_critical_failure_present': any(
                         row['criteria_values']['either_critical_failure_declared'] is True for row in chosen),
                     'deployment_approved': False})
    result = {'format': FORMAT, 'frozen_specification_sha256': spec_pin,
              'observations_bytes_sha256': observations_pin,
              'criteria_specification_bytes_sha256': criteria_pin,
              'assessment_report_sha256': assessment_pin, 'evidence_custody_sha256': evidence_pin,
              'matched_outcome_bridge_sha256': matched_pin,
              'frozen_occurrence_count': len(rows), 'arms': arms, 'occurrences': rows,
              'retained_reports_used_as_declared_inputs': True,
              'original_report_sources_reproduced_in_this_projection': False,
              'missingness_bounds_are_statistical_confidence_intervals': False,
              'criteria_preregistered_independently_verified': False,
              'source_system_outcomes_independently_verified': False,
              'assessor_independence_verified': False, 'causal_effect_established': False,
              'commercial_readiness_established': False, 'roi_established': False,
              'deployment_approved': False, 'execution_authorized': False,
              'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Customer pilot acceptance report exceeds private byte budget')
    return result
