"""Current version worklist keeps exact slot requirements and dependency constraints."""
import pytest

from evals import task_context_pilot_delivery_advisory_investigation_lineage_worklist as worklist
from evals import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress as progress
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress import versions, observed


def test_latest_version_missing_stage_is_not_zero(versions):
    plans, amendments = versions
    stages = [observed(*plans[0]), progress.stage(plans[1][1]), progress.stage(plans[2][1])]
    report = progress.project(plans, amendments, stages)
    result = worklist.project(report, report[progress.PIN], *plans[-1], stages[-1])
    assert result['current_version_number'] == 3
    assert result['current_planned_task_count'] == 1
    task = result['tasks'][0]
    assert task['task_id'] == 'b'
    assert task['suggested_local_operation'] == 'declare_current_version_evidence'
    assert task['retained_artifact_count'] is None
    assert task['artifacts'][0]['declared_state'] is None
    assert task['criteria'][0]['declared_observed_value'] is None
    assert not result['execution_authorized']


def test_retained_empty_evidence_is_explicit(versions):
    plans, amendments = versions
    stages = [progress.stage(pair[1]) for pair in plans]
    stages[-1] = observed(*plans[-1], retained=False, accepted=False)
    report = progress.project(plans, amendments, stages)
    result = worklist.project(report, report[progress.PIN], *plans[-1], stages[-1])
    task = result['tasks'][0]
    assert task['retained_artifact_count'] == 0
    assert task['artifacts'][0]['declared_state'] == 'not_retained'
    assert task['criteria'][0]['criterion_disposition'] == 'missing_observation'


def test_exact_current_acceptance_is_retained_without_claiming_execution(versions):
    plans, amendments = versions
    stages = [observed(*pair) for pair in plans]
    report = progress.project(plans, amendments, stages)
    result = worklist.project(report, report[progress.PIN], *plans[-1], stages[-1])
    task = result['tasks'][0]
    assert task['suggested_local_operation'] == 'retain_current_local_acceptance'
    assert task['artifacts'][0]['exact_retained_bytes_verified']
    assert task['criteria'][0]['declared_observed_value'] == 0
    assert result['tasks_without_current_local_acceptance_count'] == 0
    assert not result['production_deployment_approved']
    assert not result['measurement_truth_verified']


@pytest.mark.parametrize('which', ['old_plan', 'old_stage', 'wrong_progress_pin'])
def test_exact_current_scope_required(versions, which):
    plans, amendments = versions
    stages = [observed(*pair) for pair in plans]
    report = progress.project(plans, amendments, stages)
    args = [report, report[progress.PIN], *plans[-1], stages[-1]]
    if which == 'old_plan':
        args[2:4] = plans[0]
    elif which == 'old_stage':
        args[-1] = stages[0]
    else:
        args[1] = '0' * 64
    with pytest.raises(ValueError):
        worklist.project(*args)


@pytest.mark.parametrize('evidence,review,blocked_evidence,blocked_review,expected', [
    (None, None, [], [], 'declare_current_version_evidence'),
    (None, None, ['a'], ['a'], 'inspect_predecessor_evidence'),
    ('blocked_declared', None, ['a'], [], 'inspect_declared_block'),
    ('missing_required_artifact', None, [], [], 'retain_missing_artifacts'),
    ('missing_numeric_observation', None, [], [], 'declare_missing_observations'),
    ('threshold_not_met', None, [], [], 'inspect_unmet_thresholds'),
    ('declared_criteria_met', None, [], [], 'declare_current_version_acceptance'),
    ('declared_criteria_met', 'pending_review', [], ['a'], 'inspect_predecessor_acceptance'),
    ('declared_criteria_met', 'review_declined', [], [], 'inspect_declined_evidence'),
    ('declared_criteria_met', 'more_evidence_requested', [], [], 'obtain_more_evidence'),
    ('declared_criteria_met', 'local_acceptance_declared', [], [], 'retain_current_local_acceptance'),
])
def test_local_operation_is_deterministic(evidence, review, blocked_evidence, blocked_review, expected):
    assert worklist._action({'evidence_disposition': evidence, 'acceptance_disposition': review},
                            blocked_evidence, blocked_review) == expected
