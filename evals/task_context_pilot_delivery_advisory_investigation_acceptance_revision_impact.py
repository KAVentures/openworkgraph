"""Reconcile local acceptance changes after recomputing the same evidence population.

This projection uses exact old/new acceptance reports and a patch receipt.
The caller independently reproduces both reports from original declarations.
Changes in dependent dispositions are retained even when their own local
review declaration did not change.
"""
from collections import Counter
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_investigation_acceptance_patch as patch
from . import task_context_pilot_delivery_advisory_investigation_release_facts as facts

SOURCE_FORMAT = 'openworkgraph.delivery-advisory-investigation-acceptance.v1'
SOURCE_PIN = 'advisory_investigation_acceptance_sha256'
FORMAT = 'openworkgraph.delivery-advisory-investigation-acceptance-revision-impact.v1'
PIN = 'advisory_investigation_acceptance_revision_impact_sha256'
DISPOSITIONS = ('pending_review', 'review_declined', 'more_evidence_requested',
                'criteria_not_met', 'predecessor_acceptance_missing', 'local_acceptance_declared')
IMPACTS = ('unchanged_declaration_and_disposition', 'direct_declaration_edit',
           'predecessor_disposition_changed', 'predecessor_gap_changed')
MAX_REPORT_BYTES = 2 * 1024 * 1024
require = patch.require
digest = patch.digest
canonical = patch.canonical


def _pinned(value, expected, field, format_name):
    require(isinstance(value, dict) and facts.pin(expected) and value.get(field) == expected
            and value['format'] == format_name
            and digest({key: item for key, item in value.items() if key != field}) == expected
            and value.get('execution_authorized') is False
            and value.get('external_distribution_authorized') is False
            and type(value.get('resolved_original_action_count')) is int
            and value['resolved_original_action_count'] == 0,
            'Independent exact unresolved acceptance revision source required')


def _declaration(row):
    return {key: deepcopy(row[key]) for key in ('task_id', 'task_sha256', 'task_evidence_sha256',
            'declared_reviewer_label', 'state', 'review_date', 'note')}


def _source(report, expected, plan_pin, evidence_pin, declaration_pin):
    _pinned(report, expected, SOURCE_PIN, SOURCE_FORMAT)
    require(report['investigation_plan_sha256'] == plan_pin
            and report['investigation_evidence_sha256'] == evidence_pin
            and report['acceptance_declaration_sha256'] == declaration_pin
            and all(report.get(key) is False for key in ('reviewer_identity_verified',
                'reviewer_independence_verified', 'measurement_truth_verified', 'actual_task_execution_verified',
                'policy_approval_verified', 'production_deployment_approved', 'historical_completeness_verified')),
            'Retained acceptance report scope or authority differs')
    rows = report['tasks']
    require(isinstance(rows, list) and len(rows) == report['task_count'] <= patch.MAX_TASKS,
            'Original acceptance task denominator differs')
    declarations = [_declaration(row) for row in rows]
    original = {'format': patch.DECLARATION, 'investigation_plan_sha256': plan_pin,
                'investigation_evidence_sha256': evidence_pin, 'tasks': declarations}
    patch._source(plan_pin, evidence_pin, original, declaration_pin)
    index = {row['task_id']: row for row in rows}
    states = dict.fromkeys(DISPOSITIONS, 0)
    declared = dict.fromkeys(patch.STATES, 0)
    for row in rows:
        state = row['acceptance_disposition']
        deps = row['depends_on']
        require(state in states and isinstance(deps, list) and len(set(deps)) == len(deps)
                and row['task_id'] not in deps and set(deps) <= set(index)
                and row['execution_authorized'] is False,
                'Original acceptance dependency or disposition differs')
        states[state] += 1
        declared[row['state']] += 1
        missing = [name for name in deps if index[name]['acceptance_disposition'] != DISPOSITIONS[-1]]
        require(row['predecessors_without_local_acceptance'] == missing,
                'Original predecessor acceptance gap differs')
        expected_state = {'pending': DISPOSITIONS[0], 'decline_evidence': DISPOSITIONS[1],
                          'request_more_evidence': DISPOSITIONS[2]}.get(row['state'])
        if expected_state is None:
            require(row['original_task_evidence_disposition'] == 'declared_criteria_met',
                    'Acceptance declaration lacks met original criteria')
            expected_state = DISPOSITIONS[4] if missing else DISPOSITIONS[5]
        require(state == expected_state, 'Original reconciled acceptance disposition differs')
    require(states == report['acceptance_disposition_counts'] and declared == report['declared_review_counts']
            and report['all_tasks_have_local_acceptance_declared'] is (
                bool(rows) and states[DISPOSITIONS[-1]] == len(rows)),
            'Original acceptance summary differs')
    return index


def _order(index):
    remaining = list(index)
    emitted = set()
    result = []
    while remaining:
        ready = [name for name in remaining if set(index[name]['depends_on']) <= emitted]
        require(bool(ready), 'Original acceptance dependency cycle')
        for name in ready:
            emitted.add(name)
            remaining.remove(name)
            result.append(name)
    return result


