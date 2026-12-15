"""Descriptive matched control/intervention comparisons of frozen cohort cases.

An explicit protocol pairs each selected control with exactly one
intervention case, for a common metric and unit. No case is automatically
matched or imputed. An exact roster and protocol digest does not establish
random assignment, timing, independence, causal effect or business ROI.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_investigation_cohort as cohort
from . import task_context_pilot_delivery_advisory_investigation_pair_delta as pair

PROTOCOL = 'openworkgraph.delivery-advisory-investigation-matched-control-protocol.v1'
FORMAT = 'openworkgraph.delivery-advisory-investigation-matched-control.v1'
PIN = 'advisory_investigation_matched_control_sha256'
MAX_PAIRS = cohort.MAX_CASES // 2
MAX_PROTOCOL_BYTES = 128 * 1024
MAX_REPORT_BYTES = 2 * 1024 * 1024
DISPOSITIONS = ('not_comparable', 'incremental_improvement_not_met',
                'intervention_criterion_not_met', 'declared_incremental_criterion_met')
PAIR_KEYS = ('pair_id', 'control_case_id', 'intervention_case_id')
PROTOCOL_KEYS = ('format', 'cohort_specification_sha256', 'control_group_id',
                 'intervention_group_id', 'minimum_incremental_improvement',
                 'require_intervention_criterion_met', 'pairs')
require = cohort.require
canonical = cohort.canonical
digest = cohort.digest
exact = cohort.exact


def match(pair_id, control_case_id, intervention_case_id):
    row = {'pair_id': pair_id, 'control_case_id': control_case_id,
           'intervention_case_id': intervention_case_id}
    _match(row)
    return row


def _match(row):
    exact(row, PAIR_KEYS)
    for value in row.values():
        cohort.identifier(value)
    require(row['control_case_id'] != row['intervention_case_id'],
            'A case cannot be its own control')
    return row


def _groups(spec, control, intervention):
    available = {row['group_id']: row for row in spec['groups']}
    require(control in available and intervention in available and control != intervention,
            'Explicit distinct frozen control and intervention groups required')
    left, right = available[control], available[intervention]
    require(all(left[key] == right[key] for key in cohort.GROUP_KEYS if key != 'group_id'),
            'Control and intervention groups require identical declared metric semantics')
    return left, right


def protocol(spec, spec_pin, control_group_id, intervention_group_id, pairs, *,
             minimum_incremental_improvement=0, require_intervention_criterion_met=True):
    cohort.validate(spec)
    require(pair.pin(spec_pin) and digest(spec) == spec_pin,
            'Independent exact frozen cohort specification required')
    result = {
        'format': PROTOCOL, 'cohort_specification_sha256': spec_pin,
        'control_group_id': control_group_id, 'intervention_group_id': intervention_group_id,
        'minimum_incremental_improvement': minimum_incremental_improvement,
        'require_intervention_criterion_met': require_intervention_criterion_met,
        'pairs': deepcopy(list(pairs)),
    }
    validate(spec, spec_pin, result)
    return result


def validate(spec, spec_pin, value):
    cohort.validate(spec)
    exact(value, PROTOCOL_KEYS)
    require(pair.pin(spec_pin) and digest(spec) == spec_pin
            and value['format'] == PROTOCOL and value['cohort_specification_sha256'] == spec_pin,
            'Matched control protocol must bind the exact frozen cohort specification')
    left, right = _groups(spec, value['control_group_id'], value['intervention_group_id'])
    pair.integer(value['minimum_incremental_improvement'], high=2 * pair._limit(left['unit']))
    require(type(value['require_intervention_criterion_met']) is bool,
            'Explicit intervention criterion requirement needed')
    rows = value['pairs']
    require(isinstance(rows, list) and 1 <= len(rows) <= MAX_PAIRS,
            'Explicit bounded matched control population required')
    cases = {row['case_id']: row for row in spec['cases']}
    seen = set()
    controls = set()
    interventions = set()
    for row in rows:
        _match(row)
        name, control, intervention = (row[key] for key in PAIR_KEYS)
        require(name.casefold() not in seen and control not in controls
                and intervention not in interventions and control in cases and intervention in cases
                and cases[control]['group_id'] == left['group_id']
                and cases[intervention]['group_id'] == right['group_id'],
                'Invalid or duplicate exact matched case assignment')
        a, b = cases[control], cases[intervention]
        require(a['operator'] == b['operator'] and a['threshold'] == b['threshold'],
                'Matched cases require identical original criterion threshold and operator')
        seen.add(name.casefold())
        controls.add(control)
        interventions.add(intervention)
    require(controls == {row['case_id'] for row in spec['cases'] if row['group_id'] == left['group_id']}
            and interventions == {row['case_id'] for row in spec['cases'] if row['group_id'] == right['group_id']},
            'Matched protocol must represent every frozen case in both selected groups')
    require(len(canonical(value)) <= MAX_PROTOCOL_BYTES, 'Matched control protocol exceeds byte budget')
    return value


def _source(spec, spec_pin, report, expected):
    require(isinstance(report, dict) and pair.pin(expected)
            and report.get(cohort.PIN) == expected
            and digest({key: value for key, value in report.items() if key != cohort.PIN}) == expected,
            'Independent retained cohort digest differs')
    require(report['format'] == cohort.FORMAT
            and report['cohort_specification_sha256'] == spec_pin
            and report['declared_case_count'] == len(spec['cases'])
            and report['group_count'] == len(spec['groups'])
            and all(report.get(key) is False for key in (
                *cohort.FALSE_FIELDS, 'case_independence_verified',
                'cross_group_numeric_aggregation_performed'))
            and type(report.get('resolved_original_action_count')) is int
            and report['resolved_original_action_count'] == 0,
            'Expected an unresolved cohort report for the exact frozen roster')
    rows = report['cases']
    require(isinstance(rows, list) and len(rows) == len(spec['cases']),
            'Original frozen cohort case population differs')
    groups = {row['group_id']: row for row in spec['groups']}
    retained = comparable = 0
    identities = set()
    for original, row in zip(spec['cases'], rows):
        require(all(row[key] == original[key] for key in cohort.CASE_KEYS),
                'Retained cohort case identity differs from original roster')
        group = groups[original['group_id']]
        if row['outcome_report_sha256'] is None:
            require(row == cohort._missing(original, group),
                    'Missing cohort report must retain exact null observation fields')
            continue
        require(all(pair.pin(row[key]) for key in (
            'outcome_report_sha256', 'baseline_history_sha256', 'extended_history_sha256',
            'baseline_snapshot_sha256', 'followup_snapshot_sha256',
            'matched_comparison_sha256')),
            'Retained cohort case lacks exact source pins')
        require(row['baseline_snapshot_sha256'] != row['followup_snapshot_sha256']
                and all((row[name]['state'] == 'report_unobserved'
                         and row[name + '_task_evidence_sha256'] is None)
                        or (row[name]['state'] != 'report_unobserved'
                            and pair.pin(row[name + '_task_evidence_sha256']))
                        for name in ('baseline', 'followup')),
                'Retained cohort task endpoint provenance differs')
        identity = (row['investigation_plan_sha256'], row['baseline_snapshot_sha256'],
                    row['followup_snapshot_sha256'], row['task_id'], row['criterion_id'])
        require(identity not in identities, 'Duplicate original retained endpoint pair')
        identities.add(identity)
        criterion = {**group, 'operator': original['operator'], 'threshold': original['threshold']}
        recomputed = pair.compare(cohort._endpoint(row['baseline'], criterion),
                                  cohort._endpoint(row['followup'], criterion), group['unit'],
                                  group['direction'], group['minimum_improvement'],
                                  group['require_followup_threshold_met'])
        require(all(type(row[key]) is type(item) and row[key] == item
                    for key, item in recomputed.items()),
                'Retained cohort case arithmetic or categorical observations differ')
        retained += 1
        comparable += row['pair_comparable']
    summaries = [cohort._summary(group, [row for row in rows if row['group_id'] == group['group_id']])
                 for group in spec['groups']]
    require(report['groups'] == summaries
            and report['retained_report_case_count'] == retained
            and report['missing_report_case_count'] == len(rows) - retained
            and report['comparable_case_count'] == comparable
            and report['all_frozen_cases_comparable'] is all(
                row['all_frozen_cases_comparable'] for row in summaries)
            and report['all_frozen_declared_change_criteria_met'] is all(
                row['all_frozen_declared_change_criteria_met'] for row in summaries),
            'Retained cohort population or summary differs')
    return {row['case_id']: row for row in rows}


def _arm(row):
    return {key: deepcopy(row[key]) for key in (
        'case_id', 'group_id', 'investigation_plan_sha256', 'protocol_bytes_sha256',
        'task_id', 'task_sha256', 'criterion_id', 'outcome_report_sha256',
        'baseline_history_sha256', 'extended_history_sha256', 'matched_comparison_sha256',
        'baseline_snapshot_sha256', 'followup_snapshot_sha256',
        'baseline_task_evidence_sha256', 'followup_task_evidence_sha256',
        'baseline', 'followup', 'pair_comparable', 'directional_improvement', 'disposition')}


def _artifact_pins(row):
    return {row[key]['observation_artifact_bytes_sha256'] for key in ('baseline', 'followup')
            if row[key] is not None and row[key]['observation_artifact_bytes_sha256'] is not None}


def _history_pins(row):
    return {row[key] for key in ('baseline_history_sha256', 'extended_history_sha256')
            if row[key] is not None}


def _pair(original, left, right, value):
    comparable = left['pair_comparable'] and right['pair_comparable']
    increment = threshold_met = intervention_met = None
    if not comparable:
        disposition = DISPOSITIONS[0]
    else:
        increment = right['directional_improvement'] - left['directional_improvement']
        threshold_met = increment >= value['minimum_incremental_improvement']
        intervention_met = right['disposition'] == 'declared_change_criterion_met'
        disposition = (DISPOSITIONS[1] if not threshold_met else DISPOSITIONS[2]
                       if value['require_intervention_criterion_met'] and not intervention_met
                       else DISPOSITIONS[3])
    return {
        **deepcopy(original), 'control': _arm(left), 'intervention': _arm(right),
        'both_arms_comparable': comparable,
        'intervention_minus_control_directional_improvement': increment,
        'minimum_incremental_improvement_met': threshold_met,
        'intervention_declared_change_criterion_met': intervention_met,
        'shared_observation_artifact_sha256': sorted(_artifact_pins(left) & _artifact_pins(right)),
        'shared_history_sha256': sorted(_history_pins(left) & _history_pins(right)),
        'same_declared_investigation_plan': (
            left['investigation_plan_sha256'] == right['investigation_plan_sha256']),
        'disposition': disposition,
        'case_independence_verified': False, 'causal_effect_established': False,
    }


def _descriptive(rows):
    observed = sorted(row['intervention_minus_control_directional_improvement'] for row in rows
                      if row['both_arms_comparable'])
    n = len(observed)
    median = None if not n else cohort._ratio(observed[n // 2], 1) if n % 2 else cohort._ratio(
        observed[n // 2 - 1] + observed[n // 2], 2)
    return {
        'denominator_comparable_pairs': n,
        'sum': sum(observed) if n else None,
        'minimum': observed[0] if n else None, 'maximum': observed[-1] if n else None,
        'mean': cohort._ratio(sum(observed), n), 'median': median,
        'positive_count': sum(change > 0 for change in observed),
        'zero_count': sum(change == 0 for change in observed),
        'negative_count': sum(change < 0 for change in observed),
    }


def compare(spec, spec_pin, report, report_pin, value, protocol_pin):
    """Compare exact declared directional changes in explicitly matched arms."""
    validate(spec, spec_pin, value)
    require(pair.pin(protocol_pin) and digest(value) == protocol_pin,
            'Independent exact matched control protocol digest required')
    cases = _source(spec, spec_pin, report, report_pin)
    left_group, right_group = _groups(spec, value['control_group_id'], value['intervention_group_id'])
    rows = [_pair(row, cases[row['control_case_id']], cases[row['intervention_case_id']], value)
            for row in value['pairs']]
    counts = dict.fromkeys(DISPOSITIONS, 0)
    counts.update(Counter(row['disposition'] for row in rows))
    comparable = sum(row['both_arms_comparable'] for row in rows)
    missing = len(rows) - comparable
    success = counts[DISPOSITIONS[-1]]
    require(missing == counts[DISPOSITIONS[0]] and sum(counts.values()) == len(rows),
            'Matched pair denominator differs')
    arm_states = {'control': dict.fromkeys(cohort.STATES, 0),
                  'intervention': dict.fromkeys(cohort.STATES, 0)}
    for arm, states in arm_states.items():
        states.update(Counter(row[arm]['disposition'] for row in rows))
    cross_pair_artifacts = {}
    for row in rows:
        for arm in ('control', 'intervention'):
            for artifact_pin in _artifact_pins(row[arm]):
                cross_pair_artifacts.setdefault(artifact_pin, set()).add(row['pair_id'])
    reused = sorted(pin for pin, pairs in cross_pair_artifacts.items() if len(pairs) > 1)
    result = {
        'format': FORMAT, 'cohort_specification_sha256': spec_pin,
        'cohort_report_sha256': report_pin, 'matched_control_protocol_sha256': protocol_pin,
        'control_group_id': left_group['group_id'], 'intervention_group_id': right_group['group_id'],
        'metric': left_group['metric'], 'unit': left_group['unit'],
        'direction': left_group['direction'],
        'minimum_incremental_improvement': value['minimum_incremental_improvement'],
        'require_intervention_criterion_met': value['require_intervention_criterion_met'],
        'frozen_pair_count': len(rows), 'comparable_pair_count': comparable,
        'noncomparable_pair_count': missing, 'disposition_counts': counts,
        'arm_case_disposition_counts': arm_states,
        'declared_incremental_success_fraction_all_frozen_pairs': cohort._ratio(success, len(rows)),
        'declared_incremental_success_fraction_comparable_pairs_only': cohort._ratio(success, comparable),
        'unresolved_pair_success_sensitivity_bounds': {
            'lower_if_no_unresolved_pair_met_criterion': cohort._ratio(success, len(rows)),
            'upper_if_every_unresolved_pair_met_criterion': cohort._ratio(success + missing, len(rows)),
            'not_a_statistical_confidence_interval': True,
        },
        'directional_increment_descriptive': _descriptive(rows),
        'pairs_sharing_observation_artifacts_count': sum(bool(row['shared_observation_artifact_sha256']) for row in rows),
        'pairs_sharing_history_count': sum(bool(row['shared_history_sha256']) for row in rows),
        'cross_pair_reused_observation_artifact_count': len(reused),
        'cross_pair_reused_observation_artifact_sha256': reused,
        'all_frozen_pairs_comparable': comparable == len(rows),
        'all_frozen_declared_incremental_criteria_met': success == len(rows),
        'pairs': rows,
        'case_independence_verified': False, 'random_assignment_verified': False,
        'matching_quality_verified': False, 'parallel_trends_established': False,
        'statistical_inference_performed': False, 'causal_effect_established': False,
        **dict.fromkeys(cohort.FALSE_FIELDS, False), 'resolved_original_action_count': 0,
        'interpretation': ('Arithmetic difference of explicitly retained directional changes only. '
                           'Missing pairs are not imputed. Sensitivity bounds describe possible '
                           'criterion fractions under extreme unresolved-pair assumptions, not '
                           'confidence intervals. No assignment, independence, parallel trends, '
                           'causal effect, business value or ROI has been established.'),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT_BYTES, 'Matched control report exceeds byte budget')
    return result
