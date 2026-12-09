"""Version-specific evidence and acceptance never inherit earlier plan progress."""
from copy import deepcopy
from hashlib import sha256

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_plan as planning
from evals import task_context_pilot_delivery_advisory_investigation_plan_amendment as amendment
from evals import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress as progress
from evals import task_context_pilot_delivery_advisory_investigation_evidence as intake
from evals import task_context_pilot_delivery_advisory_investigation_acceptance as acceptance
from evals import task_context_pilot_delivery_advisory_investigation_release_decision as decision
from test_task_context_pilot_delivery_advisory_investigation_release_plan_source import reviewed
from test_task_context_pilot_delivery_advisory_investigation_release_plan import task, project


@pytest.fixture
def versions():
    source = reviewed()
    first = project(source, [task(name='a')])
    second = project(source, [task(name='a'), task(name='b')])
    third = project(source, [task(name='b')])
    plans = [(row, row[planning.PIN]) for row in (first, second, third)]
    changes = []
    for number, (old, new) in enumerate(zip(plans, plans[1:]), 1):
        material = (source, source[decision.PIN], *old, *new)
        value = amendment.declaration(*material, 'reviewer', f'2027-01-0{number + 5}',
                                      'allow_explicit_task_amendments')
        value['private_overall_reason'] = 'Local amendment'
        for row in value['task_changes']:
            if row['contract_change'] != 'unchanged_contract':
                row['private_reason'] = 'Local change'
        result = amendment.project(*material, value, planning.digest(value))
        changes.append((result, result[amendment.PIN]))
    return plans, changes


def observed(plan, pin, retained=True, accepted=True):
    declaration = intake.declaration(plan, pin)
    artifacts = {}
    if retained:
        for row, original in zip(declaration['tasks'], plan['tasks']):
            row['state'] = 'evidence_retained_declared'
            raw = planning.canonical(intake.metric_artifact(original, 'metric', [
                {'criterion_id': 'c1', 'metric': 'missing_count', 'unit': 'count', 'value': 0}]))
            row['artifacts'][0].update(state='retained', bytes_sha256=sha256(raw).hexdigest(),
                                      byte_count=len(raw))
            artifacts[(row['task_id'], 'metric')] = raw
    evidence = intake.project(plan, pin, declaration, planning.digest(declaration), artifacts)
    epin = evidence[intake.PIN]
    if not accepted:
        return progress.stage(pin, evidence, epin)
    declaration = acceptance.declaration(plan, pin, evidence, epin)
    if retained:
        for row in declaration['tasks']:
            row.update(state='accept_declared_evidence', review_date='2027-01-08', note='Local review')
    review = acceptance.project(plan, pin, evidence, epin, declaration, planning.digest(declaration))
    return progress.stage(pin, evidence, epin, review, review[acceptance.PIN])


def test_unchanged_task_does_not_inherit_accepted_prior_version(versions):
    plans, changes = versions
    stages = [observed(*plans[0]), progress.stage(plans[1][1]), progress.stage(plans[2][1])]
    result = progress.project(plans, changes, stages)
    a, b = result['task_histories']
    assert [row['progress_state'] for row in a['occurrences']] == [
        'local_acceptance_declared', 'evidence_report_not_retained', 'task_not_planned_in_version']
    assert a['occurrences'][1]['state'] == 'unchanged_contract'
    assert a['occurrences'][1]['last_earlier_version_with_local_acceptance'] == 1
    assert a['occurrences'][1]['earlier_acceptance_exists_but_current_version_not_accepted']
    assert a['occurrences'][1]['retained_artifact_count'] is None
    assert a['occurrences'][2]['required_artifact_count'] is None
    assert b['occurrences'][0]['progress_state'] == 'task_not_planned_in_version'
    assert not result['latest_version_all_planned_tasks_have_local_acceptance_declared']
    assert not result['execution_authorized']


def test_missing_report_differs_from_retained_empty_evidence(versions):
    plans, changes = versions
    stages = [progress.stage(plans[0][1]), observed(*plans[1], retained=False, accepted=False),
              observed(*plans[2], accepted=False)]
    result = progress.project(plans, changes, stages)
    a, b = result['task_histories']
    assert a['occurrences'][0]['retained_artifact_count'] is None
    assert a['occurrences'][1]['retained_artifact_count'] == 0
    assert a['occurrences'][1]['progress_state'] == 'declared_criteria_incomplete'
    assert b['occurrences'][2]['progress_state'] == 'acceptance_report_not_retained'
    assert not result['latest_version_all_planned_tasks_have_local_acceptance_declared']


def test_each_version_can_have_new_explicit_acceptance(versions):
    plans, changes = versions
    result = progress.project(plans, changes, [observed(*pair) for pair in plans])
    assert [row['planned_tasks_with_local_acceptance_declared'] for row in result['versions']] == [1, 2, 1]
    assert result['latest_version_all_planned_tasks_have_local_acceptance_declared']
    assert result['task_histories'][0]['local_acceptance_declared_version_count'] == 2
    assert result['task_histories'][1]['local_acceptance_declared_version_count'] == 2
    assert not result['production_deployment_approved']
    assert not result['business_outcome_verified']


def test_reusing_old_report_for_same_task_contract_refused(versions):
    plans, changes = versions
    old = observed(*plans[0])
    wrong = progress.stage(plans[1][1], old['evidence'], old['evidence_pin'])
    with pytest.raises(ValueError):
        progress.project(plans, changes, [old, wrong, progress.stage(plans[2][1])])


@pytest.mark.parametrize('which', ['missing', 'wrong_version', 'wrong_pin', 'acceptance_without_evidence'])
def test_exact_stage_scope_refused(versions, which):
    plans, changes = versions
    stages = [observed(*pair) for pair in plans]
    if which == 'missing':
        stages.pop()
    elif which == 'wrong_version':
        stages[1]['investigation_plan_sha256'] = plans[0][1]
    elif which == 'wrong_pin':
        stages[1]['evidence_pin'] = '0' * 64
    else:
        stages[1]['evidence'] = stages[1]['evidence_pin'] = None
    with pytest.raises(ValueError):
        progress.project(plans, changes, stages)


def test_progress_is_deterministic_and_does_not_emit_private_prose(versions):
    plans, changes = versions
    stages = [observed(*pair) for pair in plans]
    saved = deepcopy((versions, stages))
    result = progress.project(plans, changes, stages)
    assert result == progress.project(plans, changes, stages)
    assert (versions, stages) == saved
    assert b'Local review' not in progress.canonical(result)
    assert b'Local amendment' not in progress.canonical(result)
    assert sum(result['task_occurrence_progress_counts'].values()) == 6
