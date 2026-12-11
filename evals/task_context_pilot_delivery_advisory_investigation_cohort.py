"""Reconcile a frozen roster of explicitly matched investigation outcomes.

The roster names exact protocols, task criteria, units and declared groups.
It is intentionally independent of filesystem clients. Callers must verify
each retained outcome against its original source. A missing case report
remains in the denominator. Descriptive summaries are not causal estimates.
"""
from collections import Counter
from copy import deepcopy
from datetime import date
from fractions import Fraction
from hashlib import sha256
import json
import re

from . import task_context_pilot_delivery_advisory_investigation_pair_delta as pair

SPEC = 'openworkgraph.delivery-advisory-investigation-cohort-spec.v1'
FORMAT = 'openworkgraph.delivery-advisory-investigation-cohort.v1'
PIN = 'advisory_investigation_cohort_sha256'
OUTCOME_FORMAT = 'openworkgraph.delivery-advisory-investigation-outcome.v1'
OUTCOME_PIN = 'advisory_investigation_outcome_sha256'
MAX_CASES = 128
MAX_GROUPS = 16
MAX_SPEC_BYTES = 256 * 1024
MAX_REPORT_BYTES = 2 * 1024 * 1024
ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z')
OPERATORS = ('at_most', 'at_least', 'equal')
STATES = ('report_not_retained', *pair.DISPOSITIONS)
FALSE_FIELDS = (
    'protocol_creation_time_independently_verified', 'selection_representativeness_verified',
    'chronology_independently_verified', 'historical_completeness_verified',
    'measurement_truth_verified', 'actual_task_execution_verified',
    'causal_effect_established', 'business_outcome_verified', 'roi_established',
    'production_deployment_approved', 'external_distribution_authorized', 'execution_authorized',
)
GROUP_KEYS = ('group_id', 'metric', 'unit', 'direction', 'minimum_improvement',
              'require_followup_threshold_met')
CASE_KEYS = ('case_id', 'group_id', 'investigation_plan_sha256', 'protocol_bytes_sha256',
             'task_id', 'task_sha256', 'criterion_id', 'operator', 'threshold')
require = pair.require


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode('ascii')


def digest(value):
    return sha256(canonical(value)).hexdigest()


def exact(value, keys):
    require(isinstance(value, dict) and set(value) == set(keys),
            'Unexpected exact cohort declaration fields')


def identifier(value):
    require(isinstance(value, str) and ID.fullmatch(value),
            'Expected bounded explicit local identifier')
    return value


def group(group_id, metric, unit, direction, minimum_improvement, *,
          require_followup_threshold_met=True):
    row = dict(group_id=group_id, metric=metric, unit=unit, direction=direction,
               minimum_improvement=minimum_improvement,
               require_followup_threshold_met=require_followup_threshold_met)
    _group(row)
    return row


def _group(row):
    exact(row, GROUP_KEYS)
    identifier(row['group_id'])
    identifier(row['metric'])
    require(row['unit'] in pair.UNITS and row['direction'] in pair.DIRECTIONS
            and type(row['require_followup_threshold_met']) is bool,
            'Explicit matched group metric, direction and threshold requirement required')
    pair.integer(row['minimum_improvement'], high=pair._limit(row['unit']))
    return row


def case(case_id, group_id, plan_pin, protocol_pin, task_id, task_pin,
         criterion_id, operator, threshold):
    row = dict(case_id=case_id, group_id=group_id,
               investigation_plan_sha256=plan_pin, protocol_bytes_sha256=protocol_pin,
               task_id=task_id, task_sha256=task_pin, criterion_id=criterion_id,
               operator=operator, threshold=threshold)
    _case(row)
    return row


def _case(row):
    exact(row, CASE_KEYS)
    for key in ('case_id', 'group_id', 'task_id', 'criterion_id'):
        identifier(row[key])
    for key in ('investigation_plan_sha256', 'protocol_bytes_sha256', 'task_sha256'):
        require(pair.pin(row[key]), 'Independent exact original plan, protocol and task pins required')
    require(row['operator'] in OPERATORS, 'Unsupported original criterion comparison')
    pair.integer(row['threshold'])
    return row


def specification(groups, cases):
    result = {'format': SPEC, 'groups': deepcopy(list(groups)), 'cases': deepcopy(list(cases))}
    validate(result)
    return result


