"""Review edits are explicit and evidence-bound, including withdrawals."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_acceptance_patch as patch

PLAN, EVIDENCE = 'a' * 64, 'b' * 64


def task(name, state='pending'):
    return {'task_id': name, 'task_sha256': patch.digest(name), 'task_evidence_sha256': patch.digest([name]),
            'declared_reviewer_label': 'reviewer', 'state': state,
            'review_date': None if state == 'pending' else '2027-01-05',
            'note': None if state == 'pending' else 'Private original note'}


def base():
    return {'format': patch.DECLARATION, 'investigation_plan_sha256': PLAN,
            'investigation_evidence_sha256': EVIDENCE,
            'tasks': [task('a', 'accept_declared_evidence'), task('b')]}


def change(value):
    row = patch.edit(value['tasks'][0], state='pending', reason='Withdraw earlier declaration')
    return patch.patch(PLAN, EVIDENCE, value, patch.digest(value), [row], '2027-01-06')


def project(value, edit):
    return patch.project(PLAN, EVIDENCE, value, patch.digest(value), edit, patch.digest(edit))


def test_withdrawal_is_explicit_and_never_mutates_untouched_review():
    value = base()
    current, report = project(value, change(value))
    assert current['tasks'][0]['state'] == 'pending'
    assert current['tasks'][0]['review_date'] is None
    assert current['tasks'][0]['note'] is None
    assert current['tasks'][1] == value['tasks'][1]
    assert report['edited_task_count'] == report['withdrawn_declared_acceptance_count'] == 1
    assert report['current_acceptance_declaration_sha256'] == patch.digest(current)
    assert not report['dependency_acceptance_recomputed']
    assert not report['execution_authorized']
    raw = patch.canonical(report)
    assert b'Withdraw earlier declaration' not in raw and b'Private original note' not in raw
    assert b'reviewer"' not in raw


def test_pending_task_can_receive_explicit_local_review():
    value = base()
    row = patch.edit(value['tasks'][1], state='request_more_evidence', review_date='2027-01-06',
                     note='Private review', reason='New decision')
    edit = patch.patch(PLAN, EVIDENCE, value, patch.digest(value), [row], '2027-01-06')
    result, report = project(value, edit)
    assert result['tasks'][1]['state'] == 'request_more_evidence'
    assert report['withdrawn_declared_acceptance_count'] == 0
    assert report['tasks'][0]['changed'] is False


@pytest.mark.parametrize('which', ['task_hash', 'evidence_hash', 'reviewer', 'stale_task', 'unknown_task',
                                  'duplicate', 'empty', 'wrong_evidence', 'wrong_plan', 'wrong_base',
                                  'bad_state', 'pending_date', 'pending_note', 'missing_reason',
                                  'missing_note', 'future_date', 'backwards_date', 'predating_revision',
                                  'bad_date', 'no_op', 'extra_field'])
def test_invalid_or_stale_review_edit_refused(which):
    value = base()
    edit = change(value)
    row = edit['task_edits'][0]
    if which == 'task_hash': row['task_sha256'] = '0' * 64
    elif which == 'evidence_hash': row['task_evidence_sha256'] = '0' * 64
    elif which == 'reviewer': row['declared_reviewer_label'] = 'other'
    elif which == 'stale_task': row['previous_task_acceptance_declaration_sha256'] = '0' * 64
    elif which == 'unknown_task': row['task_id'] = 'unknown'
    elif which == 'duplicate': edit['task_edits'].append(deepcopy(row))
    elif which == 'empty': edit['task_edits'] = []
    elif which == 'wrong_evidence': edit['investigation_evidence_sha256'] = '0' * 64
    elif which == 'wrong_plan': edit['investigation_plan_sha256'] = '0' * 64
    elif which == 'wrong_base': edit['previous_acceptance_declaration_sha256'] = '0' * 64
    elif which == 'bad_state': row['state'] = 'execute'
    elif which == 'pending_date': row['review_date'] = '2027-01-06'
    elif which == 'pending_note': row['note'] = 'Unexpected'
    elif which == 'missing_reason': row['private_revision_reason'] = None
    elif which == 'missing_note': row.update(state='decline_evidence', review_date='2027-01-06')
    elif which == 'future_date': row.update(state='decline_evidence', review_date='2027-01-07', note='Decline')
    elif which == 'backwards_date': row.update(state='decline_evidence', review_date='2027-01-04', note='Decline')
    elif which == 'predating_revision': edit['declared_revision_date'] = '2027-01-04'
    elif which == 'bad_date': edit['declared_revision_date'] = '2027-02-30'
    elif which == 'no_op': row.update(state='accept_declared_evidence', review_date='2027-01-05', note='Private original note')
    else: row['execution_authorized'] = True
    with pytest.raises(ValueError):
        project(value, edit)


def test_stale_patch_cannot_apply_again_and_wrong_pin_is_refused():
    value = base()
    edit = change(value)
    result, _ = project(value, edit)
    with pytest.raises(ValueError):
        project(result, edit)
    with pytest.raises(ValueError):
        patch.project(PLAN, EVIDENCE, value, patch.digest(value), edit, '0' * 64)


def test_no_mutation_and_deterministic():
    value = base()
    edit = change(value)
    saved = deepcopy((value, edit))
    first = project(value, edit)
    assert first == project(value, edit)
    first[0]['tasks'].clear()
    assert (value, edit) == saved
