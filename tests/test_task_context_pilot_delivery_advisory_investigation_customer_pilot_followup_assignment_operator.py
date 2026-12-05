"""Assignment amendments preserve exact previous rows and submitted reviews."""
from copy import deepcopy
import json

import pytest

from evals import advisory_investigation as cli
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from evals import task_context_pilot_delivery_advisory_customer_pilot_followup_assignment as assignment
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator as exchangeop
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_assignment_operator as op
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator import (
    history, followup_input)
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator import assigned
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_operator import save


def make_change(row, action, owner=None, reviewer=None, date=None):
    return assignment.change(row['item_id'], row['previous_row_sha256'], action, owner, reviewer, date)


def test_initial_assignment_candidate_round_trip(followup_input, tmp_path):
    args, value = followup_input
    base = (*args, value[followup.PIN], None)
    roster = op.inventory(*base, confirmed=True)
    assert roster['item_count'] == value['item_count']
    assert all(row['state'] == 'unassigned' for row in roster['rows'])
    changes = [make_change(row, 'assign', 'owner', 'reviewer', '2026-01-06') for row in roster['rows'][:2]]
    authored, summary = op.patch_preview(*base, 'initial', '2026-01-05', changes, confirmed=True)
    patch = tmp_path / 'assignment-patch.json'
    pin = summary['amendment_bytes_sha256']
    assert op.patch_retain(*base, 'initial', '2026-01-05', changes, target=patch,
                           expected=pin, confirmed=True) == summary
    assert op.patch_retain(*base, 'initial', '2026-01-05', changes, target=patch,
                           expected=pin, verify=True, confirmed=True) == summary
    assert json.loads(patch.read_bytes()) == authored
    material = (*base, patch, pin)
    result = op.preview(*material, confirmed=True)
    root = tmp_path / 'assignment'
    assert op.retain(*material, target=root, expected=result[op.PIN], confirmed=True) == result
    assert op.retain(*material, target=root, expected=result[op.PIN], verify=True, confirmed=True) == result
    assert set(p.name for p in root.iterdir()) == set(op.LIMITS)
    report = json.loads((root / op.REPORT).read_bytes())
    assert report['action_counts']['assign'] == 2
    assert report['candidate_state_counts']['assigned'] == 2
    assert report['candidate_state_counts']['unassigned'] == value['item_count'] - 2
    assert report['retained_original_note_count'] == 0
    assert report['base_review_sha256'] is None
    assert not report['candidate_adopted']
    assert not report['access_authorized']
    assert not result['original_sources_modified']
    assert not result['note_bytes_copied']
    assert str(tmp_path).encode() not in (root / op.REPORT).read_bytes()
    candidate_args = (root / op.DECLARATION, result['candidate_declaration_bytes_sha256'],
                      root / op.NOTES, result['candidate_note_index_bytes_sha256'], '2026-01-05')
    candidate = source.review_preview(*base[:3], *candidate_args, confirmed=True)
    assert candidate[review.PIN] == result['candidate_review_sha256']
    ids = [row['item_id'] for row in value['items'][:2]]
    _, receipt = exchangeop.selection_preview(*base[:3], (*candidate_args, candidate[review.PIN]),
                                              'exchange', 'category_only', ids, confirmed=True)
    assert receipt['selected_item_count'] == 2
    assert len(receipt['packets']) == 1


def amendments(roster):
    rows = roster['rows']
    return [make_change(rows[0], 'reassign', 'new-owner', 'new-reviewer', '2026-01-09'),
            make_change(rows[1], 'change_due_date', date='2026-01-10'),
            make_change(rows[2], 'unassign'),
            make_change(rows[5], 'assign', 'owner-other', 'reviewer-other', '2026-01-07')]


@pytest.fixture
def patch(assigned, tmp_path):
    base, value, original, note = assigned
    roster = op.inventory(*base, confirmed=True)
    changes = amendments(roster)
    value_patch, receipt = op.patch_preview(*base, 'amendment', '2026-01-06', changes, confirmed=True)
    return (*base, *save(tmp_path / 'amendment.json', value_patch)), value, original, note, changes


def test_all_supported_amendments_preserve_prior_submitted_note(patch, tmp_path):
    args, value, original, note, changes = patch
    result = op.preview(*args, confirmed=True)
    root = tmp_path / 'amended'
    op.retain(*args, target=root, expected=result[op.PIN], confirmed=True)
    report = json.loads((root / op.REPORT).read_bytes())
    candidate = json.loads((root / op.DECLARATION).read_bytes())
    assert report['changed_item_count'] == 4
    assert report['unchanged_item_count'] == value['item_count'] - 4
    assert report['action_counts'] == dict.fromkeys(assignment.ACTIONS, 1)
    assert candidate['rows'][0]['reviewer_label'] == 'new-reviewer'
    assert candidate['rows'][1]['due_date'] == '2026-01-10'
    assert candidate['rows'][2]['state'] == 'unassigned'
    assert candidate['rows'][3] == original['items'][3]['declaration']
    assert candidate['rows'][4] == original['items'][4]['declaration']
    assert candidate['rows'][5]['state'] == 'assigned'
    assert report['retained_original_note_count'] == 1
    assert report['original_state_counts']['disputed'] == report['candidate_state_counts']['disputed'] == 1
    assert note.read_bytes() not in (root / op.REPORT).read_bytes()
    candidate_review = source.review_preview(*args[:3], root / op.DECLARATION,
        result['candidate_declaration_bytes_sha256'], root / op.NOTES,
        result['candidate_note_index_bytes_sha256'], '2026-01-06', confirmed=True)
    assert candidate_review[review.PIN] == result['candidate_review_sha256']
    assert source.review_preview(*args[:3], *args[3][:-1], confirmed=True) == original