def validate(value):
    exact(value, ('format', 'groups', 'cases'))
    require(value['format'] == SPEC and isinstance(value['groups'], list)
            and 1 <= len(value['groups']) <= MAX_GROUPS
            and isinstance(value['cases'], list) and 1 <= len(value['cases']) <= MAX_CASES,
            'Explicit bounded nonempty cohort group and case population required')
    groups = {}
    for row in value['groups']:
        _group(row)
        key = row['group_id']
        require(key.casefold() not in {name.casefold() for name in groups},
                'Duplicate declared cohort group identifier')
        groups[key] = row
    seen, identities, used = set(), set(), set()
    for row in value['cases']:
        _case(row)
        key = row['case_id'].casefold()
        identity = (row['investigation_plan_sha256'], row['protocol_bytes_sha256'],
                    row['task_id'], row['criterion_id'])
        require(key not in seen and identity not in identities
                and row['group_id'] in groups,
                'Duplicate case, duplicate exact original criterion, or unknown group')
        seen.add(key)
        identities.add(identity)
        used.add(row['group_id'])
        pair.integer(row['threshold'], high=pair._limit(groups[row['group_id']]['unit']))
    require(used == set(groups), 'Every declared cohort group must have a frozen case roster')
    require(len(canonical(value)) <= MAX_SPEC_BYTES, 'Cohort specification exceeds byte budget')
    return value


def _endpoint(value, original):
    exact(value, ('state', 'value', 'threshold_disposition', 'observation_artifact_bytes_sha256'))
    state = value['state']
    require(state in pair.ENDPOINT_STATES, 'Unknown declared observation endpoint')
    if state == 'report_unobserved':
        require(all(value[key] is None for key in ('value', 'threshold_disposition',
                                                  'observation_artifact_bytes_sha256')),
                'Unobserved report cannot carry a measurement')
        return None
    if state == 'observation_missing':
        require(value['value'] is None and value['threshold_disposition'] == 'missing_observation'
                and value['observation_artifact_bytes_sha256'] is None,
                'Missing observation must remain null')
    else:
        observed = pair.integer(value['value'], high=pair._limit(original['unit']))
        threshold, operator = original['threshold'], original['operator']
        met = observed <= threshold if operator == 'at_most' else observed >= threshold if operator == 'at_least' else observed == threshold
        require(value['threshold_disposition'] == ('threshold_met' if met else 'threshold_not_met')
                and pair.pin(value['observation_artifact_bytes_sha256']),
                'Declared endpoint threshold or retained artifact digest differs')
    return {'declared_observed_value': value['value'], 'disposition': value['threshold_disposition'],
            'observation_artifact_bytes_sha256': value['observation_artifact_bytes_sha256']}


def _snapshot(value):
    exact(value, ('snapshot_number', 'snapshot_id', 'declared_date',
                  'evidence_sha256', 'acceptance_sha256'))
    pair.integer(value['snapshot_number'], 1, 12)
    identifier(value['snapshot_id'])
    require(isinstance(value['declared_date'], str) and len(value['declared_date']) == 10
            and date.fromisoformat(value['declared_date']).isoformat() == value['declared_date'],
            'Expected canonical declared snapshot date')
    require(value['evidence_sha256'] is None or pair.pin(value['evidence_sha256']),
            'Invalid retained snapshot evidence pin')
    require(value['acceptance_sha256'] is None or (
        value['evidence_sha256'] is not None and pair.pin(value['acceptance_sha256'])),
        'Invalid retained snapshot acceptance pin')
    return value


def _endpoint_identity(header, row, name):
    task_evidence = row[name + '_task_evidence_sha256']
    state = row[name]['state']
    require((header['evidence_sha256'] is None and task_evidence is None
             and state == 'report_unobserved')
            or (header['evidence_sha256'] is not None and pair.pin(task_evidence)
                and state != 'report_unobserved'),
            'Retained task endpoint does not bind declared snapshot evidence')
    return digest(header), task_evidence


