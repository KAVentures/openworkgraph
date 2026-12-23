"""Explicit human authoring preserves prior decisions and exact original notes."""
import copy
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_declaration_revision as revision
from evals import task_context_pilot_delivery_advisory_human_review as review
from evals import task_context_pilot_delivery_advisory_review_authoring as author
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_human_review import human, declare
from test_task_context_pilot_delivery_advisory_history import retained
from test_task_context_pilot_delivery_advisory_exchange import standalone
from test_task_context_pilot_delivery_continuity_advisory import prepared
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def decisions(human, tmp_path):
    common, _, _, value = human
    note = tmp_path / 'initial-review-note.txt'
    collector.save(note, b'Explicit local investigation decision.')
    row = author.decision(1, 'investigate_listed_step', 'reviewer-a', '2026-03-01',
                          note, collector.sha(note.read_bytes()),
                          step=value['items'][0]['allowed_review_steps'][0])
    return (*common, author.spec([author.pending(2), row])), note


def test_initial_declaration_directly_usable(decisions, tmp_path):
    common, note = decisions
    target = tmp_path / 'authored.json'
    digest = author.preview(*common, confirmed=True)
    assert author.export(*common, target, digest, confirmed=True) == digest
    assert author.verify(*common, target, digest, confirmed=True) == digest
    value = ws.load_json(target)
    assert [r['state'] for r in value['items']] == ['investigate_listed_step', 'pending']
    assert value['items'][0]['note_bytes_sha256'] == collector.sha(note.read_bytes())
    assert value['items'][1]['reviewer_id'] is None
    args = (*common[:-1], target, digest)
    receipt = review.preview(*args, confirmed=True)
    bundle = tmp_path / 'review'
    review.export(*args, bundle, receipt[review.PIN], confirmed=True)
    assert review.verify(*args, bundle, receipt[review.PIN], confirmed=True) == receipt
    assert not receipt['execution_authorized']


def test_all_pending_is_explicit(human):
    common, _, _, _ = human
    value = author.spec([author.pending(1), author.pending(2)])
    assert len(author.preview(*common, value, confirmed=True)) == 64


def test_input_order_does_not_change_declaration(decisions):
    common, note = decisions
    value = dict(common[-1], items=list(reversed(common[-1]['items'])))
    assert author.preview(*common, confirmed=True) == author.preview(*common[:-1], value, confirmed=True)


@pytest.mark.parametrize('which', [
    'missing', 'extra', 'duplicate', 'boolean_item', 'unknown_state', 'bad_step',
    'wrong_pin', 'bad_reviewer', 'bad_date', 'synthetic_pending', 'extra_field',
    'wrong_format', 'wrong_template_pin', 'reuse_note',
])
def test_bad_initial_decision_refused(decisions, which):
    common, note = decisions
    value = copy.deepcopy(common[-1])
    pending, row = value['items']
    args = list(common[:-1])
    if which == 'missing':
        value['items'].pop()
    elif which == 'extra':
        value['items'].append(author.pending(3))
    elif which == 'duplicate':
        pending['item'] = row['item']
    elif which == 'boolean_item':
        row['item'] = True
    elif which == 'unknown_state':
        row['state'] = 'approved'
    elif which == 'bad_step':
        row['selected_step'] = 'execute'
    elif which == 'wrong_pin':
        row['note_bytes_sha256'] = '0'*64
    elif which == 'bad_reviewer':
        row['reviewer_id'] = '../reviewer'
    elif which == 'bad_date':
        row['review_date'] = '2026-02-30'
    elif which == 'synthetic_pending':
        pending['reviewer_id'] = 'invented'
    elif which == 'extra_field':
        row['approved'] = True
    elif which == 'wrong_format':
        value['format'] = 'other'
    elif which == 'wrong_template_pin':
        args[-1] = '0'*64
    else:
        pending.update(row, item=2, state='need_more_context', selected_step=None)
    with pytest.raises(ValueError):
        author.preview(*args, value, confirmed=True)


def test_note_tamper_after_preview_refused(decisions, tmp_path):
    common, note = decisions
    digest = author.preview(*common, confirmed=True)
    note.write_bytes(note.read_bytes() + b' ')
    target = tmp_path / 'authored.json'
    with pytest.raises(ValueError):
        author.export(*common, target, digest, confirmed=True)
    assert not target.exists()


def test_exclusive_destination_and_wrong_preview(decisions, tmp_path):
    common, note = decisions
    digest = author.preview(*common, confirmed=True)
    target = tmp_path / 'authored.json'
    with pytest.raises(ValueError):
        author.export(*common, target, '0'*64, confirmed=True)
    assert not target.exists()
    with pytest.raises(ValueError):
        author.export(*common, note, digest, confirmed=True)
    with pytest.raises(ValueError):
        author.export(*common, common[-3], digest, confirmed=True)
    with pytest.raises(ValueError):
        author.preview(*common)


@pytest.fixture
def revisions(decisions, tmp_path):
    common, prior_note = decisions
    base = tmp_path / 'base.json'
    digest = author.preview(*common, confirmed=True)
    author.export(*common, base, digest, confirmed=True)
    notes = []
    for name in ('withdrawal', 'context'):
        path = tmp_path / (name + '-review-note.txt')
        collector.save(path, ('New explicit ' + name + ' note.').encode())
        notes.append(path)
    rows = [author.replace(author.decision(2, 'need_more_context', 'reviewer-b', '2026-03-02',
                                          notes[1], collector.sha(notes[1].read_bytes()))),
            author.withdraw(1, 'reviewer-b', '2026-02-28', notes[0],
                            collector.sha(notes[0].read_bytes()))]
    return (*common[:-1], base, digest, author.spec(rows, revise=True)), prior_note, notes


