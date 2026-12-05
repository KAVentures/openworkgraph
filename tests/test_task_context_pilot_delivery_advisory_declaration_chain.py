"""Retain prior human decisions, withdrawals and notes across exact linked revisions."""
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_declaration_revision as revision
from evals import task_context_pilot_delivery_advisory_declaration_chain as chain
from evals import task_context_pilot_delivery_advisory_human_review as human_review
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_declaration_revision import base, patch
from test_task_context_pilot_delivery_advisory_human_review import human, pin
from test_task_context_pilot_delivery_advisory_history import retained
from test_task_context_pilot_delivery_advisory_exchange import standalone
from test_task_context_pilot_delivery_continuity_advisory import prepared
from test_task_context_pilot_delivery_registered_continuity import registered_pair


def retain_revision(common, target, rid):
    receipt = revision.preview(*common, confirmed=True)
    revision.export(*common, target, receipt[revision.PIN], confirmed=True)
    row = {'revision_id': rid, 'patch_path': str(common[-2].resolve()),
           'patch_bytes_sha256': common[-1], 'bundle_path': str(target.resolve()),
           'bundle_sha256': receipt[revision.PIN]}
    return row, receipt


def second_revision(base_args, tmp_path, initial_note=None):
    path = tmp_path / 'second-patch.json'
    value = revision.patch_template(*base_args, [1], path, confirmed=True)
    if initial_note is None:
        note = tmp_path / 'second-review-note.txt'
        collector.save(note, b'Separately retained new human note.')
    else:
        note = initial_note
    value['changes'][0].update(operation='declare', state='need_more_context',
                               reviewer_id='second-reviewer', review_date='2026-02-01',
                               selected_step=None, note_path=str(note.resolve()),
                               note_bytes_sha256=collector.sha(note.read_bytes()))
    digest = pin(path, value)
    return (*base_args, path, digest)


@pytest.fixture
def retained_chain(patch, tmp_path):
    common, value, notes = patch
    first, first_receipt = retain_revision(common, tmp_path / 'first-revision', 'first')
    initial = common[:10]
    second_base = (*initial[:8], tmp_path / 'first-revision' / revision.FILES[0],
                   first_receipt['revised_declaration_bytes_sha256'])
    second_args = second_revision(second_base, tmp_path)
    second, second_receipt = retain_revision(second_args, tmp_path / 'second-revision', 'second')
    value = {'format': chain.INDEX, 'template_sha256': initial[7],
             'initial_declaration_bytes_sha256': initial[9], 'revisions': [first, second]}
    path = tmp_path / 'chain-index.json'
    collector.save(path, ws.json_bytes(value))
    return (*initial, path, collector.sha(path.read_bytes())), value


def test_chain_retains_withdrawal_and_new_review(retained_chain, tmp_path):
    common, value = retained_chain
    digest = chain.preview(*common, confirmed=True)[chain.PIN]
    target = tmp_path / 'chain'
    receipt = chain.export(*common, target, digest, confirmed=True)
    assert chain.verify(*common, target, digest, confirmed=True) == receipt
    report = ws.load_json(target / chain.FILES[0])
    first, second = report['items']
    assert first['state_history'] == ['investigate_listed_step', 'pending', 'need_more_context']
    assert first['retained_withdrawal_count'] == first['retained_date_reversal_count'] == 1
    assert first['retained_declared_disposition_change']
    assert not first['prior_review_no_longer_current']
    assert second['state_history'] == ['pending', 'decline_advice', 'decline_advice']
    assert report['retained_note_count'] == 4
    assert report['revision_count'] == 2
    assert report['retained_withdrawal_count'] == 1
    assert report['retained_date_reversal_count'] == 1
    assert report['retained_disposition_change_count'] == 1
    assert report['current_declaration_bytes_sha256'] == receipt['current_declaration_bytes_sha256']
    assert report['resolved_original_action_count'] == 0
    assert not report['trusted_chronology_verified'] and not report['execution_authorized']
    assert all(not row['original_action_resolved'] for row in report['items'])
    html = (target / chain.FILES[1]).read_bytes()
    assert b'declared-person' not in html and b'second-reviewer' not in html
    assert str(tmp_path).encode() not in html
    latest = Path(value['revisions'][-1]['bundle_path']) / revision.FILES[0]
    assert human_review.preview(*common[:8], latest, receipt['current_declaration_bytes_sha256'],
                                confirmed=True)['execution_authorized'] is False


