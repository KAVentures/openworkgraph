"""Deterministic private follow-up inventory for an exact retained pilot history.

A review item is not a task execution instruction. The original observations,
gate dispositions and historical adverse declarations are never amended here.
No evidence is sent outside the local operator's environment.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_customer_pilot_continuity as continuity
from . import task_context_pilot_delivery_advisory_customer_pilot_acceptance as acceptance
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-followup.v1'
PIN = 'advisory_customer_pilot_followup_sha256'
MAX_BYTES = 16 * 1024 * 1024
MAX_ITEMS = 4096
KINDS = ('historical_adverse', 'current_adverse', 'current_unknown',
         'criterion_gate', 'arm_review_gap', 'study_review_gap')
PRIORITIES = ('critical_safety_review', 'adverse_history_review', 'declared_gate_review',
              'missing_information_review', 'retained_coverage_review')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _item(source, kind, priority, subject, detail):
    require(kind in KINDS and priority in PRIORITIES, 'Invalid follow-up category')
    identity = {'source': source, 'kind': kind, 'subject': subject}
    return {'item_id': digest(identity), 'kind': kind, 'priority': priority,
            'subject': deepcopy(subject), 'detail': deepcopy(detail),
            'original_gate_resolution_authorized': False}


def _priority(metric, kind):
    if metric == 'either_critical_failure_declared' and kind != 'current_unknown':
        return PRIORITIES[0]
    if kind in ('historical_adverse', 'current_adverse'):
        return PRIORITIES[1]
    if kind == 'criterion_gate':
        return PRIORITIES[2]
    return PRIORITIES[3]


def _snapshot_bindings(history, latest):
    continuity._pinned(history, history[continuity.PIN], continuity.PIN, continuity.FORMAT)
    rows, _ = continuity._validate_snapshot(latest)
    checkpoints = history['checkpoints']
    require(isinstance(checkpoints, list) and len(checkpoints) == history['snapshot_count']
            and 2 <= len(checkpoints) <= continuity.MAX_SNAPSHOTS,
            'Retained history checkpoints differ')
    final = checkpoints[-1]
    require(final['ordinal'] == len(checkpoints)
            and final['package_sha256'] == latest['package_sha256']
            and final['package_inspection_sha256'] == latest['inspection_sha256']
            and final['dashboard_sha256'] == latest['dashboard_sha256']
            and final['acceptance_sha256'] == latest['acceptance_sha256']
            and history['frozen_specification_sha256'] == latest['acceptance']['frozen_specification_sha256']
            and history['criteria_specification_bytes_sha256'] ==
            latest['acceptance']['criteria_specification_bytes_sha256']
            and history['frozen_occurrence_count'] == len(rows),
            'Latest snapshot differs from original retained history')
    return rows


def _historical(history, rows):
    result = {}
    count = history['snapshot_count']
    for entry in history['historical_adverse_observations']:
        ident, metric = entry['occurrence_id'], entry['criterion']
        key = (ident, metric)
        require(key not in result and ident in rows and metric in acceptance.METRICS
                and entry['arm_id'] == rows[ident]['arm_id'], 'Invalid historical adverse identity')
        ordinals = []
        for state in ('adverse', 'unknown', 'favorable'):
            selected = entry[state + '_snapshot_ordinals']
            require(isinstance(selected, list) and selected == sorted(set(selected)),
                    'History ordinal population differs')
            ordinals.extend(matrix.integer(i, 1, count) for i in selected)
        require(sorted(ordinals) == list(range(1, count + 1)) and entry['adverse_snapshot_ordinals'],
                'Incomplete historical disposition population')
        current = continuity._disposition(rows[ident]['criteria_values'][metric], metric)
        require(entry['current_disposition'] == current
                and count in entry[current + '_snapshot_ordinals']
                and entry['adverse_no_longer_declared_requires_review'] is (current != 'adverse'),
                'Historical disposition differs from exact current declaration')
        result[key] = entry
    require(history['historical_adverse_no_longer_declared_count'] == sum(
        row['adverse_no_longer_declared_requires_review'] for row in result.values()),
        'Historical adverse review count differs')
    return result


def _gap(source, kind, arm, row):
    code = matrix.label(row['code'])
    subject = {'code': code, 'arm_id': arm}
    count = row['affected_occurrence_or_source_count']
    if count is not None:
        matrix.integer(count, 0, 1000000)
    return _item(source, kind, PRIORITIES[4], subject,
                 {'affected_occurrence_or_source_count': count})


def project(snapshots):
    """Recompute the original continuity report before deriving any follow-up."""
    history = continuity.project(snapshots)
    latest = snapshots[-1]
    rows = _snapshot_bindings(history, latest)
    old = _historical(history, rows)
    d, a = latest['dashboard'], latest['acceptance']
    source = {'continuity_sha256': history[continuity.PIN],
              'latest_package_sha256': latest['package_sha256']}
    items = []
    for ident, row in rows.items():
        for metric in acceptance.METRICS:
            value = row['criteria_values'][metric]
            state = continuity._disposition(value, metric)
            past = old.get((ident, metric))
            subject = {'occurrence_id': ident, 'case_id': row['case_id'],
                       'arm_id': row['arm_id'], 'criterion': metric}
            if past is not None:
                items.append(_item(source, 'historical_adverse', _priority(metric, 'historical_adverse'),
                                   subject, {'current_disposition': state,
                                             'original_adverse_snapshot_ordinals': past['adverse_snapshot_ordinals'],
                                             'original_unknown_snapshot_ordinals': past['unknown_snapshot_ordinals'],
                                             'original_favorable_snapshot_ordinals': past['favorable_snapshot_ordinals'],
                                             'adverse_no_longer_declared_requires_review':
                                                 past['adverse_no_longer_declared_requires_review']}))
            # The history item already retains a currently adverse declaration.
            # Do not silently duplicate it into a second actionable item.
            elif state == 'adverse':
                raise ValueError('Current adverse declaration missing from recomputed history')
            if state == 'unknown':
                items.append(_item(source, 'current_unknown', _priority(metric, 'current_unknown'),
                                   subject, {'current_disposition': state}))
    for arm, view in zip(a['arms'], d['arms']):
        for gate in arm['criteria']:
            if gate['state'] != acceptance.STATES[0]:
                subject = {'arm_id': arm['arm_id'], 'criterion': gate['criterion']}
                items.append(_item(source, 'criterion_gate', _priority(gate['criterion'], 'criterion_gate'),
                                   subject, gate))
        for row in view['review_items']:
            # The original criterion and critical failure items are represented
            # by exact occurrence/gate entries above, not duplicate gap rows.
            if 'criterion' not in row and row['code'] != 'critical_failure_declared':
                items.append(_gap(source, 'arm_review_gap', arm['arm_id'], row))
    for row in d['study_review_items']:
        items.append(_gap(source, 'study_review_gap', None, row))
    require(len(items) <= MAX_ITEMS and len({row['item_id'] for row in items}) == len(items),
            'Follow-up item budget or unique identity differs')
    items.sort(key=lambda row: (PRIORITIES.index(row['priority']), KINDS.index(row['kind']), row['item_id']))
    by_kind = Counter(row['kind'] for row in items)
    by_priority = Counter(row['priority'] for row in items)
    result = {'format': FORMAT, **source, 'frozen_specification_sha256': history['frozen_specification_sha256'],
              'criteria_specification_bytes_sha256': history['criteria_specification_bytes_sha256'],
              'frozen_population_sha256': history['frozen_population_sha256'],
              'frozen_occurrence_count': history['frozen_occurrence_count'],
              'snapshot_count': history['snapshot_count'],
              'current_gate_state_counts': dict.fromkeys(acceptance.STATES, 0),
              'historical_adverse_no_longer_declared_count': history['historical_adverse_no_longer_declared_count'],
              'item_count': len(items), 'item_counts_by_kind': {key: by_kind[key] for key in KINDS},
              'item_counts_by_priority': {key: by_priority[key] for key in PRIORITIES}, 'items': items,
              'original_history_recomputed': True, 'original_sources_reproduced': False,
              'original_gates_overridden': False, 'business_outcomes_verified': False,
              'deployment_approved': False, 'execution_authorized': False,
              'external_distribution_authorized': False}
    for arm in a['arms']:
        for gate in arm['criteria']:
            result['current_gate_state_counts'][gate['state']] += 1
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private follow-up exceeds byte budget')
    return result


def validate(value, expected):
    continuity._pinned(value, expected, PIN, FORMAT)
    items = value['items']
    require(isinstance(items, list) and len(items) == value['item_count'] <= MAX_ITEMS
            and len(canonical(value)) <= MAX_BYTES, 'Invalid follow-up population')
    source = {key: value[key] for key in ('continuity_sha256', 'latest_package_sha256')}
    require(all(matrix.pin(pin) for pin in source.values()), 'Invalid follow-up source identity')
    for row in items:
        matrix.exact(row, ('item_id', 'kind', 'priority', 'subject', 'detail',
                           'original_gate_resolution_authorized'))
        require(row == _item(source, row['kind'], row['priority'], row['subject'], row['detail']),
                'Exact nonauthorizing follow-up item identity differs')
    require(len({row['item_id'] for row in items}) == len(items), 'Repeated follow-up identity')
    require(items == sorted(items, key=lambda row: (
        PRIORITIES.index(row['priority']), KINDS.index(row['kind']), row['item_id'])),
        'Follow-up order differs')
    for field, roster, key in (('item_counts_by_kind', KINDS, 'kind'),
                               ('item_counts_by_priority', PRIORITIES, 'priority')):
        counts = Counter(row[key] for row in items)
        require(value[field] == {name: counts[name] for name in roster},
                'Follow-up summary population differs')
    require(value['original_gates_overridden'] is False, 'Original gate override forbidden')
    return value
