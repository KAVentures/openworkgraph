"""Explicit, plan-bound edits to an investigation evidence declaration.

This pure projection accepts an independently verified complete declaration
and exact per-task and per-slot edit preconditions. It does not read or
validate artifact bytes; the filesystem authoring operator independently
reproduces the plan and verifies the entire resulting artifact population.
"""
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_investigation_release_decision as decision
from . import task_context_pilot_delivery_advisory_investigation_release_facts as facts

DECLARATION = 'openworkgraph.delivery-advisory-investigation-evidence-declaration.v1'
PATCH = 'openworkgraph.delivery-advisory-investigation-evidence-patch.v1'
FORMAT = 'openworkgraph.delivery-advisory-investigation-evidence-patch-report.v1'
PIN = 'advisory_investigation_evidence_patch_sha256'
TASK_STATES = ('not_started_declared', 'blocked_declared', 'evidence_retained_declared')
ARTIFACT_STATES = ('not_retained', 'retained')
MAX_TASKS = 64
MAX_ARTIFACTS = 12
MAX_ARTIFACT_BYTES = 2 * 1024 * 1024
MAX_TOTAL_ARTIFACT_BYTES = 32 * 1024 * 1024
MAX_DECLARATION_BYTES = 512 * 1024
MAX_PATCH_BYTES = 512 * 1024
MAX_REPORT_BYTES = 2 * 1024 * 1024
require = facts.require
canonical = decision.canonical
digest = decision.digest
exact = decision.exact


def _note(value):
    require(isinstance(value, str) and 1 <= len(value) <= 1000 and bool(value.strip())
            and all((ord(c) >= 32 and not 0xD800 <= ord(c) <= 0xDFFF) or c in '\n\t' for c in value),
            'Explicit bounded private blocked reason required')
    return value


def _slot(row):
    exact(row, ('artifact_id', 'state', 'bytes_sha256', 'byte_count'))
    decision._reviewer(row['artifact_id'])
    require(row['state'] in ARTIFACT_STATES, 'Unsupported artifact declaration state')
    if row['state'] == ARTIFACT_STATES[0]:
        require(row['bytes_sha256'] is None and row['byte_count'] is None,
                'Unretained artifact must have null digest and byte count')
    else:
        require(facts.pin(row['bytes_sha256']), 'Retained artifact requires exact byte digest')
        facts.integer(row['byte_count'], 1, MAX_ARTIFACT_BYTES)
    return row


def _task(row):
    exact(row, ('task_id', 'task_sha256', 'state', 'blocked_reason', 'artifacts'))
    decision._reviewer(row['task_id'])
    require(facts.pin(row['task_sha256']) and row['state'] in TASK_STATES,
            'Exact task identity and explicit evidence state required')
    if row['state'] == TASK_STATES[1]:
        _note(row['blocked_reason'])
    else:
        require(row['blocked_reason'] is None, 'Only blocked tasks may have a blocked reason')
    slots = row['artifacts']
    require(isinstance(slots, list) and 1 <= len(slots) <= MAX_ARTIFACTS,
            'Explicit bounded artifact slot population required')
    ids = [_slot(slot)['artifact_id'] for slot in slots]
    require(len(set(ids)) == len(ids), 'Duplicate artifact slot identity')
    require(row['state'] != TASK_STATES[0] or all(slot['state'] == ARTIFACT_STATES[0] for slot in slots),
            'Not-started task cannot retain evidence')
    return row


def _source(plan_pin, value, expected):
    exact(value, ('format', 'investigation_plan_sha256', 'tasks'))
    require(facts.pin(plan_pin) and facts.pin(expected) and digest(value) == expected
            and value['format'] == DECLARATION and value['investigation_plan_sha256'] == plan_pin
            and len(canonical(value)) <= MAX_DECLARATION_BYTES,
            'Independent exact original plan-bound evidence declaration required')
    rows = value['tasks']
    require(isinstance(rows, list) and len(rows) <= MAX_TASKS, 'Bounded task declaration population required')
    ids = [_task(row)['task_id'] for row in rows]
    require(len(set(name.casefold() for name in ids)) == len(ids), 'Duplicate original task identity')
    total = sum(slot['byte_count'] or 0 for row in rows for slot in row['artifacts'])
    require(total <= MAX_TOTAL_ARTIFACT_BYTES, 'Original retained evidence exceeds aggregate byte bound')
    return rows


def slot_edit(previous, state, bytes_sha256=None, byte_count=None):
    _slot(previous)
    value = {'artifact_id': previous['artifact_id'], 'previous_slot_sha256': digest(previous),
             'state': state, 'bytes_sha256': bytes_sha256, 'byte_count': byte_count}
    _slot({key: item for key, item in value.items() if key != 'previous_slot_sha256'})
    return value


def task_edit(previous, *, state, blocked_reason=None, slots=()):
    _task(previous)
    return {'task_id': previous['task_id'], 'task_sha256': previous['task_sha256'],
            'previous_task_declaration_sha256': digest(previous), 'state': state,
            'blocked_reason': blocked_reason, 'artifact_edits': deepcopy(list(slots))}