def test_revision_authoring_retains_original_base(revisions, tmp_path):
    common, prior_note, notes = revisions
    base_raw = common[-3].read_bytes()
    target = tmp_path / 'patch.json'
    digest = author.preview(*common, confirmed=True)
    author.export(*common, target, digest, confirmed=True)
    assert author.verify(*common, target, digest, confirmed=True) == digest
    patch = ws.load_json(target)
    assert [r['item'] for r in patch['changes']] == [1, 2]
    assert [r['operation'] for r in patch['changes']] == ['withdraw', 'declare']
    args = (*common[:-1], target, digest)
    receipt = revision.preview(*args, confirmed=True)
    bundle = tmp_path / 'revision'
    revision.export(*args, bundle, receipt[revision.PIN], confirmed=True)
    assert revision.verify(*args, bundle, receipt[revision.PIN], confirmed=True) == receipt
    assert receipt['explicit_withdrawal_count'] == 1
    assert receipt['declared_date_reversal_count'] == 1
    assert ws.load_json(bundle / revision.FILES[0])['items'][0]['state'] == 'pending'
    assert common[-3].read_bytes() == base_raw and prior_note.exists()
    assert not receipt['execution_authorized']


@pytest.mark.parametrize('which', ['wrong_base_pin', 'withdraw_pending', 'reuse_old_note',
                                  'reuse_new_note', 'bad_operation', 'wrong_state',
                                  'extra_field', 'duplicate_item', 'bad_step'])
def test_bad_revision_refused(revisions, which):
    common, prior_note, notes = revisions
    args = list(common[:-1])
    value = copy.deepcopy(common[-1])
    declare_row, withdraw_row = value['items']
    if which == 'wrong_base_pin':
        args[-1] = '0'*64
    elif which == 'withdraw_pending':
        declare_row.update(operation='withdraw', state='pending')
    elif which == 'reuse_old_note':
        withdraw_row.update(note_path=str(prior_note.resolve()),
                            note_bytes_sha256=collector.sha(prior_note.read_bytes()))
    elif which == 'reuse_new_note':
        declare_row.update(note_path=withdraw_row['note_path'],
                           note_bytes_sha256=withdraw_row['note_bytes_sha256'])
    elif which == 'bad_operation':
        withdraw_row['operation'] = 'approve'
    elif which == 'wrong_state':
        withdraw_row['state'] = 'decline_advice'
    elif which == 'extra_field':
        withdraw_row['approved'] = True
    elif which == 'duplicate_item':
        declare_row['item'] = withdraw_row['item']
    else:
        declare_row.update(state='investigate_listed_step', selected_step='execute')
    with pytest.raises(ValueError):
        author.preview(*args, value, confirmed=True)


def test_saved_revision_patch_tamper_refused(revisions, tmp_path):
    common, _, _ = revisions
    target = tmp_path / 'patch.json'
    digest = author.preview(*common, confirmed=True)
    author.export(*common, target, digest, confirmed=True)
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        author.verify(*common, target, digest, confirmed=True)


def test_original_note_tamper_refuses_revision(revisions):
    common, note, _ = revisions
    note.write_bytes(b'changed')
    with pytest.raises(ValueError):
        author.preview(*common, confirmed=True)


@pytest.mark.parametrize('number', [0, -1, True, 1.5, '1'])
def test_invalid_item_number(number):
    with pytest.raises(ValueError):
        author.pending(number)


def flags(common):
    result = ['--confirm-local']
    for name, value in zip(('packet', 'packet-sha256', 'index', 'index-sha256',
                            'source', 'source-sha256', 'template', 'template-sha256',
                            'base', 'base-sha256'), common):
        result.extend(['--' + name, str(value)])
    return result


def test_cli_initial_round_trip(decisions, tmp_path, capsys):
    common, note = decisions
    row = common[-1]['items'][1]
    args = [*flags(common[:-1]), '--pending', '2', '--investigate', '1',
            row['reviewer_id'], row['review_date'], row['selected_step'], str(note),
            row['note_bytes_sha256']]
    assert author.main(['preview', *args]) == 0
    digest = capsys.readouterr().out.strip()
    args.extend(['--output', str(tmp_path / 'declaration.json'), '--output-sha256', digest])
    assert author.main(['export', *args]) == 0
    assert author.main(['verify', *args]) == 0


def test_cli_revision_round_trip(revisions, tmp_path, capsys):
    common, _, _ = revisions
    args = flags(common[:-1])
    for row in common[-1]['items']:
        args.extend(['--withdraw' if row['operation'] == 'withdraw' else '--need-context',
                     str(row['item']), row['reviewer_id'], row['review_date'],
                     row['note_path'], row['note_bytes_sha256']])
    assert author.main(['preview-revision', *args]) == 0
    digest = capsys.readouterr().out.strip()
    args.extend(['--output', str(tmp_path / 'patch.json'), '--output-sha256', digest])
    assert author.main(['export-revision', *args]) == 0
    assert author.main(['verify-revision', *args]) == 0
