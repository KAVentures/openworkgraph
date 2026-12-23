"""Immutable review revisions preserve prior declarations and notes."""
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_declaration_revision as revision
from evals import task_context_pilot_delivery_advisory_human_review as human_review
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_human_review import human, declare, pin
from test_task_context_pilot_delivery_advisory_history import retained
from test_task_context_pilot_delivery_advisory_exchange import standalone
from test_task_context_pilot_delivery_continuity_advisory import prepared
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def base(human, tmp_path):
    common, note = declare(human, tmp_path)
    return common, note


@pytest.fixture
def patch(base, tmp_path):
    common, note = base
    target = tmp_path / 'patch.json'
    value = revision.patch_template(*common, [2, 1], target, confirmed=True)
    notes = []
    for i, row in enumerate(value['changes']):
        path = tmp_path / ('revision-note-' + str(i) + '.txt')
        collector.save(path, ('New declared note for ' + str(i)).encode())
        notes.append(path)
        row.update(operation='withdraw' if i == 0 else 'declare',
                   state='pending' if i == 0 else 'decline_advice',
                   reviewer_id='declared-person', review_date='2026-01-02',
                   selected_step=None, note_path=str(path.resolve()),
                   note_bytes_sha256=collector.sha(path.read_bytes()))
    digest = pin(target, value)
    return (*common, target, digest), value, notes


def test_revision_round_trip(patch, tmp_path):
    common, value, notes = patch
    base_raw = common[8].read_bytes()
    original_note = Path(ws.load_json(common[8])['items'][0]['note_path'])
    old_note_raw = original_note.read_bytes()
    result = revision.preview(*common, confirmed=True)
    target = tmp_path / 'revision'
    revision.export(*common, target, result[revision.PIN], confirmed=True)
    assert revision.verify(*common, target, result[revision.PIN], confirmed=True) == result
    assert common[8].read_bytes() == base_raw and original_note.read_bytes() == old_note_raw
    current_path = target / revision.FILES[0]
    current = ws.load_json(current_path)
    assert result['explicit_withdrawal_count'] == 1
    assert result['declared_date_reversal_count'] == 1
    assert result['changed_item_count'] == 2
    assert current['items'][0]['state'] == 'pending'
    assert current['items'][0]['note_path'] is None
    assert current['items'][1]['state'] == 'decline_advice'
    assert result['transitions'][0]['previous_note_bytes_sha256'] == collector.sha(old_note_raw)
    assert result['transitions'][0]['revision_note_bytes_sha256'] == collector.sha(notes[0].read_bytes())
    assert result['base_declaration_retained_required'] and not result['execution_authorized']
    assert result['resolved_original_action_count'] == 0
    human = human_review.preview(*common[:8], current_path, result['revised_declaration_bytes_sha256'],
                                 confirmed=True)
    assert human['execution_authorized'] is False


def test_patch_template_is_explicit_and_unfinished(base, tmp_path):
    common, _ = base
    target = tmp_path / 'template-patch.json'
    value = revision.patch_template(*common, [1], target, confirmed=True)
    assert value['changes'][0]['operation'] is None
    assert value['changes'][0]['note_bytes_sha256'] is None
    with pytest.raises(ValueError):
        revision.preview(*common, target, collector.sha(target.read_bytes()), confirmed=True)


