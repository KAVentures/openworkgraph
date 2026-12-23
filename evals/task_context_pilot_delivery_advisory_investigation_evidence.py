"""Reconcile private task evidence and declared numeric observations.

The caller supplies independently retained raw bytes for explicit artifact
slots. A digest establishes correspondence, not authenticity or the truth
of a claimed measurement. No captured content is executed. Missing
artifacts and measurements are never replaced with zero.
"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json

from . import task_context_pilot_delivery_advisory_investigation_plan as planning
from . import task_context_pilot_delivery_advisory_mixed_human_projection as human

DECLARATION = 'openworkgraph.delivery-advisory-investigation-evidence-declaration.v1'
METRIC = 'openworkgraph.delivery-advisory-investigation-metric-observations.v1'
FORMAT = 'openworkgraph.delivery-advisory-investigation-evidence.v1'
PIN = 'advisory_investigation_evidence_sha256'
TASK_STATES = ('not_started_declared', 'blocked_declared', 'evidence_retained_declared')
ARTIFACT_STATES = ('not_retained', 'retained')
CRITERION_STATES = ('missing_observation', 'threshold_met', 'threshold_not_met')
TASK_DISPOSITIONS = ('not_started_declared', 'blocked_declared', 'predecessor_not_evidenced',
                     'missing_required_artifact', 'missing_numeric_observation',
                     'threshold_not_met', 'declared_criteria_met')
METRIC_KINDS = ('metric_observation', 'test_output', 'shadow_comparison')
MAX_DECLARATION = 512 * 1024
MAX_ARTIFACT_BYTES = 2 * 1024 * 1024
MAX_TOTAL_ARTIFACT_BYTES = 32 * 1024 * 1024
MAX_METRIC_BYTES = 64 * 1024
require = planning.require
digest = planning.digest
canonical = planning.canonical
exact = planning.exact
pin = planning.pin


def source(report, expected):
    human._check_digest(report, planning.PIN, expected)
    require(report['format'] == planning.FORMAT
            and all(report.get(key) is False for key in
                    ('reviewer_identity_verified', 'owner_identity_verified',
                     'semantic_advice_verified', 'policy_approval_verified',
                     'historical_completeness_verified', 'actual_task_execution_verified',
                     'external_distribution_authorized', 'execution_authorized'))
            and type(report.get('resolved_original_action_count')) is int
            and report['resolved_original_action_count'] == 0,
            'Expected an unresolved private investigation plan')
    rows = report['tasks']
    require(isinstance(rows, list) and len(rows) == report['task_count'] <= planning.MAX_TASKS,
            'Original investigation task population differs')
    originals = []
    for row in rows:
        task = {key: row[key] for key in planning.TASK_KEYS}
        planning._task(task)
        require(row['task_sha256'] == digest(task) and row['execution_authorized'] is False,
                'Original investigation task digest differs')
        originals.append(task)
    require(planning._order(originals) == report['declared_topological_task_order'],
            'Original declared task dependency order differs')
    return rows


def declaration(report, expected):
    """Make an explicit empty evidence declaration over every planned task."""
    rows = source(report, expected)
    return {
        'format': DECLARATION, 'investigation_plan_sha256': expected,
        'tasks': [{
            'task_id': row['task_id'], 'task_sha256': row['task_sha256'],
            'state': TASK_STATES[0], 'blocked_reason': None,
            'artifacts': [{'artifact_id': artifact['artifact_id'],
                           'state': ARTIFACT_STATES[0], 'bytes_sha256': None,
                           'byte_count': None}
                          for artifact in row['required_artifacts']],
        } for row in rows],
    }


def _decode(raw):
    require(type(raw) is bytes and 0 < len(raw) <= MAX_METRIC_BYTES,
            'Invalid bounded numeric observation artifact')
    def pairs(values):
        result = {}
        for key, value in values:
            require(key not in result, 'Duplicate numeric observation key')
            result[key] = value
        return result
    value = json.loads(raw, object_pairs_hook=pairs)
    require(canonical(value) == raw, 'Numeric observations must use canonical compact JSON')
    return value


def metric_artifact(task, artifact_id, observations):
    """Build an explicit bounded measurement declaration, not a measurement engine."""
    result = {
        'format': METRIC, 'task_id': task['task_id'], 'task_sha256': task['task_sha256'],
        'artifact_id': artifact_id, 'observations': deepcopy(observations),
    }
    _observations(canonical(result), task, artifact_id)
    return result


def _observations(raw, task, artifact_id):
    value = _decode(raw)
    exact(value, ('format', 'task_id', 'task_sha256', 'artifact_id', 'observations'))
    require(value['format'] == METRIC and value['task_id'] == task['task_id']
            and value['task_sha256'] == task['task_sha256']
            and value['artifact_id'] == artifact_id,
            'Numeric observation does not bind the exact original task and artifact')
    expected = {row['criterion_id']: row for row in task['criteria']
                if row['artifact_id'] == artifact_id}
    require(bool(expected), 'No numeric criterion refers to this artifact')
    rows = value['observations']
    require(isinstance(rows, list) and len(rows) <= len(expected),
            'Unexpected numeric observation population')
    result = {}
    for row in rows:
        exact(row, ('criterion_id', 'metric', 'unit', 'value'))
        key = row['criterion_id']
        require(key in expected and key not in result
                and row['metric'] == expected[key]['metric']
                and row['unit'] == expected[key]['unit'],
                'Numeric observation criterion identity or unit differs')
        planning.integer(row['value'], high=10000 if row['unit'] == 'basis_points' else planning.MAX_METRIC)
        result[key] = row['value']
    return result


def _artifact(row, original, raw):
    exact(row, ('artifact_id', 'state', 'bytes_sha256', 'byte_count'))
    require(row['artifact_id'] == original['artifact_id'] and row['state'] in ARTIFACT_STATES,
            'Original required artifact slot differs')
    if row['state'] == 'not_retained':
        require(raw is None and row['bytes_sha256'] is None and row['byte_count'] is None,
                'Missing artifact cannot carry retained content or digest')
    else:
        require(type(raw) is bytes and 0 < len(raw) <= MAX_ARTIFACT_BYTES
                and type(row['byte_count']) is int and row['byte_count'] == len(raw)
                and pin(row['bytes_sha256']) and row['bytes_sha256'] == sha256(raw).hexdigest(),
                'Retained exact artifact bytes or digest differ')
    return {**deepcopy(original), **deepcopy(row), 'exact_retained_bytes_verified': raw is not None,
            'artifact_authenticity_verified': False}


def _criterion(row, observed, artifact):
    actual = observed.get(row['criterion_id'])
    if actual is None:
        disposition = CRITERION_STATES[0]
    else:
        operator = row['operator']
        threshold = row['threshold']
        meets = actual <= threshold if operator == 'at_most' else actual >= threshold if operator == 'at_least' else actual == threshold
        disposition = CRITERION_STATES[1] if meets else CRITERION_STATES[2]
    return {
        **deepcopy(row), 'declared_observed_value': actual, 'disposition': disposition,
        'observation_artifact_bytes_sha256': artifact['bytes_sha256'] if actual is not None else None,
        'measurement_truth_verified': False,
    }


def _task(row, task, artifacts):
    exact(row, ('task_id', 'task_sha256', 'state', 'blocked_reason', 'artifacts'))
    require(row['task_id'] == task['task_id'] and row['task_sha256'] == task['task_sha256']
            and row['state'] in TASK_STATES, 'Original task evidence declaration differs')
    if row['state'] == 'blocked_declared':
        planning.text(row['blocked_reason'])
    else:
        require(row['blocked_reason'] is None, 'Only blocked declarations may contain a blocked reason')
    slots = row['artifacts']
    require(isinstance(slots, list) and len(slots) == len(task['required_artifacts']),
            'Every original required artifact requires an explicit declaration')
    kept = []
    observed = {}
    metric_ids = {criterion['artifact_id'] for criterion in task['criteria']}
    for slot, original in zip(slots, task['required_artifacts']):
        key = (task['task_id'], original['artifact_id'])
        raw = artifacts.get(key)
        artifact = _artifact(slot, original, raw)
        if raw is not None:
            require(row['state'] != 'not_started_declared',
                    'Not-started declaration cannot retain task evidence')
            if original['artifact_id'] in metric_ids:
                require(original['kind'] in METRIC_KINDS,
                        'Original numeric criterion refers to an unsupported artifact')
                values = _observations(raw, task, original['artifact_id'])
                require(not set(values).intersection(observed), 'Duplicate declared numeric criterion observation')
                observed.update(values)
        kept.append(artifact)
    by_id = {artifact['artifact_id']: artifact for artifact in kept}
    criteria = [_criterion(value, observed, by_id[value['artifact_id']]) for value in task['criteria']]
    counts = dict.fromkeys(CRITERION_STATES, 0)
    counts.update(Counter(value['disposition'] for value in criteria))
    return {
        'task_id': task['task_id'], 'task_sha256': task['task_sha256'],
        'original_task_mode': task['mode'], 'original_proposal_numbers': list(task['proposal_numbers']),
        'depends_on': list(task['depends_on']), 'declared_state': row['state'],
        'private_blocked_reason': row['blocked_reason'],
        'artifact_count': len(kept), 'retained_artifact_count': sum(r['exact_retained_bytes_verified'] for r in kept),
        'artifacts': kept, 'criterion_count': len(criteria), 'criterion_counts': counts,
        'criteria': criteria, 'actual_task_execution_verified': False, 'execution_authorized': False,
    }


def _disposition(task, preceding):
    missing = [key for key in task['depends_on']
               if preceding[key] != TASK_DISPOSITIONS[-1]]
    state = task['declared_state']
    if state == TASK_STATES[0]:
        disposition = TASK_DISPOSITIONS[0]
    elif state == TASK_STATES[1]:
        disposition = TASK_DISPOSITIONS[1]
    elif missing:
        disposition = TASK_DISPOSITIONS[2]
    elif task['retained_artifact_count'] < task['artifact_count']:
        disposition = TASK_DISPOSITIONS[3]
    elif task['criterion_counts'][CRITERION_STATES[0]]:
        disposition = TASK_DISPOSITIONS[4]
    elif task['criterion_counts'][CRITERION_STATES[2]]:
        disposition = TASK_DISPOSITIONS[5]
    else:
        disposition = TASK_DISPOSITIONS[6]
    return disposition, missing


def project(report, expected, value, declaration_pin, artifacts):
    """Retain every explicit task and artifact; evaluate declared thresholds only."""
    original = source(report, expected)
    exact(value, ('format', 'investigation_plan_sha256', 'tasks'))
    require(pin(declaration_pin) and digest(value) == declaration_pin
            and len(canonical(value)) <= MAX_DECLARATION,
            'Independent exact evidence declaration required')
    require(value['format'] == DECLARATION and value['investigation_plan_sha256'] == expected
            and isinstance(value['tasks'], list) and len(value['tasks']) == len(original),
            'Evidence declaration does not bind original task population')
    require(isinstance(artifacts, dict)
            and all(isinstance(key, tuple) and len(key) == 2 and type(raw) is bytes
                    for key, raw in artifacts.items())
            and sum(map(len, artifacts.values())) <= MAX_TOTAL_ARTIFACT_BYTES,
            'Bounded explicit retained artifact bytes required')
    declared = set()
    for task in value['tasks']:
        for artifact in task['artifacts']:
            if artifact['state'] == 'retained':
                declared.add((task['task_id'], artifact['artifact_id']))
    require(declared == set(artifacts), 'Unexpected or missing retained artifact byte population')
    rows = [_task(row, task, artifacts) for row, task in zip(value['tasks'], original)]
    by_id = {row['task_id']: row for row in rows}
    states = {}
    for key in report['declared_topological_task_order']:
        row = by_id[key]
        disposition, missing = _disposition(row, states)
        row['evidence_disposition'] = disposition
        row['predecessors_without_declared_criteria_met'] = missing
        states[key] = disposition
    task_counts = dict.fromkeys(TASK_DISPOSITIONS, 0)
    task_counts.update(Counter(states.values()))
    criterion_counts = dict.fromkeys(CRITERION_STATES, 0)
    for row in rows:
        for key, count in row['criterion_counts'].items():
            criterion_counts[key] += count
    result = {
        'format': FORMAT, 'investigation_plan_sha256': expected,
        'evidence_declaration_sha256': declaration_pin,
        'task_count': len(rows), 'task_disposition_counts': task_counts,
        'required_artifact_count': sum(row['artifact_count'] for row in rows),
        'retained_artifact_count': len(artifacts),
        'retained_artifact_bytes': sum(map(len, artifacts.values())),
        'criterion_count': sum(criterion_counts.values()), 'criterion_counts': criterion_counts,
        'tasks': rows,
        'all_tasks_have_declared_criteria_met': bool(rows) and all(
            state == TASK_DISPOSITIONS[-1] for state in states.values()),
        'actual_task_execution_verified': False, 'measurement_truth_verified': False,
        'artifact_authenticity_verified': False, 'independent_human_acceptance_verified': False,
        'historical_completeness_verified': False, 'policy_approval_verified': False,
        'external_distribution_authorized': False, 'execution_authorized': False,
        'resolved_original_action_count': 0,
        'interpretation': ('Exact retained artifact bytes and declared metric values only. '
                           'Thresholds describe local declared evidence, not actual execution, '
                           'verified measurement truth, independent acceptance or business outcome.'),
    }
    result[PIN] = digest(result)
    return result