def patch(plan_pin, previous, previous_pin, edits):
    _source(plan_pin, previous, previous_pin)
    value = {'format': PATCH, 'investigation_plan_sha256': plan_pin,
             'previous_evidence_declaration_sha256': previous_pin, 'task_edits': deepcopy(list(edits))}
    project(plan_pin, previous, previous_pin, value, digest(value))
    return value


def _apply_task(previous, edit):
    exact(edit, ('task_id', 'task_sha256', 'previous_task_declaration_sha256', 'state',
                 'blocked_reason', 'artifact_edits'))
    require(edit['task_id'] == previous['task_id'] and edit['task_sha256'] == previous['task_sha256']
            and edit['previous_task_declaration_sha256'] == digest(previous),
            'Task edit precondition differs from exact original declaration')
    source = {slot['artifact_id']: slot for slot in previous['artifacts']}
    edits = edit['artifact_edits']
    require(isinstance(edits, list) and len(edits) <= len(source), 'Bounded explicit slot edits required')
    updated = {}
    changes = []
    for row in edits:
        exact(row, ('artifact_id', 'previous_slot_sha256', 'state', 'bytes_sha256', 'byte_count'))
        name = row['artifact_id']
        require(name in source and name not in updated and row['previous_slot_sha256'] == digest(source[name]),
                'Unknown, duplicate or stale original artifact slot')
        new = _slot({key: deepcopy(item) for key, item in row.items() if key != 'previous_slot_sha256'})
        require(new != source[name], 'Artifact edit must change the declared slot')
        updated[name] = new
        changes.append({'artifact_id': name, 'previous_slot_sha256': digest(source[name]),
                        'current_slot_sha256': digest(new), 'previous_state': source[name]['state'],
                        'current_state': new['state'], 'previous_bytes_sha256': source[name]['bytes_sha256'],
                        'current_bytes_sha256': new['bytes_sha256']})
    result = {**deepcopy(previous), 'state': edit['state'], 'blocked_reason': edit['blocked_reason'],
              'artifacts': [updated.get(slot['artifact_id'], deepcopy(slot)) for slot in previous['artifacts']]}
    _task(result)
    require(result != previous, 'Task edit must change the original declaration')
    return result, changes


def project(plan_pin, previous, previous_pin, value, patch_pin):
    """Return a complete current declaration plus exact categorical change receipt."""
    rows = _source(plan_pin, previous, previous_pin)
    exact(value, ('format', 'investigation_plan_sha256', 'previous_evidence_declaration_sha256', 'task_edits'))
    require(facts.pin(patch_pin) and digest(value) == patch_pin and len(canonical(value)) <= MAX_PATCH_BYTES
            and value['format'] == PATCH and value['investigation_plan_sha256'] == plan_pin
            and value['previous_evidence_declaration_sha256'] == previous_pin,
            'Independent exact plan-bound patch required')
    edits = value['task_edits']
    require(isinstance(edits, list) and 1 <= len(edits) <= len(rows), 'Explicit nonempty bounded task edits required')
    by_id = {row['task_id']: row for row in rows}
    updated, changes = {}, {}
    for edit in edits:
        require(isinstance(edit, dict) and 'task_id' in edit, 'Explicit task edit required')
        name = edit['task_id']
        require(name in by_id and name not in updated, 'Unknown or duplicate task edit identity')
        updated[name], changes[name] = _apply_task(by_id[name], edit)
    current = {**deepcopy(previous), 'tasks': [updated.get(row['task_id'], deepcopy(row)) for row in rows]}
    current_pin = digest(current)
    _source(plan_pin, current, current_pin)
    tasks = []
    for old, new in zip(rows, current['tasks']):
        name = old['task_id']
        tasks.append({'task_id': name, 'task_sha256': old['task_sha256'],
                      'previous_task_declaration_sha256': digest(old), 'current_task_declaration_sha256': digest(new),
                      'previous_state': old['state'], 'current_state': new['state'], 'changed': name in updated,
                      'blocked_reason_changed': old['blocked_reason'] != new['blocked_reason'],
                      'artifact_edits': changes.get(name, []),
                      'previous_acceptance_carried_forward': False})
    receipt = {'format': FORMAT, 'investigation_plan_sha256': plan_pin,
               'previous_evidence_declaration_sha256': previous_pin, 'patch_sha256': patch_pin,
               'current_evidence_declaration_sha256': current_pin, 'task_count': len(rows),
               'edited_task_count': len(updated), 'edited_artifact_count': sum(map(len, changes.values())),
               'retained_artifact_count': sum(slot['state'] == ARTIFACT_STATES[1] for row in current['tasks'] for slot in row['artifacts']),
               'tasks': tasks, 'artifact_bytes_verified': False, 'previous_acceptance_carried_forward': False,
               'actual_task_execution_verified': False, 'execution_authorized': False,
               'external_distribution_authorized': False, 'resolved_original_action_count': 0}
    receipt[PIN] = digest(receipt)
    require(len(canonical(receipt)) <= MAX_REPORT_BYTES, 'Evidence patch report exceeds private byte budget')
    return current, receipt
