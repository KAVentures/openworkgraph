"""Compare explicit matched criteria against a preserved investigation baseline.

The protocol binds a complete retained baseline history, exact criterion
identities, a declared direction and minimum improvement, and a named
future endpoint. The extended history must preserve every original
baseline snapshot and transition. No trusted timestamp, real experiment,
causal effect, ROI or successful implementation is inferred.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_investigation_plan as planning
from . import task_context_pilot_delivery_advisory_investigation_history as history
from . import task_context_pilot_delivery_advisory_investigation_history_query as query
from . import task_context_pilot_delivery_advisory_investigation_pair_delta as pair

PROTOCOL = 'openworkgraph.delivery-advisory-investigation-outcome-protocol.v1'
FORMAT = 'openworkgraph.delivery-advisory-investigation-outcome.v1'
PIN = 'advisory_investigation_outcome_sha256'
MAX_SELECTION = 128
MAX_PROTOCOL = 256 * 1024
MAX_REPORT = 2 * 1024 * 1024
SELECTOR_KEYS = ('task_id', 'criterion_id', 'direction', 'minimum_improvement',
                 'require_followup_threshold_met')
PROTOCOL_KEYS = ('format', 'investigation_plan_sha256', 'baseline_history_sha256',
                 'baseline_snapshot_number', 'baseline_snapshot_sha256',
                 'followup_snapshot_number', 'followup_snapshot_id', 'selected_criteria')
require = planning.require
digest = planning.digest
canonical = planning.canonical
exact = planning.exact


def selector(task_id, criterion_id, direction, minimum_improvement, *,
             require_followup_threshold_met=True):
    row = {
        'task_id': task_id, 'criterion_id': criterion_id, 'direction': direction,
        'minimum_improvement': minimum_improvement,
        'require_followup_threshold_met': require_followup_threshold_met,
    }
    _selector(row)
    return row


def _selector(row):
    exact(row, SELECTOR_KEYS)
    planning.identifier(row['task_id'])
    planning.identifier(row['criterion_id'])
    require(row['direction'] in pair.DIRECTIONS
            and type(row['require_followup_threshold_met']) is bool,
            'Explicit matched direction and threshold requirement required')
    planning.integer(row['minimum_improvement'])
    return row


def _criteria(report):
    result = {}
    for task in report['task_histories']:
        original = None
        for change in task['transitions']:
            rows = change['criterion_changes']
            current = [{key: row[key] for key in planning.CRITERION_KEYS} for row in rows]
            require(len(current) == task['criterion_count'],
                    'Original task criterion population differs')
            if original is None:
                original = current
            else:
                require(current == original, 'Original criterion identity changed within frozen history')
        for criterion in original:
            planning._criterion(criterion)
            key = (task['task_id'], criterion['criterion_id'])
            require(key not in result, 'Duplicate original task criterion identity')
            result[key] = (task, criterion)
    return result


def _selection(baseline, selectors):
    require(isinstance(selectors, (tuple, list)) and 1 <= len(selectors) <= MAX_SELECTION,
            'Explicit bounded matched original criterion population required')
    available = _criteria(baseline)
    seen = set()
    rows = []
    for row in selectors:
        _selector(row)
        key = (row['task_id'], row['criterion_id'])
        require(key in available and key not in seen,
                'Unknown or duplicate original matched criterion selector')
        seen.add(key)
        task, criterion = available[key]
        planning.integer(row['minimum_improvement'],
                         high=10000 if criterion['unit'] == 'basis_points' else planning.MAX_METRIC)
        rows.append({
            **deepcopy(row), 'task_sha256': task['task_sha256'],
            'original_criterion': deepcopy(criterion),
            'original_proposal_numbers': list(task['original_proposal_numbers']),
        })
    return rows


def protocol(baseline, expected, selectors, followup_snapshot_id, *, followup_snapshot_number=None):
    """Freeze exact criteria against the last retained baseline snapshot."""
    query._source(baseline, expected)
    planning.identifier(followup_snapshot_id)
    count = baseline['snapshot_count']
    number = count + 1 if followup_snapshot_number is None else followup_snapshot_number
    planning.integer(number, count + 1, history.MAX_SNAPSHOTS)
    require(followup_snapshot_id.casefold() not in {
        row['snapshot_id'].casefold() for row in baseline['snapshots']},
        'Follow-up snapshot label must not occur in the original baseline')
    rows = _selection(baseline, selectors)
    result = {
        'format': PROTOCOL, 'investigation_plan_sha256': baseline['investigation_plan_sha256'],
        'baseline_history_sha256': expected, 'baseline_snapshot_number': count,
        'baseline_snapshot_sha256': digest(baseline['snapshots'][-1]),
        'followup_snapshot_number': number, 'followup_snapshot_id': followup_snapshot_id,
        'selected_criteria': rows,
    }
    require(len(canonical(result)) <= MAX_PROTOCOL, 'Matched comparison protocol exceeds byte budget')
    return result


def validate(baseline, expected, value, protocol_pin):
    exact(value, PROTOCOL_KEYS)
    require(planning.pin(protocol_pin) and digest(value) == protocol_pin
            and len(canonical(value)) <= MAX_PROTOCOL,
            'Independent exact matched comparison protocol required')
    require(isinstance(value['selected_criteria'], list)
            and 1 <= len(value['selected_criteria']) <= MAX_SELECTION,
            'Explicit matched criterion population required')
    rows = []
    for row in value['selected_criteria']:
        exact(row, (*SELECTOR_KEYS, 'task_sha256', 'original_criterion', 'original_proposal_numbers'))
        rows.append({key: row[key] for key in SELECTOR_KEYS})
    recomputed = protocol(baseline, expected, rows, value['followup_snapshot_id'],
                          followup_snapshot_number=value['followup_snapshot_number'])
    require(recomputed == value, 'Original matched comparison protocol correspondence differs')
    return value


def _prefix(baseline, extended):
    count = baseline['snapshot_count']
    require(extended['investigation_plan_sha256'] == baseline['investigation_plan_sha256']
            and extended['snapshot_count'] > count
            and extended['snapshots'][:count] == baseline['snapshots']
            and extended['transitions'][:count - 1] == baseline['transitions']
            and extended['task_count'] == baseline['task_count'],
            'Extended history does not preserve exact original baseline prefix')
    for old, new in zip(baseline['task_histories'], extended['task_histories']):
        for key in ('task_id', 'task_sha256', 'original_proposal_numbers',
                    'required_artifact_count', 'criterion_count'):
            require(old[key] == new[key], 'Extended history changed frozen original task identity')
        require(new['snapshots'][:count] == old['snapshots']
                and new['transitions'][:count - 1] == old['transitions'],
                'Extended history changed original task baseline observations')
    return count


def _endpoint(task, criterion, number):
    # Every comparison uses the exact last-side observation of an adjacent
    # transition. The first snapshot is available as the first before-side.
    if number == 1:
        row = task['transitions'][0]
        side = 'before'
    else:
        row = task['transitions'][number - 2]
        side = 'after'
    candidates = [value for value in row['criterion_changes']
                  if value['criterion_id'] == criterion['criterion_id']]
    require(len(candidates) == 1, 'Expected one original criterion at declared snapshot')
    value = candidates[0]
    require(all(value[key] == criterion[key] for key in planning.CRITERION_KEYS),
            'Matched original criterion definition changed')
    endpoint = history._criterion(criterion, None if value[side] is None else {
        **criterion, **value[side], 'measurement_truth_verified': False,
    })
    return endpoint


def _counts(categories, rows):
    counts = dict.fromkeys(categories, 0)
    counts.update(Counter(rows))
    return counts


def compare(baseline, baseline_pin, extended, extended_pin, value, protocol_pin):
    """Compare only the explicitly selected matched endpoints of a frozen protocol."""
    validate(baseline, baseline_pin, value, protocol_pin)
    query._source(extended, extended_pin)
    count = _prefix(baseline, extended)
    number = value['followup_snapshot_number']
    require(count < number <= extended['snapshot_count']
            and extended['snapshots'][number - 1]['snapshot_id'] == value['followup_snapshot_id'],
            'Extended history does not contain the exact declared follow-up endpoint')
    before_index, after_index = _criteria(baseline), _criteria(extended)
    require(set(before_index) == set(after_index),
            'Extended history changed the frozen original criterion population')
    rows = []
    for selection in value['selected_criteria']:
        key = (selection['task_id'], selection['criterion_id'])
        old, original = before_index[key]
        new, current = after_index[key]
        require(original == current == selection['original_criterion']
                and old['task_sha256'] == new['task_sha256'] == selection['task_sha256'],
                'Original matched criterion or task identity differs')
        result = pair.compare(_endpoint(old, original, count),
                              _endpoint(new, original, number),
                              original['unit'], selection['direction'],
                              selection['minimum_improvement'],
                              selection['require_followup_threshold_met'])
        rows.append({
            **deepcopy(selection), **result,
            'baseline_task_evidence_sha256': (
                old['snapshots'][count - 1]['evidence']['task_evidence_sha256']
                if old['snapshots'][count - 1]['evidence'] is not None else None),
            'followup_task_evidence_sha256': (
                new['snapshots'][number - 1]['evidence']['task_evidence_sha256']
                if new['snapshots'][number - 1]['evidence'] is not None else None),
            'actual_task_execution_verified': False,
        })
    comparable = sum(row['pair_comparable'] for row in rows)
    dispositions = _counts(pair.DISPOSITIONS, [row['disposition'] for row in rows])
    baseline_counts = _counts(pair.ENDPOINT_STATES, [row['baseline']['state'] for row in rows])
    followup_counts = _counts(pair.ENDPOINT_STATES, [row['followup']['state'] for row in rows])
    require(sum(dispositions.values()) == sum(baseline_counts.values())
            == sum(followup_counts.values()) == len(rows)
            and comparable == len(rows) - dispositions['not_comparable'],
            'Matched comparison population does not reconcile')
    result = {
        'format': FORMAT, 'investigation_plan_sha256': value['investigation_plan_sha256'],
        'baseline_history_sha256': baseline_pin, 'extended_history_sha256': extended_pin,
        'protocol_bytes_sha256': protocol_pin,
        'baseline_snapshot': deepcopy(baseline['snapshots'][-1]),
        'followup_snapshot': deepcopy(extended['snapshots'][number - 1]),
        'exact_original_baseline_prefix_preserved': True,
        'selected_criterion_count': len(rows), 'comparable_criterion_count': comparable,
        'noncomparable_criterion_count': len(rows) - comparable,
        'baseline_endpoint_state_counts': baseline_counts,
        'followup_endpoint_state_counts': followup_counts,
        'disposition_counts': dispositions,
        'all_selected_pairs_comparable': comparable == len(rows),
        'all_selected_declared_change_criteria_met': (
            dispositions['declared_change_criterion_met'] == len(rows)),
        'same_observation_artifact_pair_count': sum(
            row['same_observation_artifact_bytes'] is True for row in rows),
        'comparisons': rows,
        'protocol_creation_time_independently_verified': False,
        'selection_representativeness_verified': False,
        'chronology_independently_verified': False, 'historical_completeness_verified': False,
        'measurement_truth_verified': False, 'actual_task_execution_verified': False,
        'causal_effect_established': False, 'business_outcome_verified': False,
        'roi_established': False, 'production_deployment_approved': False,
        'external_distribution_authorized': False, 'execution_authorized': False,
        'resolved_original_action_count': 0,
        'interpretation': ('Matched declared criterion observations from an exact retained baseline '
                           'and explicitly named later snapshot. Missing observations are never '
                           'imputed. Different units are not aggregated. An independently retained '
                           'protocol digest does not establish when the protocol was created, '
                           'representativeness, actual execution, causal effect or business ROI.'),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT, 'Matched comparison report exceeds byte budget')
    return result
