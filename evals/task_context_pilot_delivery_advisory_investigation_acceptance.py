"""Reconcile explicit independent local review of investigation evidence.

This module verifies exact correspondence and dependency order. A reviewer
label is not authentication, and a declaration of evidence acceptance is
not execution permission, a business result, or deployment approval.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_investigation_plan as planning
from . import task_context_pilot_delivery_advisory_investigation_evidence as intake
from . import task_context_pilot_delivery_advisory_mixed_human_projection as human

DECLARATION = 'openworkgraph.delivery-advisory-investigation-acceptance-declaration.v1'
FORMAT = 'openworkgraph.delivery-advisory-investigation-acceptance.v1'
PIN = 'advisory_investigation_acceptance_sha256'
STATES = ('pending', 'accept_declared_evidence', 'request_more_evidence', 'decline_evidence')
DISPOSITIONS = ('pending_review', 'review_declined', 'more_evidence_requested',
                'criteria_not_met', 'predecessor_acceptance_missing', 'local_acceptance_declared')
MAX_DECLARATION = 512 * 1024
require = planning.require
digest = planning.digest
canonical = planning.canonical
exact = planning.exact
pin = planning.pin


def source(plan, plan_pin, report, expected):
    originals = intake.source(plan, plan_pin)
    human._check_digest(report, intake.PIN, expected)
    require(report['format'] == intake.FORMAT
            and report['investigation_plan_sha256'] == plan_pin
            and all(report.get(key) is False for key in
                    ('actual_task_execution_verified', 'measurement_truth_verified',
                     'artifact_authenticity_verified', 'independent_human_acceptance_verified',
                     'historical_completeness_verified', 'policy_approval_verified',
                     'external_distribution_authorized', 'execution_authorized'))
            and type(report.get('resolved_original_action_count')) is int
            and report['resolved_original_action_count'] == 0,
            'Expected unresolved evidence report for the exact investigation plan')
    rows = report['tasks']
    require(isinstance(rows, list) and len(rows) == len(originals) == report['task_count'],
            'Original task evidence population differs')
    counts = dict.fromkeys(intake.TASK_DISPOSITIONS, 0)
    for task, row in zip(originals, rows):
        require(row['task_id'] == task['task_id'] and row['task_sha256'] == task['task_sha256']
                and row['depends_on'] == task['depends_on']
                and row['original_proposal_numbers'] == task['proposal_numbers']
                and row['evidence_disposition'] in counts
                and row['execution_authorized'] is False
                and row['actual_task_execution_verified'] is False,
                'Original task evidence correspondence differs')
        counts[row['evidence_disposition']] += 1
        require(len(row['criteria']) == len(task['criteria']) == row['criterion_count'],
                'Original task criterion population differs')
        for criterion, evidence in zip(task['criteria'], row['criteria']):
            require(all(evidence[key] == criterion[key] for key in criterion)
                    and evidence['measurement_truth_verified'] is False
                    and evidence['disposition'] in intake.CRITERION_STATES,
                    'Original task criterion evidence differs')
    require(counts == report['task_disposition_counts'], 'Original task evidence counts differ')
    return list(zip(originals, rows))


def declaration(plan, plan_pin, report, expected):
    originals = source(plan, plan_pin, report, expected)
    return {
        'format': DECLARATION,
        'investigation_plan_sha256': plan_pin, 'investigation_evidence_sha256': expected,
        'tasks': [{
            'task_id': task['task_id'], 'task_sha256': task['task_sha256'],
            'task_evidence_sha256': digest(row),
            'declared_reviewer_label': task['independent_reviewer_label'],
            'state': 'pending', 'review_date': None, 'note': None,
        } for task, row in originals],
    }


def _row(original, evidence, declared):
    exact(declared, ('task_id', 'task_sha256', 'task_evidence_sha256',
                     'declared_reviewer_label', 'state', 'review_date', 'note'))
    require(declared['task_id'] == original['task_id']
            and declared['task_sha256'] == original['task_sha256']
            and declared['task_evidence_sha256'] == digest(evidence)
            and declared['declared_reviewer_label'] == original['independent_reviewer_label']
            and declared['state'] in STATES,
            'Independent review declaration does not bind exact original task evidence')
    state = declared['state']
    if state == 'pending':
        require(declared['review_date'] is None and declared['note'] is None,
                'Pending review cannot contain decision metadata')
    else:
        planning.day(declared['review_date'])
        planning.text(declared['note'], human.MAX_NOTE)
    if state == 'accept_declared_evidence':
        require(evidence['evidence_disposition'] == 'declared_criteria_met',
                'Local acceptance requires all original declared criteria and artifacts')
    return {
        **deepcopy(declared),
        'original_task_evidence_disposition': evidence['evidence_disposition'],
        'original_proposal_numbers': list(original['proposal_numbers']),
        'depends_on': list(original['depends_on']),
        'declared_owner_label': original['owner_label'],
        'declared_due_date': original['due_date'],
        'review_date_after_declared_due_date': (
            None if declared['review_date'] is None else declared['review_date'] > original['due_date']),
        'reviewer_identity_verified': False, 'reviewer_independence_verified': False,
        'execution_authorized': False,
    }


def project(plan, plan_pin, report, report_pin, value, declaration_pin):
    """Retain every task disposition and conservatively reconcile dependencies."""
    originals = source(plan, plan_pin, report, report_pin)
    exact(value, ('format', 'investigation_plan_sha256', 'investigation_evidence_sha256', 'tasks'))
    require(pin(declaration_pin) and digest(value) == declaration_pin
            and len(canonical(value)) <= MAX_DECLARATION,
            'Independent exact acceptance declaration required')
    require(value['format'] == DECLARATION
            and value['investigation_plan_sha256'] == plan_pin
            and value['investigation_evidence_sha256'] == report_pin
            and isinstance(value['tasks'], list) and len(value['tasks']) == len(originals),
            'Review declaration does not bind original evidence population')
    rows = [_row(task, evidence, row) for (task, evidence), row in zip(originals, value['tasks'])]
    by_id = {row['task_id']: row for row in rows}
    states = {}
    for key in plan['declared_topological_task_order']:
        row = by_id[key]
        missing = [dep for dep in row['depends_on'] if states[dep] != DISPOSITIONS[-1]]
        state = row['state']
        if state == 'pending':
            disposition = DISPOSITIONS[0]
        elif state == 'decline_evidence':
            disposition = DISPOSITIONS[1]
        elif state == 'request_more_evidence':
            disposition = DISPOSITIONS[2]
        elif row['original_task_evidence_disposition'] != 'declared_criteria_met':
            disposition = DISPOSITIONS[3]
        elif missing:
            disposition = DISPOSITIONS[4]
        else:
            require(all(by_id[dep]['review_date'] <= row['review_date'] for dep in row['depends_on']),
                    'Dependent acceptance date precedes a declared predecessor acceptance date')
            disposition = DISPOSITIONS[5]
        row['predecessors_without_local_acceptance'] = missing
        row['acceptance_disposition'] = disposition
        states[key] = disposition
    counts = dict.fromkeys(DISPOSITIONS, 0)
    counts.update(Counter(states.values()))
    declared_counts = dict.fromkeys(STATES, 0)
    declared_counts.update(Counter(row['state'] for row in rows))
    result = {
        'format': FORMAT, 'investigation_plan_sha256': plan_pin,
        'investigation_evidence_sha256': report_pin,
        'acceptance_declaration_sha256': declaration_pin,
        'task_count': len(rows), 'declared_review_counts': declared_counts,
        'acceptance_disposition_counts': counts, 'tasks': rows,
        'all_tasks_have_local_acceptance_declared': bool(rows) and counts[DISPOSITIONS[-1]] == len(rows),
        'no_planned_tasks': not rows,
        'reviewer_identity_verified': False, 'reviewer_independence_verified': False,
        'measurement_truth_verified': False, 'actual_task_execution_verified': False,
        'policy_approval_verified': False, 'production_deployment_approved': False,
        'historical_completeness_verified': False, 'external_distribution_authorized': False,
        'execution_authorized': False, 'resolved_original_action_count': 0,
        'interpretation': ('Declared local evidence acceptance only, reconciled against original '
                           'criteria and dependency order. Distinct labels do not establish reviewer '
                           'identity or independence. No deployment approval or business result is inferred.'),
    }
    result[PIN] = digest(result)
    return result