def _report(report, expected, original, group):
    require(isinstance(report, dict) and pair.pin(expected)
            and report.get(OUTCOME_PIN) == expected
            and digest({key: value for key, value in report.items() if key != OUTCOME_PIN}) == expected,
            'Independent retained matched outcome digest differs')
    require(report['format'] == OUTCOME_FORMAT
            and report['investigation_plan_sha256'] == original['investigation_plan_sha256']
            and report['protocol_bytes_sha256'] == original['protocol_bytes_sha256']
            and pair.pin(report['baseline_history_sha256']) and pair.pin(report['extended_history_sha256'])
            and report['exact_original_baseline_prefix_preserved'] is True
            and all(report.get(key) is False for key in FALSE_FIELDS)
            and type(report.get('resolved_original_action_count')) is int
            and report['resolved_original_action_count'] == 0,
            'Expected an unresolved matched outcome bound to the exact frozen protocol')
    rows = report['comparisons']
    require(isinstance(rows, list) and 1 <= len(rows) <= MAX_CASES
            and report['selected_criterion_count'] == len(rows),
            'Original matched outcome population differs')
    identities = [(row['task_id'], row['criterion_id']) for row in rows]
    require(len(set(identities)) == len(identities), 'Duplicate matched outcome criterion')
    found = [row for row in rows if (row['task_id'], row['criterion_id'])
             == (original['task_id'], original['criterion_id'])]
    require(len(found) == 1, 'Frozen cohort criterion not present in original matched report')
    row = found[0]
    criterion = row['original_criterion']
    require(row['task_sha256'] == original['task_sha256']
            and all(row[key] == group[key] for key in
                    ('unit', 'direction', 'minimum_improvement', 'require_followup_threshold_met'))
            and criterion['criterion_id'] == original['criterion_id']
            and criterion['metric'] == group['metric'] and criterion['unit'] == group['unit']
            and criterion['operator'] == original['operator'] and criterion['threshold'] == original['threshold']
            and row['actual_task_execution_verified'] is False,
            'Frozen cohort criterion definition differs from original matched outcome')
    baseline = _snapshot(report['baseline_snapshot'])
    followup = _snapshot(report['followup_snapshot'])
    require(baseline['snapshot_number'] < followup['snapshot_number']
            and baseline['snapshot_id'].casefold() != followup['snapshot_id'].casefold()
            and baseline['declared_date'] <= followup['declared_date'],
            'Matched outcome endpoint declarations differ')
    baseline_pin, baseline_task_pin = _endpoint_identity(baseline, row, 'baseline')
    followup_pin, followup_task_pin = _endpoint_identity(followup, row, 'followup')
    expected_pair = pair.compare(_endpoint(row['baseline'], criterion),
                                 _endpoint(row['followup'], criterion), group['unit'],
                                 group['direction'], group['minimum_improvement'],
                                 group['require_followup_threshold_met'])
    require(all(row[key] == item for key, item in expected_pair.items()),
            'Retained matched outcome arithmetic or missingness differs')
    return {
        **deepcopy(original), 'outcome_report_sha256': expected,
        'baseline_history_sha256': report['baseline_history_sha256'],
        'extended_history_sha256': report['extended_history_sha256'],
        'baseline_snapshot_sha256': baseline_pin, 'followup_snapshot_sha256': followup_pin,
        'baseline_task_evidence_sha256': baseline_task_pin,
        'followup_task_evidence_sha256': followup_task_pin,
        'matched_comparison_sha256': digest(row), **expected_pair,
    }


def _missing(original, group):
    return {
        **deepcopy(original), 'outcome_report_sha256': None,
        'baseline_history_sha256': None, 'extended_history_sha256': None,
        'baseline_snapshot_sha256': None, 'followup_snapshot_sha256': None,
        'baseline_task_evidence_sha256': None, 'followup_task_evidence_sha256': None,
        'matched_comparison_sha256': None, 'unit': group['unit'],
        'direction': group['direction'], 'minimum_improvement': group['minimum_improvement'],
        'require_followup_threshold_met': group['require_followup_threshold_met'],
        'baseline': None, 'followup': None, 'pair_comparable': False,
        'followup_minus_baseline': None, 'directional_improvement': None,
        'minimum_improvement_met': None, 'followup_threshold_met': None,
        'same_observation_artifact_bytes': None, 'disposition': STATES[0],
        'measurement_truth_verified': False, 'causal_effect_established': False,
    }


def _ratio(numerator, denominator):
    if denominator == 0:
        return None
    result = Fraction(numerator, denominator)
    return {'numerator': result.numerator, 'denominator': result.denominator}


