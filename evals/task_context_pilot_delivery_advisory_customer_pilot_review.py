"""Read a pinned private customer-pilot measurement and acceptance snapshot.

This is a retained-report view, not fresh source reproduction. The supplied
independent logical digests identify exact reports; neither a digest nor
the report itself proves business truth or authorization. Reconcile summary
arithmetic against the retained occurrence rows before displaying it.
"""
from copy import deepcopy
from fractions import Fraction

from . import task_context_pilot_delivery_advisory_customer_pilot as pilot
from . import task_context_pilot_delivery_advisory_customer_pilot_assessment as assess
from . import task_context_pilot_delivery_advisory_customer_pilot_custody as custody
from . import task_context_pilot_delivery_advisory_customer_pilot_acceptance as acceptance
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_operator as local
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_acceptance_operator as accepted
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-review.v1'
PIN = 'advisory_customer_pilot_review_sha256'
MAX_BYTES = 512 * 1024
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


def _source(value, spec_pin, observed_pin):
    require(value['frozen_specification_sha256'] == spec_pin
            and value['observations_bytes_sha256'] == observed_pin,
            'Retained report source identity differs')


def _validate_measurement(spec, spec_pin, report, expected):
    _pinned(report, expected, local.PIN, local.FORMAT)
    require(report['frozen_specification_sha256'] == spec_pin
            and matrix.pin(report['observations_bytes_sha256'])
            and report['source_system_outcomes_independently_verified'] is False
            and report['provider_contacted'] is False, 'Invalid retained measurement source')
    observed_pin = report['observations_bytes_sha256']
    measured = report['measurement']
    _pinned(measured, measured[pilot.PIN], pilot.PIN, pilot.FORMAT)
    _source(measured, spec_pin, observed_pin)
    require(measured['currency'] == spec['currency'] and measured['study_id'] == spec['study_id']
            and measured['frozen_case_count'] == len(spec['cases']),
            'Retained measurement does not bind frozen study')
    rows = measured['occurrences']
    slots = pilot.slots(spec, spec_pin)
    require(isinstance(rows, list) and len(rows) == len(slots) == measured['frozen_occurrence_count'],
            'Retained occurrence denominator differs')
    observed = []
    for row, slot in zip(rows, slots):
        require(all(row[key] == value for key, value in slot.items()), 'Retained occurrence identity differs')
        original = {key: deepcopy(value) for key, value in row.items() if key not in ('case_id', 'arm_id')}
        pilot._observation(original)
        observed.append(original)
    observations = pilot.observations(spec, spec_pin, observed)
    require(digest(observations) == observed_pin
            and pilot.project(spec, spec_pin, observations, observed_pin) == measured,
            'Retained measurement summary or source observations differ')
    assessment = report['assessment']
    evidence = report['evidence_custody']
    if assessment is not None:
        _pinned(assessment, assessment[assess.PIN], assess.PIN, assess.FORMAT)
        _source(assessment, spec_pin, observed_pin)
        require(assessment['assessment_declaration_bytes_sha256'] == report['assessment_declaration_bytes_sha256']
                and assessment['assessor_independence_verified'] is False,
                'Retained assessment declaration identity differs')
        acceptance._rows(spec, spec_pin, assessment, 'occurrences')
        for original, row in zip(observed, assessment['occurrences']):
            require(row['observation_sha256'] == digest(original)
                    and row['declared_total_cost_microunits'] == pilot._cost_total(original),
                    'Retained assessment observation or cost differs')
            state = row['assessment_state']
            require(state in assess.STATES, 'Invalid retained assessment state')
            declared = {'state': state, 'outcome': row['assessed_outcome'],
                        'quality': row['assessed_quality'], 'safety': row['assessed_safety']}
            if state == 'assessed':
                for name, states in (('outcome', pilot.OUTCOMES), ('quality', assess.QUALITY),
                                     ('safety', pilot.SAFETY)):
                    assess._judgment(declared[name], states)
            else:
                require(all(declared[name] is None for name in ('outcome', 'quality', 'safety')),
                        'Unassessed occurrence cannot contain judgments')
            require(row['quality_qualified_success_state'] == assess._qualified(declared)
                    and row['either_critical_failure_declared'] is (
                        pilot.SAFETY[1] in (assess._state(original, 'safety'), assess._state(declared, 'safety')))
                    and row['reported_outcome'] == assess._state(original, 'outcome')
                    and row['reported_safety'] == assess._state(original, 'safety')
                    and row['reported_assessed_outcome_comparison'] == assess._compare(
                        assess._state(original, 'outcome'), assess._state(declared, 'outcome'), pilot.OUTCOMES[:2])
                    and row['reported_assessed_safety_comparison'] == assess._compare(
                        assess._state(original, 'safety'), assess._state(declared, 'safety'), pilot.SAFETY[:2]),
                    'Retained assessment outcome arithmetic differs')
        require(assessment['arms'] == [{'arm_id': arm['arm_id'], **assess._summary([
            row for row in assessment['occurrences'] if row['arm_id'] == arm['arm_id']])} for arm in spec['arms']],
            'Retained assessment summary differs')
    else:
        require(report['assessment_declaration_bytes_sha256'] is None, 'Missing retained assessment report')
    if evidence is not None:
        _pinned(evidence, evidence[custody.PIN], custody.PIN, custody.FORMAT)
        _source(evidence, spec_pin, observed_pin)
        require(evidence['evidence_index_bytes_sha256'] == report['evidence_index_bytes_sha256']
                and evidence['assessment_declaration_bytes_sha256'] == report['assessment_declaration_bytes_sha256']
                and evidence['source_system_truth_verified'] is False, 'Retained evidence source identity differs')
        rows = evidence['artifacts']
        require(len(rows) == evidence['distinct_declared_artifact_count']
                and len({row['evidence_bytes_sha256'] for row in rows}) == len(rows),
                'Retained evidence artifact population differs')
        by_pin = {row['evidence_bytes_sha256']: row for row in rows}
        for row in rows:
            require(matrix.pin(row['evidence_bytes_sha256']) and row['state'] in custody.STATES,
                    'Invalid retained evidence state')
            if row['state'] == custody.STATES[0]:
                matrix.integer(row['byte_count'], 1, custody.MAX_ARTIFACT_BYTES)
            else:
                require(row['byte_count'] is None, 'Unavailable evidence must not have a byte count')
        refs = evidence['references']
        require(len(refs) == evidence['declared_reference_count'], 'Retained evidence reference count differs')
        require(all(row['evidence_bytes_sha256'] in by_pin
                    and row['artifact_state'] == by_pin[row['evidence_bytes_sha256']]['state'] for row in refs),
                'Retained evidence reference does not bind artifact state')
        require(evidence['verified_artifact_count'] == sum(row['state'] == custody.STATES[0] for row in rows)
                and evidence['declared_unavailable_artifact_count'] == sum(row['state'] == custody.STATES[1] for row in rows)
                and evidence['verified_artifact_byte_count'] == sum(row['byte_count'] or 0 for row in rows)
                and evidence['verified_byte_reference_count'] == sum(row['artifact_state'] == custody.STATES[0] for row in refs)
                and evidence['reused_reference_count'] == len(refs) - len(rows),
                'Retained evidence coverage arithmetic differs')
    else:
        require(report['evidence_index_bytes_sha256'] is None, 'Missing retained evidence report')
    return observations


