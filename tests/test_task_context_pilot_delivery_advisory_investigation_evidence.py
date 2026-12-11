"""Numeric thresholds and explicit missing evidence over original task plans."""
from copy import deepcopy
from hashlib import sha256

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_plan as planning
from evals import task_context_pilot_delivery_advisory_investigation_evidence as intake
from test_task_context_pilot_delivery_advisory_investigation_plan import reviewed, task, report


@pytest.fixture
def planned(reviewed):
    return report(reviewed, [task('second', deps=('first',)), task('first')])


def metric(task, amount=0):
    return intake.canonical(intake.metric_artifact(task, 'result', [
        {'criterion_id': 'c1', 'metric': 'missing_count', 'unit': 'count', 'value': amount}]))


def attach(value, key, raw):
    row = next(row for row in value['tasks'] if row['task_id'] == key)
    row['state'] = 'evidence_retained_declared'
    row['artifacts'][0].update(state='retained', bytes_sha256=sha256(raw).hexdigest(), byte_count=len(raw))


def project(planned, value, artifacts):
    return intake.project(planned, planned[planning.PIN], value, intake.digest(value), artifacts)


def populated(planned, amounts=(0, 0)):
    value = intake.declaration(planned, planned[planning.PIN])
    artifacts = {}
    for row, amount in zip(planned['tasks'], amounts):
        key = row['task_id']
        raw = metric(row, amount)
        attach(value, key, raw)
        artifacts[(key, 'result')] = raw
    return value, artifacts


def test_absent_artifact_and_observation_are_not_zero(planned):
    value = intake.declaration(planned, planned[planning.PIN])
    result = project(planned, value, {})
    assert result['retained_artifact_count'] == 0
    assert result['criterion_counts'] == {'missing_observation': 2, 'threshold_met': 0, 'threshold_not_met': 0}
    assert all(row['criteria'][0]['declared_observed_value'] is None for row in result['tasks'])
    assert not result['all_tasks_have_declared_criteria_met']


def test_valid_exact_zero_is_not_missing(planned):
    value, artifacts = populated(planned)
    result = project(planned, value, artifacts)
    assert result['criterion_counts']['threshold_met'] == 2
    assert result['all_tasks_have_declared_criteria_met']
    assert result['retained_artifact_bytes'] == sum(map(len, artifacts.values()))
    assert not result['measurement_truth_verified']
    assert not result['artifact_authenticity_verified']
    assert not result['actual_task_execution_verified']
    assert not result['execution_authorized']
    assert not result['independent_human_acceptance_verified']


def test_failed_predecessor_blocks_dependent_even_with_local_pass(planned):
    value, artifacts = populated(planned, (0, 1))
    result = project(planned, value, artifacts)
    second, first = result['tasks']
    assert first['evidence_disposition'] == 'threshold_not_met'
    assert second['criterion_counts']['threshold_met'] == 1
    assert second['evidence_disposition'] == 'predecessor_not_evidenced'
    assert second['predecessors_without_declared_criteria_met'] == ['first']
    assert not result['all_tasks_have_declared_criteria_met']


def test_blocked_task_remains_blocked_with_retained_passing_bytes(planned):
    value, artifacts = populated(planned)
    value['tasks'][1].update(state='blocked_declared', blocked_reason='Await independent review')
    result = project(planned, value, artifacts)
    assert result['tasks'][1]['evidence_disposition'] == 'blocked_declared'
    assert result['tasks'][0]['evidence_disposition'] == 'predecessor_not_evidenced'


def test_metric_artifact_can_explicitly_omit_observation(planned):
    value, artifacts = populated(planned)
    first = planned['tasks'][1]
    raw = intake.canonical(intake.metric_artifact(first, 'result', []))
    artifacts[('first', 'result')] = raw
    attach(value, 'first', raw)
    result = project(planned, value, artifacts)
    assert result['tasks'][1]['evidence_disposition'] == 'missing_numeric_observation'
    assert result['tasks'][1]['criteria'][0]['declared_observed_value'] is None


@pytest.mark.parametrize('fault', ['wrong_pin', 'wrong_size', 'missing_bytes', 'extra_bytes',
                                  'not_retained_with_bytes', 'wrong_task', 'extra_field',
                                  'missing_slot', 'not_started_with_bytes', 'wrong_state'])
def test_exact_artifact_inventory_refuses_tampering(planned, fault):
    value, artifacts = populated(planned)
    row = value['tasks'][0]
    slot = row['artifacts'][0]
    if fault == 'wrong_pin':
        slot['bytes_sha256'] = '0' * 64
    elif fault == 'wrong_size':
        slot['byte_count'] += 1
    elif fault == 'missing_bytes':
        del artifacts[('second', 'result')]
    elif fault == 'extra_bytes':
        artifacts[('other', 'result')] = b'{}'
    elif fault == 'not_retained_with_bytes':
        slot['state'] = 'not_retained'
    elif fault == 'wrong_task':
        row['task_sha256'] = '0' * 64
    elif fault == 'extra_field':
        slot['approved'] = True
    elif fault == 'missing_slot':
        row['artifacts'] = []
    elif fault == 'not_started_with_bytes':
        row['state'] = 'not_started_declared'
    else:
        row['state'] = 'passed'
    with pytest.raises(ValueError):
        project(planned, value, artifacts)


@pytest.mark.parametrize('fault', ['unit', 'metric', 'criterion', 'bool', 'negative', 'duplicate',
                                  'task_pin', 'artifact', 'noncanonical', 'duplicate_key'])
def test_resigned_invalid_metric_artifact_refused(planned, fault):
    value, artifacts = populated(planned)
    key = ('first', 'result')
    import json
    original = json.loads(artifacts[key])
    row = original['observations'][0]
    if fault == 'unit':
        row['unit'] = 'bytes'
    elif fault == 'metric':
        row['metric'] = 'other'
    elif fault == 'criterion':
        row['criterion_id'] = 'other'
    elif fault == 'bool':
        row['value'] = False
    elif fault == 'negative':
        row['value'] = -1
    elif fault == 'duplicate':
        original['observations'].append(deepcopy(row))
    elif fault == 'task_pin':
        original['task_sha256'] = '0' * 64
    elif fault == 'artifact':
        original['artifact_id'] = 'other'
    raw = intake.canonical(original)
    if fault == 'noncanonical':
        raw += b' '
    elif fault == 'duplicate_key':
        raw = raw[:-1] + b',"format":"other"}'
    artifacts[key] = raw
    attach(value, 'first', raw)
    with pytest.raises(ValueError):
        project(planned, value, artifacts)


def test_wrong_declaration_pin(planned):
    value, artifacts = populated(planned)
    with pytest.raises(ValueError):
        intake.project(planned, planned[planning.PIN], value, '0' * 64, artifacts)


def test_determinism_no_mutation(planned):
    value, artifacts = populated(planned)
    saved = deepcopy((planned, value, artifacts))
    result = project(planned, value, artifacts)
    assert result == project(planned, value, artifacts)
    assert (planned, value, artifacts) == saved
    assert result[intake.PIN] == intake.digest({k: v for k, v in result.items() if k != intake.PIN})
