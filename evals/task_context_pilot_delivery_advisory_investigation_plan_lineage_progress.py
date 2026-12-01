"""Version-bound evidence and acceptance across an exact investigation lineage.

Every plan occurrence has its own optional retained evidence and acceptance
population. Missing reports are not zero counts, and matching task contracts
do not transfer an earlier version's acceptance.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_investigation_plan_lineage as lineage
from . import task_context_pilot_delivery_advisory_investigation_plan as planning
from . import task_context_pilot_delivery_advisory_investigation_evidence as intake
from . import task_context_pilot_delivery_advisory_investigation_acceptance as acceptance
from . import task_context_pilot_delivery_advisory_investigation_status as status

FORMAT = 'openworkgraph.delivery-advisory-investigation-lineage-progress.v1'
PIN = 'advisory_investigation_lineage_progress_sha256'
MAX_REPORT_BYTES = 16 * 1024 * 1024
STATES = ('task_not_planned_in_version', 'evidence_report_not_retained', 'declared_criteria_incomplete',
          'acceptance_report_not_retained', 'declared_acceptance_incomplete', 'local_acceptance_declared')
PROPOSAL_STATES = ('pending_human_declaration', 'more_context_declared', 'declined',
                   'investigation_not_planned', *STATES[1:])
require = lineage.require
digest = lineage.digest
canonical = lineage.canonical


def stage(plan_pin, evidence=None, evidence_pin=None, review=None, review_pin=None):
    require(planning.pin(plan_pin) and ((evidence is None) == (evidence_pin is None))
            and ((review is None) == (review_pin is None))
            and (review is None or evidence is not None)
            and (evidence_pin is None or planning.pin(evidence_pin))
            and (review_pin is None or planning.pin(review_pin)),
            'Explicit version-specific evidence and acceptance presence required')
    return {'investigation_plan_sha256': plan_pin, 'evidence': evidence, 'evidence_pin': evidence_pin,
            'acceptance': review, 'acceptance_pin': review_pin}


def _population(plans, stages):
    require(isinstance(stages, (tuple, list)) and len(stages) == len(plans),
            'Every retained plan version requires an explicit stage entry')
    populations = []
    for (plan, pin), row in zip(plans, stages):
        require(isinstance(row, dict) and set(row) == {'investigation_plan_sha256', 'evidence',
                'evidence_pin', 'acceptance', 'acceptance_pin'}
                and row == stage(pin, row['evidence'], row['evidence_pin'], row['acceptance'], row['acceptance_pin']),
                'Progress stage refers to another plan version')
        evidence, epin, review, rpin = row['evidence'], row['evidence_pin'], row['acceptance'], row['acceptance_pin']
        population = status._population(plan, pin, evidence, epin, review, rpin)
        task_rows = population['task']
        require(len(task_rows) == plan['task_count'], 'Version task population differs')
        by_id = {task['task_id']: task for task in task_rows}
        require(len(by_id) == len(task_rows), 'Duplicate version task identity')
        populations.append(by_id)
    return populations


def _state(task):
    if task is None:
        return STATES[0]
    if task['evidence_disposition'] is None:
        return STATES[1]
    if task['evidence_disposition'] != intake.TASK_DISPOSITIONS[-1]:
        return STATES[2]
    if task['acceptance_disposition'] is None:
        return STATES[3]
    if task['acceptance_disposition'] != acceptance.DISPOSITIONS[-1]:
        return STATES[4]
    return STATES[5]


def _counts(values, allowed):
    result = dict.fromkeys(allowed, 0)
    result.update(Counter(values))
    require(set(result) == set(allowed), 'Unsupported original progress state')
    return result


def _occurrence(row, task, stage_row):
    require((task is None) == (row['task_sha256'] is None)
            and (task is None or task['task_sha256'] == row['task_sha256']),
            'Version-specific task does not correspond to exact lineage occurrence')
    evidence_pin = stage_row['evidence_pin']
    acceptance_pin = stage_row['acceptance_pin']
    if task is not None:
        require((task['task_evidence_sha256'] is None) == (evidence_pin is None)
                and (task['task_acceptance_sha256'] is None) == (acceptance_pin is None),
                'Retained task report presence differs from version declaration')
    return {
        **deepcopy(row), 'progress_state': _state(task),
        'version_evidence_sha256': evidence_pin, 'version_acceptance_sha256': acceptance_pin,
        'task_evidence_sha256': task['task_evidence_sha256'] if task is not None else None,
        'task_acceptance_sha256': task['task_acceptance_sha256'] if task is not None else None,
        'required_artifact_count': task['required_artifact_count'] if task is not None else None,
        'retained_artifact_count': task['retained_artifact_count'] if task is not None else None,
        'criterion_count': task['criterion_count'] if task is not None else None,
        'criterion_counts': deepcopy(task['criterion_counts']) if task is not None else None,
        'evidence_disposition': task['evidence_disposition'] if task is not None else None,
        'acceptance_disposition': task['acceptance_disposition'] if task is not None else None,
        'previous_version_local_acceptance_inherited': False,
        'execution_authorized': False,
    }


def _task(history, populations, stages):
    name = history['task_id']
    occurrences = [_occurrence(row, population.get(name), stage_row)
                   for row, population, stage_row in zip(history['occurrences'], populations, stages)]
    previous_accepted = None
    for row in occurrences:
        row['last_earlier_version_with_local_acceptance'] = previous_accepted
        row['earlier_acceptance_exists_but_current_version_not_accepted'] = (
            previous_accepted is not None and row['task_sha256'] is not None and row['progress_state'] != STATES[-1])
        if row['progress_state'] == STATES[-1]:
            previous_accepted = row['version_number']
    counts = _counts((row['progress_state'] for row in occurrences), STATES)
    return {'task_id': name, 'contract_generation_count': history['contract_generation_count'],
            'retained_version_count': history['retained_version_count'],
            'local_acceptance_declared_version_count': counts[STATES[-1]],
            'progress_state_counts': counts, 'occurrences': occurrences}


def _proposal(history, populations):
    rows = []
    for item, population in zip(history['versions'], populations):
        state = history['declared_human_disposition']
        ids = item['task_ids']
        linked = [_state(population[name]) for name in ids]
        if state != 'investigate':
            require(not linked, 'Ineligible original proposal has planned tasks')
            progress = {'pending': PROPOSAL_STATES[0], 'need_more_context': PROPOSAL_STATES[1],
                        'decline': PROPOSAL_STATES[2]}[state]
        elif not linked:
            progress = PROPOSAL_STATES[3]
        else:
            progress = min(linked, key=STATES.index)
        rows.append({**deepcopy(item), 'progress_state': progress,
                     'linked_task_count': len(linked), 'linked_accepted_task_count': linked.count(STATES[-1]),
                     'original_action_resolved': False, 'execution_authorized': False})
    return {**{key: deepcopy(value) for key, value in history.items() if key != 'versions'}, 'versions': rows}


def project(plans, amendments, stages):
    original = lineage.project(plans, amendments)
    populations = _population(plans, stages)
    histories = [_task(history, populations, stages) for history in original['task_histories']]
    proposals = [_proposal(history, populations) for history in original['proposal_histories']]
    versions = []
    for index, (version, row, population) in enumerate(zip(original['versions'], stages, populations)):
        counts = _counts((_state(task) for task in population.values()), STATES[1:])
        proposal_counts = _counts((history['versions'][index]['progress_state'] for history in proposals),
                                  PROPOSAL_STATES)
        require(sum(counts.values()) == version['task_count'], 'Version progress denominator differs')
        versions.append({
            **deepcopy(version), 'version_evidence_sha256': row['evidence_pin'],
            'version_acceptance_sha256': row['acceptance_pin'],
            'evidence_report_retained': row['evidence'] is not None,
            'acceptance_report_retained': row['acceptance'] is not None,
            'planned_task_progress_counts': counts, 'proposal_progress_counts': proposal_counts,
            'planned_tasks_with_local_acceptance_declared': counts[STATES[-1]],
            'all_planned_tasks_have_local_acceptance_declared': bool(population) and counts[STATES[-1]] == len(population),
            'prior_version_acceptance_inherited': False,
        })
    counts = _counts((row['progress_state'] for history in histories for row in history['occurrences']), STATES)
    require(sum(counts.values()) == len(histories) * len(versions),
            'Version task occurrence denominator differs')
    result = {
        'format': FORMAT, 'human_review_sha256': original['human_review_sha256'],
        'plan_lineage_sha256': original[lineage.PIN], 'version_count': len(versions),
        'distinct_task_id_count': len(histories), 'original_proposal_count': len(proposals),
        'task_occurrence_progress_counts': counts,
        'versions': versions, 'task_histories': histories, 'proposal_histories': proposals,
        'latest_version_number': len(versions),
        'latest_version_plan_sha256': versions[-1]['investigation_plan_sha256'],
        'latest_version_all_planned_tasks_have_local_acceptance_declared':
            versions[-1]['all_planned_tasks_have_local_acceptance_declared'],
        'prior_evidence_carried_forward': False, 'prior_acceptance_carried_forward': False,
        'actual_task_execution_verified': False, 'measurement_truth_verified': False,
        'reviewer_identity_verified': False, 'historical_completeness_verified': False,
        'chronological_order_verified': False, 'business_outcome_verified': False,
        'production_deployment_approved': False, 'external_distribution_authorized': False,
        'execution_authorized': False, 'resolved_original_action_count': 0,
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT_BYTES, 'Lineage progress exceeds private byte budget')
    return result