def _validate_acceptance(spec, spec_pin, report, expected, measurement, measurement_pin, observations):
    _pinned(report, expected, accepted.PIN, accepted.FORMAT)
    observed_pin = measurement['observations_bytes_sha256']
    _source(report, spec_pin, observed_pin)
    require(report['measurement_report_sha256'] == measurement_pin
            and report['source_system_outcomes_independently_verified'] is False
            and report['commercial_readiness_established'] is False,
            'Acceptance report does not bind the exact measurement report')
    value = report['acceptance']
    _pinned(value, value[acceptance.PIN], acceptance.PIN, acceptance.FORMAT)
    _source(value, spec_pin, observed_pin)
    require(report['criteria_bytes_sha256'] == value['criteria_specification_bytes_sha256']
            and matrix.pin(value['criteria_specification_bytes_sha256']),
            'Retained acceptance criterion identity differs')
    for field, role, pin in (('assessment_report_sha256', 'assessment', assess.PIN),
                             ('evidence_custody_sha256', 'evidence_custody', custody.PIN)):
        item = measurement[role]
        require(value[field] == (item[pin] if item is not None else None),
                'Retained acceptance does not bind exact assessment or evidence report')
    rows = acceptance._rows(spec, spec_pin, value, 'occurrences')
    assess_rows = acceptance._rows(spec, spec_pin, measurement['assessment'], 'occurrences')
    covered = acceptance._evidence_coverage(spec, spec_pin, measurement['assessment'], measurement['evidence_custody'])
    for original in observations['occurrences']:
        ident = original['occurrence_id']
        row = rows[ident]['criteria_values']
        matrix.exact(row, acceptance.METRICS)
        require(all(item is None or type(item) is bool for item in row.values()),
                'Invalid retained criterion observation')
        a = assess_rows.get(ident)
        expected = {
            'assessor_qualified_success': acceptance._outcome(a),
            'complete_declared_cost': pilot._cost_total(original) is not None,
            'complete_declared_effort': pilot._effort_total(original) is not None,
            'assessment_evidence_byte_coverage': covered.get(ident),
            'either_critical_failure_declared': acceptance._critical(original, a),
            'reported_assessed_outcome_disagreement': acceptance._disagreement(
                a, 'reported_assessed_outcome_comparison', ('agrees', 'disagrees'), 'disagrees')}
        require(all(row[key] is item for key, item in expected.items()), 'Retained criterion observation differs')
        if value['matched_outcome_bridge_sha256'] is None:
            require(row['matched_outcome_criterion_met'] is None
                    and row['reported_matched_outcome_disagreement'] is None,
                    'Matched criterion requires retained source report')
    arms = value['arms']
    require(isinstance(arms, list) and len(arms) == len(spec['arms'])
            and value['frozen_occurrence_count'] == len(rows), 'Retained acceptance population differs')
    for arm, original in zip(spec['arms'], arms):
        require(original['arm_id'] == arm['arm_id'], 'Retained acceptance arm differs')
        chosen = [row['criteria_values'] for row in rows.values() if row['arm_id'] == arm['arm_id']]
        gates = original['criteria']
        require(isinstance(gates, list) and len(gates) == len(acceptance.METRICS),
                'Retained acceptance gate population differs')
        for name, gate in zip(acceptance.METRICS, gates):
            threshold = matrix.integer(gate['threshold_basis_points'], 0, 10000)
            require(gate == acceptance._gate([row[name] for row in chosen], name, threshold),
                    'Retained acceptance gate arithmetic differs')
        counts = {state: sum(gate['state'] == state for gate in gates) for state in acceptance.STATES}
        require(original['criterion_state_counts'] == counts
                and original['all_declared_criteria_met'] is (counts[acceptance.STATES[0]] == len(gates))
                and original['any_declared_criterion_not_met'] is (counts[acceptance.STATES[1]] > 0)
                and original['any_declared_criterion_unresolved'] is (counts[acceptance.STATES[2]] > 0)
                and original['reported_or_assessed_critical_failure_present'] is any(
                    row['either_critical_failure_declared'] is True for row in chosen)
                and original['deployment_approved'] is False, 'Retained acceptance summary differs')
    return value


