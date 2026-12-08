"""Compare exact retained customer-pilot review snapshots, not business truth.

Every historical adverse or unknown observation stays attributable to its
original declared snapshot. Caller-provided ordering is not authenticated time.
No gate is overwritten; no deployment or execution decision is made.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_delivery_advisory_customer_pilot_acceptance as acceptance
from . import task_context_pilot_delivery_advisory_customer_pilot_dashboard as dashboard

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-continuity.v1'
PIN = 'advisory_customer_pilot_continuity_sha256'
MAX_SNAPSHOTS = 12
MAX_BYTES = 16 * 1024 * 1024
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical
ADVERSE = {name: False for name in acceptance.MINIMUMS}
ADVERSE.update({name: True for name in acceptance.MAXIMUMS})
AUTHORITY = ('deployment_approved', 'execution_authorized', 'external_distribution_authorized')


def _pinned(value, expected, field, kind):
    require(isinstance(value, dict) and value.get('format') == kind
            and matrix.pin(expected) and value.get(field) == expected
            and digest({key: item for key, item in value.items() if key != field}) == expected
            and all(value.get(key) is False for key in AUTHORITY),
            'Exact nonauthorizing retained report required')


def _state(value):
    require(value is None or type(value) is bool, 'Invalid declared criterion observation')
    return 'unknown' if value is None else 'yes' if value else 'no'


def _disposition(value, name):
    return 'unknown' if value is None else 'adverse' if value is ADVERSE[name] else 'favorable'


def _identity(row):
    # Include the entire original slot identity, not just its ordinal.
    return {key: deepcopy(value) for key, value in row.items() if key != 'criteria_values'}


def _validate_snapshot(value):
    matrix.exact(value, ('package_sha256', 'inspection_sha256', 'dashboard', 'dashboard_sha256',
                         'acceptance', 'acceptance_sha256'))
    for field in ('package_sha256', 'inspection_sha256', 'dashboard_sha256', 'acceptance_sha256'):
        require(matrix.pin(value[field]), 'Exact snapshot identities required')
    d, a = value['dashboard'], value['acceptance']
    _pinned(d, value['dashboard_sha256'], dashboard.PIN, dashboard.FORMAT)
    _pinned(a, value['acceptance_sha256'], acceptance.PIN, acceptance.FORMAT)
    require(d['package_sha256'] == value['package_sha256']
            and d['package_inspection_sha256'] == value['inspection_sha256']
            and d['frozen_specification_sha256'] == a['frozen_specification_sha256']
            and d['observations_bytes_sha256'] == a['observations_bytes_sha256']
            and matrix.pin(a['criteria_specification_bytes_sha256']),
            'Retained dashboard and acceptance source identities differ')
    n = matrix.integer(a['frozen_occurrence_count'], 1, 192)
    require(d['frozen_occurrence_count'] == n, 'Frozen denominator differs')
    rows = a['occurrences']
    require(isinstance(rows, list) and len(rows) == n, 'Frozen occurrence roster differs')
    by_id = {}
    for row in rows:
        ident = row['occurrence_id']
        require(isinstance(ident, str) and 1 <= len(ident) <= 128 and ident not in by_id,
                'Invalid or repeated frozen occurrence identity')
        matrix.label(row['arm_id'])
        matrix.exact(row['criteria_values'], acceptance.METRICS)
        for observed in row['criteria_values'].values():
            _state(observed)
        by_id[ident] = row
    arms = a['arms']
    require(isinstance(arms, list) and 2 <= len(arms) <= 3
            and [row['arm_id'] for row in d['arms']] == [row['arm_id'] for row in arms],
            'Frozen arm roster differs')
    arm_ids = [matrix.label(row['arm_id']) for row in arms]
    require(len(set(arm_ids)) == len(arm_ids)
            and all(row['arm_id'] in arm_ids for row in rows), 'Invalid frozen arm membership')
    thresholds = []
    for arm, view in zip(arms, d['arms']):
        chosen = [row['criteria_values'] for row in rows if row['arm_id'] == arm['arm_id']]
        require(chosen and view['frozen_occurrence_count'] == len(chosen)
                and len(arm['criteria']) == len(view['criteria']) == len(acceptance.METRICS),
                'Retained arm denominator differs')
        rules = {}
        for name, gate, shown in zip(acceptance.METRICS, arm['criteria'], view['criteria']):
            threshold = matrix.integer(gate['threshold_basis_points'], 0, 10000)
            expected = acceptance._gate([row[name] for row in chosen], name, threshold)
            require(gate == expected and shown == {key: gate[key] for key in (
                'criterion', 'state', 'observed_yes_count', 'observed_no_count', 'unresolved_count')},
                'Retained criterion arithmetic or dashboard differs')
            rules[name] = threshold
        thresholds.append({'arm_id': arm['arm_id'], 'thresholds': rules})
        require(view['critical_failure_declaration_count'] == sum(
            row['either_critical_failure_declared'] is True for row in chosen)
            and view['all_declared_acceptance_criteria_met'] is
            all(gate['state'] == acceptance.STATES[0] for gate in arm['criteria']),
            'Retained dashboard safety summary differs')
    return by_id, thresholds


def _population(value, rows, thresholds):
    d, a = value['dashboard'], value['acceptance']
    return {'frozen_specification_sha256': a['frozen_specification_sha256'],
            'criteria_specification_bytes_sha256': a['criteria_specification_bytes_sha256'],
            'study_id': d['study_id'], 'currency': d['currency'],
            'frozen_case_count': d['frozen_case_count'],
            'arm_modes': [{'arm_id': row['arm_id'], 'mode': row['mode']} for row in d['arms']],
            'slots': [_identity(row) for row in rows.values()], 'thresholds': thresholds}


def _transitions(previous, current):
    result = []
    for ident, row in previous.items():
        new = current[ident]
        for metric in acceptance.METRICS:
            before, after = row['criteria_values'][metric], new['criteria_values'][metric]
            if before is not after:
                result.append({'occurrence_id': ident, 'arm_id': row['arm_id'], 'criterion': metric,
                               'previous_observation': _state(before), 'current_observation': _state(after),
                               'previous_disposition': _disposition(before, metric),
                               'current_disposition': _disposition(after, metric)})
    return result


def _gate_transitions(before, after):
    changes = []
    for first, last in zip(before['arms'], after['arms']):
        for x, y in zip(first['criteria'], last['criteria']):
            if x != y:
                changes.append({'arm_id': first['arm_id'], 'criterion': x['criterion'],
                                'previous': deepcopy(x), 'current': deepcopy(y)})
    return changes


def _nullable_delta(before, after):
    if before is None or after is None:
        return None
    return matrix.integer(after, 0, 10 ** 18) - matrix.integer(before, 0, 10 ** 18)


def _cost_changes(before, after):
    # Only like-for-like fully reconciled declared allocations; never impute
    # missing components or describe differences as actual provider charges.
    result = []
    for x, y in zip(before['arms'], after['arms']):
        a, b = x['economics'], y['economics']
        both = a is not None and b is not None
        result.append({'arm_id': x['arm_id'],
                       'both_cost_ledgers_retained': both,
                       'reconciled_occurrence_count_delta': _nullable_delta(
                           a['reconciled_occurrence_count'], b['reconciled_occurrence_count']) if both else None,
                       'fully_reconciled_declared_allocation_microunits_delta': _nullable_delta(
                           a['fully_reconciled_declared_allocation_microunits'],
                           b['fully_reconciled_declared_allocation_microunits']) if both else None,
                       'strict_gate_previously_met': a['strict_full_population_evidence_and_reconciliation_gate_met']
                           if a is not None else None,
                       'strict_gate_currently_met': b['strict_full_population_evidence_and_reconciliation_gate_met']
                           if b is not None else None})
    return result


def project(snapshots):
    require(isinstance(snapshots, list) and 2 <= len(snapshots) <= MAX_SNAPSHOTS,
            'Two to twelve explicitly ordered retained snapshots required')
    population = None
    previous = None
    seen_packages = set()
    history = {}
    checkpoints = []
    transitions = []
    for ordinal, value in enumerate(snapshots, 1):
        rows, thresholds = _validate_snapshot(value)
        require(value['package_sha256'] not in seen_packages, 'Repeated retained package identity')
        seen_packages.add(value['package_sha256'])
        current_population = _population(value, rows, thresholds)
        if population is None:
            population = current_population
        else:
            require(population == current_population,
                    'Exact frozen population, currency or acceptance rules differ')
        d, a = value['dashboard'], value['acceptance']
        counts = Counter()
        for ident, row in rows.items():
            for metric, observed in row['criteria_values'].items():
                disposition = _disposition(observed, metric)
                counts[disposition] += 1
                entry = history.setdefault((ident, metric), {
                    'occurrence_id': ident, 'arm_id': row['arm_id'], 'criterion': metric,
                    'adverse_snapshot_ordinals': [], 'unknown_snapshot_ordinals': [],
                    'favorable_snapshot_ordinals': []})
                entry[disposition + '_snapshot_ordinals'].append(ordinal)
        checkpoints.append({'ordinal': ordinal, 'package_sha256': value['package_sha256'],
                            'package_inspection_sha256': value['inspection_sha256'],
                            'dashboard_sha256': value['dashboard_sha256'],
                            'acceptance_sha256': value['acceptance_sha256'],
                            'observations_bytes_sha256': a['observations_bytes_sha256'],
                            'declared_criterion_observation_counts': dict.fromkeys(
                                ('adverse', 'unknown', 'favorable'), 0) | dict(counts),
                            'critical_failure_declaration_count': sum(
                                row['critical_failure_declaration_count'] for row in d['arms']),
                            'dashboard_review_item_count': d['total_review_item_count']})
        if previous is not None:
            old_value, old_rows = previous
            changes = _transitions(old_rows, rows)
            transitions.append({'from_ordinal': ordinal - 1, 'to_ordinal': ordinal,
                                'changed_observation_count': len(changes),
                                'observation_changes': changes,
                                'gate_changes': _gate_transitions(old_value['acceptance'], a),
                                'declared_cost_changes': _cost_changes(old_value['dashboard'], d)})
        previous = (value, rows)
    # Every prior adverse observation is retained, even if it is now favorable
    # or unassessed. A change is a review requirement rather than a resolution.
    final_rows = previous[1]
    adverse_history = []
    for (ident, metric), entry in history.items():
        if entry['adverse_snapshot_ordinals']:
            current = _disposition(final_rows[ident]['criteria_values'][metric], metric)
            adverse_history.append({**entry, 'current_disposition': current,
                                    'adverse_no_longer_declared_requires_review': current != 'adverse'})
    result = {'format': FORMAT, 'frozen_specification_sha256': population['frozen_specification_sha256'],
              'criteria_specification_bytes_sha256': population['criteria_specification_bytes_sha256'],
              'frozen_population_sha256': digest(population), 'currency': population['currency'],
              'frozen_occurrence_count': len(population['slots']),
              'snapshot_count': len(checkpoints), 'checkpoints': checkpoints, 'transitions': transitions,
              'historical_adverse_observations': adverse_history,
              'historical_adverse_no_longer_declared_count': sum(
                  row['adverse_no_longer_declared_requires_review'] for row in adverse_history),
              'exact_frozen_population_and_thresholds_checked': True,
              'declared_order_is_authenticated_chronology': False,
              'original_source_bytes_reproduced': False, 'business_outcomes_verified': False,
              'actual_total_billing_verified': False, 'causal_effect_established': False,
              'commercial_readiness_established': False, 'roi_established': False,
              'deployment_approved': False, 'execution_authorized': False,
              'external_distribution_authorized': False}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_BYTES, 'Private review continuity exceeds byte budget')
    return result
