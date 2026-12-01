"""Evidence edits preserve complete original populations and exact preconditions."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_evidence_patch as patch

PLAN = 'a' * 64


def slot(name, retained=False):
    return {'artifact_id': name, 'state': 'retained' if retained else 'not_retained',
            'bytes_sha256': 'b' * 64 if retained else None, 'byte_count': 10 if retained else None}


def task(name, retained=False):
    return {'task_id': name, 'task_sha256': patch.digest(name),
            'state': 'evidence_retained_declared' if retained else 'not_started_declared',
            'blocked_reason': None, 'artifacts': [slot('metric', retained), slot('note')]}


def source():
    return {'format': patch.DECLARATION, 'investigation_plan_sha256': PLAN,
            'tasks': [task('a', True), task('b')]}


def edited(base):
    row = base['tasks'][1]
    edit = patch.task_edit(row, state='evidence_retained_declared', slots=[
        patch.slot_edit(row['artifacts'][0], 'retained', 'c' * 64, 15)])
    return patch.patch(PLAN, base, patch.digest(base), [edit])


def project(base, value):
    return patch.project(PLAN, base, patch.digest(base), value, patch.digest(value))


def test_exact_slot_edit_preserves_all_untouched_rows():
    base = source()
    current, receipt = project(base, edited(base))
    assert current['tasks'][0] == base['tasks'][0]
    assert current['tasks'][1]['artifacts'][1] == base['tasks'][1]['artifacts'][1]
    assert current['tasks'][1]['artifacts'][0] == {'artifact_id': 'metric', 'state': 'retained',
                                                   'bytes_sha256': 'c' * 64, 'byte_count': 15}
    assert receipt['edited_task_count'] == receipt['edited_artifact_count'] == 1
    assert receipt['retained_artifact_count'] == 2
    assert receipt['current_evidence_declaration_sha256'] == patch.digest(current)
    assert not receipt['artifact_bytes_verified'] and not receipt['previous_acceptance_carried_forward']
    assert not receipt['execution_authorized']


def test_explicit_removal_preserves_null_and_allows_not_started():
    base = source()
    row = base['tasks'][0]
    edit = patch.task_edit(row, state='not_started_declared', slots=[patch.slot_edit(row['artifacts'][0], 'not_retained')])
    current, receipt = project(base, patch.patch(PLAN, base, patch.digest(base), [edit]))
    assert current['tasks'][0]['artifacts'][0] == slot('metric')
    assert receipt['retained_artifact_count'] == 0
    assert receipt['tasks'][0]['artifact_edits'][0]['previous_bytes_sha256'] == 'b' * 64
    assert receipt['tasks'][0]['artifact_edits'][0]['current_bytes_sha256'] is None


def test_explicit_blocked_reason_edit_is_private():
    base = source()
    edit = patch.task_edit(base['tasks'][1], state='blocked_declared', blocked_reason='Private incident')
    current, receipt = project(base, patch.patch(PLAN, base, patch.digest(base), [edit]))
    assert current['tasks'][1]['blocked_reason'] == 'Private incident'
    assert receipt['tasks'][1]['blocked_reason_changed']
    assert b'Private incident' not in patch.canonical(receipt)


@pytest.mark.parametrize('which', ['task_pin', 'slot_pin', 'task_hash', 'unknown_task', 'unknown_slot',
                                  'duplicate_task', 'duplicate_slot', 'empty', 'wrong_plan', 'wrong_base',
                                  'bad_state', 'not_started', 'blocked_no_note', 'bool_count', 'zero_count',
                                  'extra_field', 'no_op_slot', 'unretained_hash', 'oversize'])
def test_invalid_or_stale_edit_refused(which):
    base = source()
    value = edited(base)
    edit = value['task_edits'][0]
    slot = edit['artifact_edits'][0]
    if which == 'task_pin': edit['previous_task_declaration_sha256'] = '0' * 64
    elif which == 'slot_pin': slot['previous_slot_sha256'] = '0' * 64
    elif which == 'task_hash': edit['task_sha256'] = '0' * 64
    elif which == 'unknown_task': edit['task_id'] = 'unknown'
    elif which == 'unknown_slot': slot['artifact_id'] = 'unknown'
    elif which == 'duplicate_task': value['task_edits'].append(deepcopy(edit))
    elif which == 'duplicate_slot': edit['artifact_edits'].append(deepcopy(slot))
    elif which == 'empty': value['task_edits'] = []
    elif which == 'wrong_plan': value['investigation_plan_sha256'] = '0' * 64
    elif which == 'wrong_base': value['previous_evidence_declaration_sha256'] = '0' * 64
    elif which == 'bad_state': edit['state'] = 'execute'
    elif which == 'not_started': edit['state'] = 'not_started_declared'
    elif which == 'blocked_no_note': edit['state'] = 'blocked_declared'
    elif which == 'bool_count': slot['byte_count'] = True
    elif which == 'zero_count': slot['byte_count'] = 0
    elif which == 'extra_field': edit['accepted'] = True
    elif which == 'no_op_slot': slot.update(state='not_retained', bytes_sha256=None, byte_count=None)
    elif which == 'unretained_hash': slot['state'] = 'not_retained'
    else: slot['byte_count'] = patch.MAX_ARTIFACT_BYTES + 1
    with pytest.raises(ValueError):
        project(base, value)


def test_patch_cannot_apply_twice_or_against_changed_base():
    base = source()
    value = edited(base)
    current, _ = project(base, value)
    with pytest.raises(ValueError):
        project(current, value)
    with pytest.raises(ValueError):
        patch.project(PLAN, base, patch.digest(base), value, '0' * 64)


def test_no_mutation_and_deterministic_output():
    base = source()
    value = edited(base)
    saved = deepcopy((base, value))
    current, receipt = project(base, value)
    assert (current, receipt) == project(base, value)
    current['tasks'][0]['artifacts'].clear()
    assert (base, value) == saved