def project(old, old_pin, new, new_pin, receipt, receipt_pin):
    _pinned(receipt, receipt_pin, patch.PIN, patch.FORMAT)
    plan_pin, evidence_pin = receipt['investigation_plan_sha256'], receipt['investigation_evidence_sha256']
    before = _source(old, old_pin, plan_pin, evidence_pin, receipt['previous_acceptance_declaration_sha256'])
    after = _source(new, new_pin, plan_pin, evidence_pin, receipt['current_acceptance_declaration_sha256'])
    require(old_pin != new_pin and list(before) == list(after)
            and receipt['task_count'] == len(before)
            and isinstance(receipt['tasks'], list) and len(receipt['tasks']) == len(before),
            'Acceptance revision must preserve the exact original task population')
    require(receipt.get('dependency_acceptance_recomputed') is False,
            'Expected the original declaration-only patch receipt')
    headers = {}
    for (name, left), row in zip(before.items(), receipt['tasks']):
        right = after[name]
        old_decl, new_decl = _declaration(left), _declaration(right)
        require(row['task_id'] == name and row['task_sha256'] == left['task_sha256'] == right['task_sha256']
                and row['task_evidence_sha256'] == left['task_evidence_sha256'] == right['task_evidence_sha256']
                and row['previous_task_declaration_sha256'] == digest(old_decl)
                and row['current_task_declaration_sha256'] == digest(new_decl)
                and row['previous_state'] == left['state'] and row['current_state'] == right['state']
                and row['changed'] is (old_decl != new_decl)
                and left['declared_reviewer_label'] == right['declared_reviewer_label']
                and left['depends_on'] == right['depends_on']
                and left['original_task_evidence_disposition'] == right['original_task_evidence_disposition'],
                'Patch receipt does not bind exact old/new acceptance declarations')
        headers[name] = row
    require(receipt['edited_task_count'] == sum(row['changed'] for row in headers.values()),
            'Original review edit denominator differs')
    order = _order(before)
    direct = {name for name, row in headers.items() if row['changed']}
    ancestors = {}
    results = []
    for name in order:
        left, right, header = before[name], after[name], headers[name]
        affected = {ancestor for dep in right['depends_on'] for ancestor in ancestors[dep]}
        ancestors[name] = affected | ({name} if name in direct else set())
        old_state, new_state = left['acceptance_disposition'], right['acceptance_disposition']
        old_missing = left['predecessors_without_local_acceptance']
        new_missing = right['predecessors_without_local_acceptance']
        if header['changed']:
            state = IMPACTS[1]
        elif old_state != new_state:
            require(bool(affected), 'Unedited task disposition changed without changed ancestor declaration')
            state = IMPACTS[2]
        elif old_missing != new_missing:
            require(bool(affected), 'Unedited task predecessor gap changed without changed ancestor declaration')
            state = IMPACTS[3]
        else:
            state = IMPACTS[0]
        results.append({
            'task_id': name, 'task_sha256': left['task_sha256'], 'task_evidence_sha256': left['task_evidence_sha256'],
            'previous_declared_state': left['state'], 'current_declared_state': right['state'],
            'previous_acceptance_disposition': old_state, 'current_acceptance_disposition': new_state,
            'previous_predecessors_without_local_acceptance': list(old_missing),
            'current_predecessors_without_local_acceptance': list(new_missing),
            'directly_edited': header['changed'], 'changed_ancestor_declaration_task_ids': sorted(affected),
            'impact': state,
            'local_acceptance_lost': old_state == DISPOSITIONS[-1] and new_state != DISPOSITIONS[-1],
            'local_acceptance_newly_declared': old_state != DISPOSITIONS[-1] and new_state == DISPOSITIONS[-1],
            'execution_authorized': False,
        })
    counts = dict.fromkeys(IMPACTS, 0)
    counts.update(Counter(row['impact'] for row in results))
    lost = sum(row['local_acceptance_lost'] for row in results)
    gained = sum(row['local_acceptance_newly_declared'] for row in results)
    old_count = old['acceptance_disposition_counts'][DISPOSITIONS[-1]]
    new_count = new['acceptance_disposition_counts'][DISPOSITIONS[-1]]
    require(old_count - lost + gained == new_count and sum(counts.values()) == len(results),
            'Recomputed acceptance change counts do not reconcile')
    result = {'format': FORMAT, 'investigation_plan_sha256': plan_pin, 'investigation_evidence_sha256': evidence_pin,
              'previous_acceptance_sha256': old_pin, 'current_acceptance_sha256': new_pin,
              'acceptance_patch_sha256': receipt_pin, 'task_count': len(results), 'impact_counts': counts,
              'previous_local_acceptance_count': old_count, 'current_local_acceptance_count': new_count,
              'local_acceptance_lost_count': lost, 'local_acceptance_newly_declared_count': gained,
              'dependency_acceptance_recomputed': True, 'tasks': results,
              'reviewer_identity_verified': False, 'measurement_truth_verified': False,
              'actual_task_execution_verified': False, 'production_deployment_approved': False,
              'business_outcome_verified': False, 'execution_authorized': False,
              'external_distribution_authorized': False, 'resolved_original_action_count': 0}
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_REPORT_BYTES, 'Acceptance impact report exceeds private byte budget')
    return result
