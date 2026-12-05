"""Current version updates preserve previous version scope and reset stale acceptance."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_lineage_stage_update as update
from evals import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress as progress
from test_task_context_pilot_delivery_advisory_investigation_plan_lineage_progress import versions, observed


def run(versions, stages, kind, stage):
    plans, amendments = versions
    original = progress.project(plans, amendments, stages)
    return update.project(plans, amendments, stages, original, original[progress.PIN], kind, stage, 'a' * 64)


def test_current_evidence_revision_invalidates_previous_current_acceptance(versions):
    plans, amendments = versions
    stages = [observed(*pair) for pair in plans]
    current = observed(*plans[-1], retained=False, accepted=False)
    result, receipt = run(versions, stages, 'evidence_revision', current)
    original = progress.project(plans, amendments, stages)
    assert result['versions'][:-1] == original['versions'][:-1]
    assert receipt['previous_acceptance_scope_invalidated_by_evidence_revision']
    assert receipt['previous_current_version_local_acceptance_count'] == 1
    assert receipt['current_version_local_acceptance_count'] == 0
    assert receipt['local_acceptance_lost_count'] == 1
    assert receipt['current_acceptance_sha256'] is None
    assert not result['latest_version_all_planned_tasks_have_local_acceptance_declared']
    assert not receipt['execution_authorized']


def test_current_acceptance_revision_preserves_evidence_and_all_earlier_versions(versions):
    plans, amendments = versions
    stages = [observed(*pair) for pair in plans]
    stages[-1] = observed(*plans[-1], accepted=False)
    current = observed(*plans[-1])
    result, receipt = run(versions, stages, 'acceptance_revision', current)
    assert receipt['current_evidence_sha256'] == receipt['previous_evidence_sha256']
    assert receipt['local_acceptance_newly_declared_count'] == 1
    assert result['latest_version_all_planned_tasks_have_local_acceptance_declared']
    assert not receipt['previous_acceptance_scope_invalidated_by_evidence_revision']
    assert not receipt['production_deployment_approved']


def test_new_evidence_from_unobserved_current_version(versions):
    plans, amendments = versions
    stages = [progress.stage(pair[1]) for pair in plans]
    current = observed(*plans[-1], accepted=False)
    result, receipt = run(versions, stages, 'evidence_revision', current)
    assert receipt['previous_evidence_sha256'] is None
    assert receipt['current_evidence_sha256'] == current['evidence_pin']
    assert result['versions'][-1]['evidence_report_retained']
    assert not result['versions'][-1]['acceptance_report_retained']


@pytest.mark.parametrize('which', ['old_plan', 'same_evidence', 'carry_review', 'change_evidence_in_review',
                                  'same_review', 'no_evidence', 'unknown_kind'])
def test_invalid_current_stage_update_refused(versions, which):
    plans, amendments = versions
    stages = [observed(*pair) for pair in plans]
    kind = 'evidence_revision'
    current = observed(*plans[-1], retained=False, accepted=False)
    if which == 'old_plan':
        current = observed(*plans[0], accepted=False)
    elif which == 'same_evidence':
        current = observed(*plans[-1], accepted=False)
    elif which == 'carry_review':
        current = observed(*plans[-1], retained=False, accepted=True)
    elif which == 'change_evidence_in_review':
        current = observed(*plans[-1], retained=False, accepted=True)
        kind = 'acceptance_revision'
    elif which == 'same_review':
        current = stages[-1]
        kind = 'acceptance_revision'
    elif which == 'no_evidence':
        current = progress.stage(plans[-1][1])
    else:
        kind = 'execute'
    with pytest.raises(ValueError):
        run(versions, stages, kind, current)


def test_stale_progress_and_wrong_revision_digest_refused(versions):
    plans, amendments = versions
    stages = [progress.stage(pair[1]) for pair in plans]
    original = progress.project(plans, amendments, stages)
    current = observed(*plans[-1], accepted=False)
    for pin, revision in (('0' * 64, 'a' * 64), (original[progress.PIN], 'bad')):
        with pytest.raises(ValueError):
            update.project(plans, amendments, stages, original, pin, 'evidence_revision', current, revision)
    old = deepcopy(original)
    old['versions'][0]['task_count'] += 1
    with pytest.raises(ValueError):
        update.project(plans, amendments, stages, old, original[progress.PIN], 'evidence_revision', current, 'a' * 64)


def test_determinism_and_no_mutation(versions):
    plans, amendments = versions
    stages = [observed(*pair) for pair in plans]
    current = observed(*plans[-1], retained=False, accepted=False)
    saved = deepcopy((versions, stages, current))
    result = run(versions, stages, 'evidence_revision', current)
    assert result == run(versions, stages, 'evidence_revision', current)
    assert (versions, stages, current) == saved