def project(spec, spec_pin, measurement, measurement_pin, acceptance_report, acceptance_pin):
    pilot.validate(spec, spec_pin)
    observed = _validate_measurement(spec, spec_pin, measurement, measurement_pin)
    accepted_value = _validate_acceptance(spec, spec_pin, acceptance_report, acceptance_pin,
                                          measurement, measurement_pin, observed)
    a = measurement['assessment']
    evidence = measurement['evidence_custody']
    rows = []
    for i, original in enumerate(measurement['measurement']['arms']):
        assessed = a['arms'][i] if a is not None else None
        gates = accepted_value['arms'][i]
        rows.append({'arm_id': original['arm_id'], 'mode': original['mode'],
                     'frozen_occurrence_count': original['frozen_occurrence_count'],
                     'reported_outcome_counts': deepcopy(original['outcome_counts']),
                     'reported_safety_counts': deepcopy(original['safety_counts']),
                     'declared_total_human_minutes': deepcopy(original['declared_total_human_minutes']),
                     'declared_total_cost_microunits': deepcopy(original['declared_total_cost_microunits']),
                     'assessor_qualification_counts': deepcopy(assessed['quality_qualified_success_counts'])
                         if assessed is not None else None,
                     'declared_cost_per_assessor_qualified_success_microunits':
                         deepcopy(assessed['declared_cost_per_assessor_qualified_success_microunits'])
                         if assessed is not None else None,
                     'either_critical_failure_declared_count': sum(
                         row['arm_id'] == original['arm_id']
                         and row['criteria_values']['either_critical_failure_declared'] is True
                         for row in accepted_value['occurrences']),
                     'criteria': deepcopy(gates['criteria']), 'criterion_state_counts': deepcopy(gates['criterion_state_counts']),
                     'all_declared_criteria_met': gates['all_declared_criteria_met']})
    result = {'format': FORMAT, 'frozen_specification_sha256': spec_pin,
              'measurement_report_sha256': measurement_pin, 'acceptance_report_sha256': acceptance_pin,
              'study_id': spec['study_id'], 'currency': spec['currency'], 'arms': rows,
              'frozen_case_count': len(spec['cases']), 'frozen_occurrence_count': len(observed['occurrences']),
              'evidence_coverage': ({key: evidence[key] for key in ('distinct_declared_artifact_count',
                  'verified_artifact_count', 'declared_unavailable_artifact_count', 'declared_reference_count',
                  'verified_byte_reference_count', 'reused_reference_count')} if evidence is not None else None),
              'retained_reports_and_measurement_arithmetic_checked': True,
              'original_source_bytes_reproduced_in_this_view': False,
              'matched_cohort_report_reproduced_in_this_view': False,
              'source_system_outcomes_independently_verified': False,
              'commercial_readiness_established': False, 'actual_total_billing_verified': False,
              'roi_established': False, 'deployment_approved': False,
              'execution_authorized': False, 'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private review snapshot exceeds byte budget')
    return result
