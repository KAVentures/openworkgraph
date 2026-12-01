"""Build a private, version-bound local investigation worklist.

The operator independently verifies the full original version lineage.
This projection retains every current task in declared dependency order
and describes exact missing evidence slots and local review declarations.
It is not a task execution engine, scheduler or policy authorization.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_investigation_plan as planning
from . import task_context_pilot_delivery_advisory_investigation_evidence as intake
from . import task_context_pilot_delivery_advisory_investigation_acceptance as acceptance
from . import task_context_pilot_delivery_advisory_investigation_status as status
from . import task_context_pilot_delivery_advisory_investigation_plan_lineage_progress as progress
from . import task_context_pilot_delivery_advisory_investigation_lineage_query as query

FORMAT = 'openworkgraph.delivery-advisory-investigation-lineage-worklist.v1'
PIN = 'advisory_investigation_lineage_worklist_sha256'
MAX_REPORT_BYTES = 2 * 1024 * 1024
ACTIONS = ('retain_current_local_acceptance', 'inspect_declared_block', 'inspect_predecessor_evidence',
           'declare_current_version_evidence', 'retain_missing_artifacts', 'declare_missing_observations',
           'inspect_unmet_thresholds', 'declare_current_version_acceptance', 'inspect_predecessor_acceptance',
           'inspect_declined_evidence', 'obtain_more_evidence', 'inspect_local_review')
require = planning.require
digest = planning.digest
canonical = planning.canonical


def _action(task, missing_predecessor_evidence, missing_predecessor_acceptance):
    evidence = task['evidence_disposition']
    review = task['acceptance_disposition']
    if review == acceptance.DISPOSITIONS[-1]:
        require(evidence == intake.TASK_DISPOSITIONS[-1] and not missing_predecessor_acceptance,
                'Accepted task has incomplete original criteria or predecessor acceptance')
        return ACTIONS[0]
    if evidence == 'blocked_declared':
        return ACTIONS[1]
    if missing_predecessor_evidence:
        return ACTIONS[2]
    if evidence is None or evidence == 'not_started_declared':
        return ACTIONS[3]
    if evidence == 'missing_required_artifact':
        return ACTIONS[4]
    if evidence == 'missing_numeric_observation':
        return ACTIONS[5]
    if evidence == 'threshold_not_met':
        return ACTIONS[6]
    require(evidence == intake.TASK_DISPOSITIONS[-1], 'Unexpected original evidence disposition')
    if review is None or review == 'pending_review':
        return ACTIONS[7] if not missing_predecessor_acceptance else ACTIONS[8]
    if review == 'predecessor_acceptance_missing':
        return ACTIONS[8]
    if review == 'review_declined':
        return ACTIONS[9]
    if review == 'more_evidence_requested':
        return ACTIONS[10]
    require(review == 'criteria_not_met', 'Unexpected original acceptance disposition')
    return ACTIONS[11]


def _slots(task, evidence):
    artifacts, criteria = [], []
    observed = {} if evidence is None else {row['artifact_id']: row for row in evidence['artifacts']}
    measured = {} if evidence is None else {row['criterion_id']: row for row in evidence['criteria']}
    if evidence is not None:
        require(len(observed) == len(task['required_artifacts']) == len(evidence['artifacts'])
                and len(measured) == len(task['criteria']) == len(evidence['criteria']),
                'Original evidence slot population differs')
    for row in task['required_artifacts']:
        value = observed.get(row['artifact_id'])
        if evidence is not None:
            require(value is not None and value['kind'] == row['kind']
                    and value['state'] in intake.ARTIFACT_STATES,
                    'Original required artifact slot differs')
        artifacts.append({'artifact_id': row['artifact_id'], 'kind': row['kind'],
                          'declared_state': value['state'] if value is not None else None,
                          'exact_retained_bytes_verified': value['exact_retained_bytes_verified'] if value is not None else None,
                          'retained_bytes_sha256': value['bytes_sha256'] if value is not None else None,
                          'retained_byte_count': value['byte_count'] if value is not None else None})
    for row in task['criteria']:
        value = measured.get(row['criterion_id'])
        if evidence is not None:
            require(value is not None and all(value[key] == row[key] for key in row),
                    'Original numeric criterion correspondence differs')
        criteria.append({**deepcopy(row), 'declared_observed_value': value['declared_observed_value'] if value is not None else None,
                         'criterion_disposition': value['disposition'] if value is not None else None,
                         'observation_artifact_bytes_sha256': value['observation_artifact_bytes_sha256'] if value is not None else None,
                         'measurement_truth_verified': False})
    return artifacts, criteria


def project(report, expected, plan, plan_pin, stage):
    population, _, size, _ = query._source(report, expected)
    version = report['versions'][-1]
    require(version['investigation_plan_sha256'] == plan_pin
            and plan['human_review_sha256'] == report['human_review_sha256']
            and stage == progress.stage(plan_pin, stage['evidence'], stage['evidence_pin'],
                                       stage['acceptance'], stage['acceptance_pin'])
            and stage['evidence_pin'] == version['version_evidence_sha256']
            and stage['acceptance_pin'] == version['version_acceptance_sha256'],
            'Worklist requires exact current version and retained stage sources')
    evidence, review = stage['evidence'], stage['acceptance']
    status_rows = status._population(plan, plan_pin, evidence, stage['evidence_pin'], review, stage['acceptance_pin'])
    statuses = {row['task_id']: row for row in status_rows['task']}
    tasks = {row['task_id']: row for row in plan['tasks']}
    original = {row['task_id']: row for row in population['task_occurrence']
                if row['version_number'] == size and row['task_sha256'] is not None}
    require(set(original) == set(statuses) == set(tasks)
            and len(tasks) == version['task_count'], 'Current version task population differs')
    evidence_rows = {} if evidence is None else {row['task_id']: row for row in evidence['tasks']}
    rows = []
    for name in plan['declared_topological_task_order']:
        task, observed, occurrence = tasks[name], statuses[name], original[name]
        require(task['task_sha256'] == observed['task_sha256'] == occurrence['task_sha256']
                and observed['task_evidence_sha256'] == occurrence['task_evidence_sha256']
                and observed['task_acceptance_sha256'] == occurrence['task_acceptance_sha256']
                and observed['evidence_disposition'] == occurrence['evidence_disposition']
                and observed['acceptance_disposition'] == occurrence['acceptance_disposition'],
                'Current worklist task differs from exact retained progress')
        missing_evidence = [dep for dep in task['depends_on']
                            if statuses[dep]['evidence_disposition'] != intake.TASK_DISPOSITIONS[-1]]
        missing_acceptance = [dep for dep in task['depends_on']
                              if statuses[dep]['acceptance_disposition'] != acceptance.DISPOSITIONS[-1]]
        operation = _action(observed, missing_evidence, missing_acceptance)
        artifacts, criteria = _slots(task, evidence_rows.get(name))
        rows.append({
            'task_id': name, 'task_sha256': task['task_sha256'], 'proposal_numbers': list(task['proposal_numbers']),
            'mode': task['mode'], 'declared_due_date': task['due_date'], 'depends_on': list(task['depends_on']),
            'progress_state': occurrence['progress_state'], 'contract_generation': occurrence['contract_generation'],
            'dependency_impact': occurrence['dependency_impact'],
            'changed_ancestor_task_ids': list(occurrence['changed_ancestor_task_ids']),
            'last_earlier_version_with_local_acceptance': occurrence['last_earlier_version_with_local_acceptance'],
            'earlier_acceptance_exists_but_current_version_not_accepted':
                occurrence['earlier_acceptance_exists_but_current_version_not_accepted'],
            'evidence_disposition': observed['evidence_disposition'],
            'acceptance_disposition': observed['acceptance_disposition'],
            'predecessors_without_current_declared_criteria_met': missing_evidence,
            'predecessors_without_current_local_acceptance': missing_acceptance,
            'required_artifact_count': len(artifacts),
            'retained_artifact_count': observed['retained_artifact_count'],
            'artifacts': artifacts, 'criteria': criteria,
            'suggested_local_operation': operation,
            'current_version_evidence_sha256': stage['evidence_pin'],
            'current_version_acceptance_sha256': stage['acceptance_pin'],
            'execution_authorized': False,
        })
    counts = dict.fromkeys(ACTIONS, 0)
    counts.update(Counter(row['suggested_local_operation'] for row in rows))
    require(sum(counts.values()) == len(rows) and counts[ACTIONS[0]] == version['planned_tasks_with_local_acceptance_declared'],
            'Current worklist population does not reconcile with retained progress')
    proposals = [{key: deepcopy(row[key]) for key in ('proposal_number', 'proposal_sha256',
                   'declared_human_disposition', 'task_ids', 'progress_state', 'linked_task_count',
                   'linked_accepted_task_count')}
                 for row in population['proposal_occurrence'] if row['version_number'] == size]
    result = {
        'format': FORMAT, 'lineage_progress_sha256': expected, 'current_version_number': size,
        'current_plan_sha256': plan_pin, 'current_evidence_sha256': stage['evidence_pin'],
        'current_acceptance_sha256': stage['acceptance_pin'], 'current_planned_task_count': len(rows),
        'original_proposal_count': len(proposals), 'local_operation_counts': counts,
        'tasks_without_current_local_acceptance_count': len(rows) - counts[ACTIONS[0]],
        'previously_accepted_tasks_without_current_acceptance_count': sum(
            row['earlier_acceptance_exists_but_current_version_not_accepted'] for row in rows),
        'tasks': rows, 'proposals': proposals,
        'prior_evidence_carried_forward': False, 'prior_acceptance_carried_forward': False,
        'actual_task_execution_verified': False, 'measurement_truth_verified': False,
        'production_deployment_approved': False, 'business_outcome_verified': False,
        'external_distribution_authorized': False, 'execution_authorized': False,
        'resolved_original_action_count': 0,
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT_BYTES, 'Private current-version worklist exceeds byte budget')
    return result