def _summary(group, rows):
    counts = dict.fromkeys(STATES, 0)
    counts.update(Counter(row['disposition'] for row in rows))
    comparable = [row for row in rows if row['pair_comparable']]
    changes = sorted(row['directional_improvement'] for row in comparable)
    n = len(changes)
    endpoint_counts = {}
    for endpoint in ('baseline', 'followup'):
        states = dict.fromkeys(('report_not_retained', *pair.ENDPOINT_STATES), 0)
        states.update(Counter('report_not_retained' if row[endpoint] is None
                              else row[endpoint]['state'] for row in rows))
        endpoint_counts[endpoint] = states
    artifact_cases = {}
    for row in rows:
        for endpoint in ('baseline', 'followup'):
            value = row[endpoint]
            if value is not None and value['observation_artifact_bytes_sha256'] is not None:
                artifact_cases.setdefault(value['observation_artifact_bytes_sha256'], set()).add(row['case_id'])
    repeated = sorted(pin for pin, cases in artifact_cases.items() if len(cases) > 1)
    successes = counts['declared_change_criterion_met']
    require(len(rows) == sum(counts.values()) and n == len(rows) - counts[STATES[0]] - counts['not_comparable'],
            'Frozen case population does not reconcile')
    median = None if not n else _ratio(changes[n // 2], 1) if n % 2 else _ratio(
        changes[n // 2 - 1] + changes[n // 2], 2)
    return {
        **deepcopy(group), 'declared_case_count': len(rows),
        'retained_report_count': len(rows) - counts[STATES[0]],
        'comparable_case_count': n, 'noncomparable_case_count': len(rows) - n,
        'disposition_counts': counts, 'endpoint_state_counts': endpoint_counts,
        'declared_success_fraction_all_frozen_cases': _ratio(successes, len(rows)),
        'declared_success_fraction_comparable_cases_only': _ratio(successes, n),
        'unresolved_case_count': counts[STATES[0]] + counts['not_comparable'],
        'directional_improvement_descriptive': {
            'denominator_comparable_cases': n,
            'sum': sum(changes) if n else None,
            'minimum': changes[0] if n else None, 'maximum': changes[-1] if n else None,
            'mean': _ratio(sum(changes), n), 'median': median,
            'positive_count': sum(change > 0 for change in changes),
            'zero_count': sum(change == 0 for change in changes),
            'negative_count': sum(change < 0 for change in changes),
        },
        'same_observation_artifact_pair_count': sum(row['same_observation_artifact_bytes'] is True for row in rows),
        'cross_case_reused_observation_artifact_count': len(repeated),
        'cross_case_reused_observation_artifact_sha256': repeated,
        'all_frozen_cases_comparable': n == len(rows),
        'all_frozen_declared_change_criteria_met': successes == len(rows),
        'case_independence_verified': False, 'causal_effect_established': False,
    }


def project(value, specification_pin, retained):
    """Retained is an explicit mapping case_id -> (verified report, independent pin).

    Omitted case keys are not inferred failures or zero-valued measurements.
    The roster and every group denominator remain fixed. No combined mean
    across metric groups or units is produced.
    """
    validate(value)
    require(pair.pin(specification_pin) and digest(value) == specification_pin,
            'Independent exact frozen cohort specification required')
    require(isinstance(retained, dict)
            and set(retained) <= {row['case_id'] for row in value['cases']},
            'Unknown retained outcome case')
    groups = {row['group_id']: row for row in value['groups']}
    results = []
    observed_identities = set()
    for row in value['cases']:
        group = groups[row['group_id']]
        if row['case_id'] in retained:
            source = retained[row['case_id']]
            require(isinstance(source, (tuple, list)) and len(source) == 2,
                    'Explicit verified outcome report and independent pin required')
            result = _report(*source, row, group)
            identity = (result['investigation_plan_sha256'], result['baseline_snapshot_sha256'],
                        result['followup_snapshot_sha256'], result['task_id'], result['criterion_id'])
            require(identity not in observed_identities,
                    'Same exact retained matched endpoint pair cannot be counted twice')
            observed_identities.add(identity)
        else:
            result = _missing(row, group)
        results.append(result)
    summaries = [_summary(group, [row for row in results if row['group_id'] == key])
                 for key, group in groups.items()]
    result = {
        'format': FORMAT, 'cohort_specification_sha256': specification_pin,
        'declared_case_count': len(results), 'group_count': len(summaries),
        'retained_report_case_count': len(retained),
        'missing_report_case_count': len(results) - len(retained),
        'comparable_case_count': sum(row['pair_comparable'] for row in results),
        'groups': summaries, 'cases': results,
        'all_frozen_cases_comparable': all(row['all_frozen_cases_comparable'] for row in summaries),
        'all_frozen_declared_change_criteria_met': all(
            row['all_frozen_declared_change_criteria_met'] for row in summaries),
        'cross_group_numeric_aggregation_performed': False,
        'case_independence_verified': False,
        **dict.fromkeys(FALSE_FIELDS, False), 'resolved_original_action_count': 0,
        'interpretation': ('Explicit selected matched local outcomes only. Missing reports and missing '
                           'measurements remain in frozen denominators. Descriptive rational values '
                           'are not statistical estimates of causal effects, real business value or ROI. '
                           'Distinct case labels and artifact digests do not establish independence.'),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT_BYTES, 'Cohort report exceeds private byte budget')
    return result