def test_single_withdrawal_remains_visible(retained_chain, tmp_path):
    common, value = retained_chain
    value['revisions'] = value['revisions'][:1]
    digest = pin(common[-2], value)
    args = (*common[:-1], digest)
    result = chain.preview(*args, confirmed=True)
    target = tmp_path / 'chain'
    chain.export(*args, target, result[chain.PIN], confirmed=True)
    report = ws.load_json(target / chain.FILES[0])
    assert report['prior_review_no_longer_current_count'] == 1
    assert report['items'][0]['prior_review_no_longer_current']
    assert report['items'][0]['state_history'] == ['investigate_listed_step', 'pending']


@pytest.mark.parametrize('which', [
    'wrong_pin', 'wrong_template', 'wrong_base', 'wrong_format', 'wrong_bundle_pin',
    'wrong_patch_pin', 'duplicate_id', 'duplicate_path', 'duplicate_bundle',
    'duplicate_bundle_pin', 'reversed_revisions', 'missing_first', 'empty',
    'too_many', 'extra_field', 'relative_path', 'boolean_id', 'noncanonical',
])
def test_bad_chain_index_refused(retained_chain, which):
    common, value = retained_chain
    a, b = value['revisions']
    if which == 'wrong_pin':
        digest = '0'*64
    elif which == 'wrong_template':
        value['template_sha256'] = '0'*64
    elif which == 'wrong_base':
        value['initial_declaration_bytes_sha256'] = '0'*64
    elif which == 'wrong_format':
        value['format'] = 'other'
    elif which == 'wrong_bundle_pin':
        a['bundle_sha256'] = '0'*64
    elif which == 'wrong_patch_pin':
        a['patch_bytes_sha256'] = '0'*64
    elif which == 'duplicate_id':
        b['revision_id'] = a['revision_id'].upper()
    elif which == 'duplicate_path':
        b['patch_path'] = a['patch_path']
    elif which == 'duplicate_bundle':
        b['bundle_path'] = a['bundle_path']
    elif which == 'duplicate_bundle_pin':
        b['bundle_sha256'] = a['bundle_sha256']
    elif which == 'reversed_revisions':
        value['revisions'].reverse()
    elif which == 'missing_first':
        value['revisions'] = [b]
    elif which == 'empty':
        value['revisions'] = []
    elif which == 'too_many':
        value['revisions'] *= 5
    elif which == 'extra_field':
        a['approved'] = True
    elif which == 'relative_path':
        a['patch_path'] = 'relative'
    elif which == 'boolean_id':
        a['revision_id'] = True
    else:
        common[-2].write_bytes(common[-2].read_bytes() + b' ')
        digest = collector.sha(common[-2].read_bytes())
    if which not in ('wrong_pin', 'noncanonical'):
        digest = pin(common[-2], value)
    with pytest.raises(ValueError):
        chain.preview(*common[:-1], digest, confirmed=True)


@pytest.mark.parametrize('revision_number', [0, 1])
@pytest.mark.parametrize('name', revision.FILES)
def test_retained_revision_tampering_refused(retained_chain, revision_number, name):
    common, value = retained_chain
    path = Path(value['revisions'][revision_number]['bundle_path']) / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        chain.preview(*common, confirmed=True)


@pytest.mark.parametrize('name', chain.FILES)
def test_saved_chain_tamper_refused(retained_chain, tmp_path, name):
    common, value = retained_chain
    result = chain.preview(*common, confirmed=True)
    target = tmp_path / 'chain'
    chain.export(*common, target, result[chain.PIN], confirmed=True)
    path = target / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        chain.verify(*common, target, result[chain.PIN], confirmed=True)


def test_prior_note_cannot_be_reused_after_withdrawal(patch, tmp_path):
    common, value, _ = patch
    first, receipt = retain_revision(common, tmp_path / 'first-chain-revision', 'first')
    initial = common[:10]
    initial_note = Path(ws.load_json(initial[8])['items'][0]['note_path'])
    second_base = (*initial[:8], tmp_path / 'first-chain-revision' / revision.FILES[0],
                   receipt['revised_declaration_bytes_sha256'])
    # The current declaration has withdrawn the old note; standalone
    # revision can accept it, but a full retained chain must refuse reuse.
    args = second_revision(second_base, tmp_path, initial_note)
    second, _ = retain_revision(args, tmp_path / 'second-chain-revision', 'second')
    index = tmp_path / 'chain-index.json'
    value = {'format': chain.INDEX, 'template_sha256': initial[7],
             'initial_declaration_bytes_sha256': initial[9], 'revisions': [first, second]}
    collector.save(index, ws.json_bytes(value))
    with pytest.raises(ValueError):
        chain.preview(*initial, index, collector.sha(index.read_bytes()), confirmed=True)