@pytest.mark.parametrize('which', [
    'wrong_pin', 'wrong_base', 'wrong_template', 'wrong_row', 'missing_item',
    'duplicate_item', 'boolean_item', 'reversed_items', 'unknown_operation',
    'withdraw_pending', 'withdraw_with_step', 'declare_pending', 'bad_step',
    'bad_date', 'bad_reviewer', 'wrong_note_pin', 'reused_prior_note',
    'reused_new_note', 'tampered_note', 'extra_field', 'noncanonical',
])
def test_bad_patch_refused(patch, which):
    common, value, notes = patch
    first, second = value['changes']
    if which == 'wrong_pin':
        digest = '0'*64
    elif which == 'wrong_base':
        value['base_declaration_bytes_sha256'] = '0'*64
    elif which == 'wrong_template':
        value['template_sha256'] = '0'*64
    elif which == 'wrong_row':
        first['expected_row_sha256'] = '0'*64
    elif which == 'missing_item':
        value['changes'] = []
    elif which == 'duplicate_item':
        second['item'] = first['item']
    elif which == 'boolean_item':
        first['item'] = True
    elif which == 'reversed_items':
        value['changes'].reverse()
    elif which == 'unknown_operation':
        first['operation'] = 'approve'
    elif which == 'withdraw_pending':
        second.update(operation='withdraw', state='pending')
    elif which == 'withdraw_with_step':
        first['selected_step'] = 'review'
    elif which == 'declare_pending':
        second['state'] = 'pending'
    elif which == 'bad_step':
        second.update(state='investigate_listed_step', selected_step='close_gate')
    elif which == 'bad_date':
        first['review_date'] = '2026-02-30'
    elif which == 'bad_reviewer':
        first['reviewer_id'] = '../other'
    elif which == 'wrong_note_pin':
        second['note_bytes_sha256'] = '0'*64
    elif which == 'reused_prior_note':
        prior = ws.load_json(common[8])['items'][0]
        first.update(note_path=prior['note_path'], note_bytes_sha256=prior['note_bytes_sha256'])
    elif which == 'reused_new_note':
        second.update(note_path=first['note_path'], note_bytes_sha256=first['note_bytes_sha256'])
    elif which == 'tampered_note':
        notes[0].write_bytes(b'changed')
    elif which == 'extra_field':
        first['approved'] = True
    else:
        common[-2].write_bytes(common[-2].read_bytes() + b' ')
        digest = collector.sha(common[-2].read_bytes())
    if which not in ('wrong_pin', 'noncanonical'):
        digest = pin(common[-2], value)
    with pytest.raises(ValueError):
        revision.preview(*common[:-1], digest, confirmed=True)


def test_one_item_revision_preserves_unchanged_review(patch, tmp_path):
    common, value, _ = patch
    value['changes'] = value['changes'][1:]
    digest = pin(common[-2], value)
    args = (*common[:-1], digest)
    result = revision.preview(*args, confirmed=True)
    target = tmp_path / 'revision'
    revision.export(*args, target, result[revision.PIN], confirmed=True)
    assert result['unchanged_item_count'] == 1
    assert ws.load_json(target / revision.FILES[0])['items'][0] == ws.load_json(common[8])['items'][0]


@pytest.mark.parametrize('name', revision.FILES)
def test_saved_revision_tampering(patch, tmp_path, name):
    common, _, _ = patch
    result = revision.preview(*common, confirmed=True)
    target = tmp_path / 'revision'
    revision.export(*common, target, result[revision.PIN], confirmed=True)
    path = target / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        revision.verify(*common, target, result[revision.PIN], confirmed=True)


def test_wrong_preview_and_overlap(patch, tmp_path):
    common, _, notes = patch
    result = revision.preview(*common, confirmed=True)
    target = tmp_path / 'wrong'
    with pytest.raises(ValueError):
        revision.export(*common, target, '0'*64, confirmed=True)
    assert not target.exists()
    with pytest.raises(ValueError):
        revision.export(*common, notes[0], result[revision.PIN], confirmed=True)
    with pytest.raises(ValueError):
        revision.export(*common, common[4] / 'nested', result[revision.PIN], confirmed=True)
    with pytest.raises(ValueError):
        revision.preview(*common)


def test_prior_note_tamper_after_revision_refused(patch, tmp_path):
    common, _, _ = patch
    result = revision.preview(*common, confirmed=True)
    target = tmp_path / 'revision'
    revision.export(*common, target, result[revision.PIN], confirmed=True)
    path = Path(ws.load_json(common[8])['items'][0]['note_path'])
    path.write_bytes(b'changed')
    with pytest.raises(ValueError):
        revision.verify(*common, target, result[revision.PIN], confirmed=True)


def test_cli_round_trip(patch, tmp_path, capsys):
    common, _, _ = patch
    flags = ['--confirm-local']
    for name, value in zip(('packet', 'packet-sha256', 'index', 'index-sha256',
                            'source', 'source-sha256', 'template', 'template-sha256',
                            'base', 'base-sha256', 'patch', 'patch-sha256'), common):
        flags.extend(['--' + name, str(value)])
    assert revision.main(['preview', *flags]) == 0
    digest = capsys.readouterr().out.strip()
    flags.extend(['--bundle', str(tmp_path / 'revision'), '--bundle-sha256', digest])
    assert revision.main(['export', *flags]) == 0
    assert revision.main(['verify', *flags]) == 0


@pytest.mark.parametrize('items', [[], [0], [3], [True], [1, 1]])
def test_bad_patch_template_selection(base, tmp_path, items):
    common, _ = base
    with pytest.raises(ValueError):
        revision.patch_template(*common, items, tmp_path / 'bad.json', confirmed=True)