@pytest.mark.parametrize('which', ['empty', 'stale_row', 'duplicate', 'reversed', 'submitted',
                                   'assign_assigned', 'unassign_unassigned', 'same_reviewer',
                                   'same_assignment', 'same_due_date', 'early_date', 'wrong_base'])
def test_invalid_assignment_amendment_refused(assigned, which):
    base, value, original, note = assigned
    rows = op.inventory(*base, confirmed=True)['rows']
    changes = amendments({'rows': rows})
    date = '2026-01-06'
    base_pin = original[review.PIN]
    if which == 'empty':
        changes = []
    elif which == 'stale_row':
        changes[0]['previous_row_sha256'] = '0' * 64
    elif which == 'duplicate':
        changes.append(deepcopy(changes[0]))
    elif which == 'reversed':
        changes.reverse()
    elif which == 'submitted':
        changes = [make_change(rows[4], 'unassign')]
    elif which == 'assign_assigned':
        changes = [make_change(rows[0], 'assign', 'owner', 'reviewer', '2026-01-10')]
    elif which == 'unassign_unassigned':
        changes = [make_change(rows[5], 'unassign')]
    elif which == 'same_reviewer':
        changes[0]['reviewer_label'] = changes[0]['owner_label'].upper()
    elif which == 'same_assignment':
        original_row = original['items'][0]['declaration']
        changes = [make_change(rows[0], 'reassign', original_row['owner_label'],
                               original_row['reviewer_label'], '2026-01-10')]
    elif which == 'same_due_date':
        changes = [make_change(rows[0], 'change_due_date', date=original['items'][0]['declaration']['due_date'])]
    elif which == 'early_date':
        date = '2026-01-04'
    else:
        base_pin = '0' * 64
    with pytest.raises(ValueError):
        assignment.specification(value, base[2], original, base_pin, 'amendment', date, changes)


@pytest.mark.parametrize('which', ['patch', 'note', 'output', 'wrong_pin', 'overlap', 'no_confirm'])
def test_assignment_source_boundaries_fail_closed(patch, tmp_path, which):
    args, _, _, note, _ = patch
    result = op.preview(*args, confirmed=True)
    root = tmp_path / 'amended'
    pin = result[op.PIN]
    confirmed = True
    verify = False
    if which == 'patch':
        args[-2].write_bytes(args[-2].read_bytes() + b' ')
    elif which == 'note':
        note.write_bytes(note.read_bytes() + b'!')
    elif which == 'output':
        op.retain(*args, target=root, expected=pin, confirmed=True)
        (root / op.DECLARATION).write_bytes(b'tampered')
        verify = True
    elif which == 'wrong_pin':
        pin = '0' * 64
    elif which == 'overlap':
        root = note
    else:
        confirmed = False
    with pytest.raises((ValueError, OSError)):
        op.retain(*args, target=root, expected=pin, verify=verify, confirmed=confirmed)


def test_cli_canonicalizes_flag_families_to_original_item_order(assigned, tmp_path, capsys):
    base, _, _, _ = assigned
    index, index_pin, expected, reviewed = base
    declaration, declaration_pin, notes, note_pin, day, review_pin = reviewed
    roster = op.inventory(*base, confirmed=True)
    changes = amendments(roster)
    _, summary = op.patch_preview(*base, 'amendment', '2026-01-06', changes, confirmed=True)
    flags = ['--index', str(index), '--index-sha256', index_pin, '--followup-sha256', expected,
             '--declaration', str(declaration), '--declaration-sha256', declaration_pin,
             '--note-index', str(notes), '--note-index-sha256', note_pin, '--inspection-date', day,
             '--review-sha256', review_pin, '--confirm-local', '--amendment-id', 'amendment',
             '--amendment-date', '2026-01-06']
    for row in reversed(changes):
        action = row['action']
        flags.extend(['--' + action.replace('_', '-'), row['item_id'], row['previous_row_sha256']])
        if action in ('assign', 'reassign'):
            flags.extend([row['owner_label'], row['reviewer_label'], row['due_date']])
        elif action == 'change_due_date':
            flags.append(row['due_date'])
    assert cli.main(['customer-pilot-followup-assignment', 'patch-preview', *flags]) == 0
    assert capsys.readouterr().out.strip() == summary['amendment_bytes_sha256']