def test_old_withdrawal_note_tampering_refused(retained_chain):
    common, value = retained_chain
    first_patch = ws.load_json(Path(value['revisions'][0]['patch_path']))
    path = Path(first_patch['changes'][0]['note_path'])
    path.write_bytes(b'changed')
    with pytest.raises(ValueError):
        chain.preview(*common, confirmed=True)


def test_wrong_preview_and_overlap(retained_chain, tmp_path):
    common, value = retained_chain
    target = tmp_path / 'wrong'
    with pytest.raises(ValueError):
        chain.export(*common, target, '0'*64, confirmed=True)
    assert not target.exists()
    digest = chain.preview(*common, confirmed=True)[chain.PIN]
    protected = Path(value['revisions'][0]['bundle_path']) / 'nested'
    with pytest.raises(ValueError):
        chain.export(*common, protected, digest, confirmed=True)
    with pytest.raises(ValueError):
        chain.preview(*common)


def test_note_budget_refusal(retained_chain, monkeypatch):
    common, _ = retained_chain
    monkeypatch.setattr(chain, 'MAX_RETAINED_NOTES', 1)
    with pytest.raises(ValueError):
        chain.preview(*common, confirmed=True)


def test_cli_round_trip(retained_chain, tmp_path, capsys):
    common, value = retained_chain
    flags = ['--confirm-local']
    for name, v in zip(('packet', 'packet-sha256', 'index', 'index-sha256',
                        'source', 'source-sha256', 'template', 'template-sha256',
                        'base', 'base-sha256', 'chain-index', 'chain-index-sha256'), common):
        flags.extend(['--' + name, str(v)])
    assert chain.main(['preview', *flags]) == 0
    digest = capsys.readouterr().out.strip()
    flags.extend(['--bundle', str(tmp_path / 'chain'), '--bundle-sha256', digest])
    assert chain.main(['export', *flags]) == 0
    assert chain.main(['verify', *flags]) == 0


@pytest.mark.parametrize('size', [0, -1, True, 32769, '1'])
def test_invalid_retained_note_size(size):
    with pytest.raises(ValueError):
        chain._retained_note(Path('/private/note'), 'a'*64, size, set(), set(), 0)


def test_original_item_change_without_transition_refused(retained_chain):
    common, value = retained_chain
    initial = common[:10]
    _, rows = chain._index(common[-2], common[-1], initial[7], initial[9])
    template, declarations, receipts, snapshots, total, notes, _ = chain._walk(initial, rows)
    # Item 2 has no declared change in the second revision.
    declarations[-1]['items'][1]['state'] = 'pending'
    with pytest.raises(ValueError):
        chain._project(template, declarations, receipts, snapshots, rows, common[-1], total, notes)


def test_copied_withdrawn_note_cannot_be_reused(patch, tmp_path):
    common, value, _ = patch
    first, receipt = retain_revision(common, tmp_path / 'first-chain-revision', 'first')
    initial = common[:10]
    initial_note = Path(ws.load_json(initial[8])['items'][0]['note_path'])
    copied = tmp_path / 'copied-old-note.txt'
    collector.save(copied, initial_note.read_bytes())
    second_base = (*initial[:8], tmp_path / 'first-chain-revision' / revision.FILES[0],
                   receipt['revised_declaration_bytes_sha256'])
    args = second_revision(second_base, tmp_path, copied)
    second, _ = retain_revision(args, tmp_path / 'second-chain-revision', 'second')
    index = tmp_path / 'chain-index.json'
    collector.save(index, ws.json_bytes({
        'format': chain.INDEX, 'template_sha256': initial[7],
        'initial_declaration_bytes_sha256': initial[9], 'revisions': [first, second],
    }))
    with pytest.raises(ValueError):
        chain.preview(*initial, index, collector.sha(index.read_bytes()), confirmed=True)


def test_later_source_change_invalidates_retained_chain(retained_chain, tmp_path):
    common, _ = retained_chain
    digest = chain.preview(*common, confirmed=True)[chain.PIN]
    target = tmp_path / 'chain'
    chain.export(*common, target, digest, confirmed=True)
    source = common[4] / 'history.json'
    source.write_bytes(source.read_bytes() + b' ')
    with pytest.raises(ValueError):
        chain.verify(*common, target, digest, confirmed=True)


def test_retained_index_cannot_be_output(retained_chain):
    common, _ = retained_chain
    digest = chain.preview(*common, confirmed=True)[chain.PIN]
    original = common[-2].read_bytes()
    with pytest.raises(ValueError):
        chain.export(*common, common[-2], digest, confirmed=True)
    assert common[-2].read_bytes() == original
