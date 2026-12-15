"""Update only the current declared version of an exact investigation lineage.

The caller verifies all original plans, amendments and stage custody and
the explicit new evidence or acceptance revision. Earlier version
occurrences stay byte-equivalent. Changed evidence resets the retained
current acceptance scope; a fresh explicit review is a separate update.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress as progress
from . import task_context_pilot_delivery_advisory_investigation_release_facts as facts

FORMAT = 'openworkgraph.delivery-advisory-investigation-lineage-stage-update.v1'
PIN = 'advisory_investigation_lineage_stage_update_sha256'
KINDS = ('evidence_revision', 'acceptance_revision')
MAX_REPORT_BYTES = 2 * 1024 * 1024
require = progress.require
digest = progress.digest
canonical = progress.canonical


def _scope(kind, original, current):
    require(kind in KINDS and isinstance(current, dict)
            and set(current) == {'investigation_plan_sha256', 'evidence', 'evidence_pin', 'acceptance', 'acceptance_pin'},
            'Explicit current-version evidence or acceptance revision required')
    pin = original['investigation_plan_sha256']
    require(current == progress.stage(pin, current['evidence'], current['evidence_pin'],
                                      current['acceptance'], current['acceptance_pin']),
            'Revision stage refers to another plan version')
    if kind == KINDS[0]:
        require(current['evidence'] is not None
                and current['evidence_pin'] != original['evidence_pin']
                and current['acceptance'] is None and current['acceptance_pin'] is None,
                'Changed evidence requires a new report and must not carry forward prior acceptance')
    else:
        require(original['evidence'] is not None and current['evidence'] == original['evidence']
                and current['evidence_pin'] == original['evidence_pin']
                and current['acceptance'] is not None
                and current['acceptance_pin'] != original['acceptance_pin'],
                'Acceptance revision must bind unchanged exact current evidence and a distinct review')


def _task(left, right):
    require(left['task_id'] == right['task_id'] and len(left['occurrences']) == len(right['occurrences'])
            and left['occurrences'][:-1] == right['occurrences'][:-1],
            'Current revision cannot modify earlier task occurrences')
    old, new = left['occurrences'][-1], right['occurrences'][-1]
    require(old['version_number'] == new['version_number']
            and old['investigation_plan_sha256'] == new['investigation_plan_sha256']
            and old['task_sha256'] == new['task_sha256']
            and old['state'] == new['state'] and old['contract_generation'] == new['contract_generation'],
            'Current revision cannot change task lineage identity')
    return {
        'task_id': left['task_id'], 'task_sha256': old['task_sha256'],
        'task_planned_in_current_version': old['task_sha256'] is not None,
        'previous_progress_state': old['progress_state'], 'current_progress_state': new['progress_state'],
        'previous_task_evidence_sha256': old['task_evidence_sha256'],
        'current_task_evidence_sha256': new['task_evidence_sha256'],
        'previous_task_acceptance_sha256': old['task_acceptance_sha256'],
        'current_task_acceptance_sha256': new['task_acceptance_sha256'],
        'previous_retained_artifact_count': old['retained_artifact_count'],
        'current_retained_artifact_count': new['retained_artifact_count'],
        'previous_evidence_disposition': old['evidence_disposition'],
        'current_evidence_disposition': new['evidence_disposition'],
        'previous_acceptance_disposition': old['acceptance_disposition'],
        'current_acceptance_disposition': new['acceptance_disposition'],
        'progress_state_changed': old['progress_state'] != new['progress_state'],
        'local_acceptance_lost': old['progress_state'] == progress.STATES[-1] and new['progress_state'] != progress.STATES[-1],
        'local_acceptance_newly_declared': old['progress_state'] != progress.STATES[-1] and new['progress_state'] == progress.STATES[-1],
        'execution_authorized': False,
    }


def _proposal(left, right):
    require({key: value for key, value in left.items() if key != 'versions'}
            == {key: value for key, value in right.items() if key != 'versions'}
            and left['versions'][:-1] == right['versions'][:-1],
            'Current revision cannot modify earlier proposal occurrences')
    old, new = left['versions'][-1], right['versions'][-1]
    require(old['version_number'] == new['version_number']
            and old['task_ids'] == new['task_ids'] and old['planning_state'] == new['planning_state'],
            'Current revision cannot change original proposal planning')
    return {
        'proposal_number': left['proposal_number'], 'proposal_sha256': left['proposal_sha256'],
        'declared_human_disposition': left['declared_human_disposition'],
        'task_ids': list(old['task_ids']), 'previous_progress_state': old['progress_state'],
        'current_progress_state': new['progress_state'],
        'previous_linked_accepted_task_count': old['linked_accepted_task_count'],
        'current_linked_accepted_task_count': new['linked_accepted_task_count'],
        'original_action_resolved': False, 'execution_authorized': False,
    }


def project(plans, amendments, stages, previous, previous_pin, kind, current, revision_pin):
    """Return exact updated progress and a bounded private transition report."""
    require(facts.pin(previous_pin) and facts.pin(revision_pin)
            and isinstance(previous, dict) and previous.get(progress.PIN) == previous_pin,
            'Independent retained progress and revision digests required')
    original = progress.project(plans, amendments, stages)
    require(original == previous and original[progress.PIN] == previous_pin,
            'Previous retained lineage progress differs from exact original sources')
    _scope(kind, stages[-1], current)
    updated_stages = [*stages[:-1], current]
    result = progress.project(plans, amendments, updated_stages)
    require(result[progress.PIN] != previous_pin
            and result['plan_lineage_sha256'] == original['plan_lineage_sha256']
            and result['versions'][:-1] == original['versions'][:-1]
            and result['version_count'] == original['version_count']
            and result['distinct_task_id_count'] == original['distinct_task_id_count']
            and result['original_proposal_count'] == original['original_proposal_count'],
            'Updated progress must preserve original lineage and earlier version population')
    tasks = [_task(left, right) for left, right in zip(original['task_histories'], result['task_histories'])]
    proposals = [_proposal(left, right) for left, right in zip(original['proposal_histories'], result['proposal_histories'])]
    planned = [row for row in tasks if row['task_planned_in_current_version']]
    counts = dict.fromkeys(progress.STATES[1:], 0)
    counts.update(Counter(row['current_progress_state'] for row in planned))
    before = original['versions'][-1]
    after = result['versions'][-1]
    lost = sum(row['local_acceptance_lost'] for row in planned)
    gained = sum(row['local_acceptance_newly_declared'] for row in planned)
    require(len(planned) == before['task_count'] == after['task_count']
            and counts == after['planned_task_progress_counts']
            and before['planned_tasks_with_local_acceptance_declared'] - lost + gained
                == after['planned_tasks_with_local_acceptance_declared'],
            'Updated current-stage task denominator differs')
    receipt = {
        'format': FORMAT, 'kind': kind, 'plan_lineage_sha256': original['plan_lineage_sha256'],
        'previous_lineage_progress_sha256': previous_pin, 'current_lineage_progress_sha256': result[progress.PIN],
        'retained_revision_sha256': revision_pin, 'current_version_number': original['version_count'],
        'current_plan_sha256': before['investigation_plan_sha256'],
        'previous_evidence_sha256': before['version_evidence_sha256'],
        'current_evidence_sha256': after['version_evidence_sha256'],
        'previous_acceptance_sha256': before['version_acceptance_sha256'],
        'current_acceptance_sha256': after['version_acceptance_sha256'],
        'previous_acceptance_scope_invalidated_by_evidence_revision':
            kind == KINDS[0] and before['version_acceptance_sha256'] is not None,
        'earlier_version_count_unchanged': original['version_count'] - 1,
        'current_planned_task_count': len(planned), 'original_proposal_count': len(proposals),
        'previous_current_version_local_acceptance_count': before['planned_tasks_with_local_acceptance_declared'],
        'current_version_local_acceptance_count': after['planned_tasks_with_local_acceptance_declared'],
        'local_acceptance_lost_count': lost, 'local_acceptance_newly_declared_count': gained,
        'current_task_progress_counts': counts, 'tasks': tasks, 'proposals': proposals,
        'earlier_version_progress_preserved': True, 'prior_version_acceptance_inherited': False,
        'actual_task_execution_verified': False, 'measurement_truth_verified': False,
        'historical_completeness_verified': False, 'business_outcome_verified': False,
        'production_deployment_approved': False, 'execution_authorized': False,
        'external_distribution_authorized': False, 'resolved_original_action_count': 0,
    }
    receipt[PIN] = digest(receipt)
    require(len(canonical(receipt)) <= MAX_REPORT_BYTES, 'Private version transition exceeds byte budget')
    return result, receipt
