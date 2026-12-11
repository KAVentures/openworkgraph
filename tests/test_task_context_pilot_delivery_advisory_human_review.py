"""Original advice remains untrusted even after a declared human review."""
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_history as history
from evals import task_context_pilot_delivery_advisory_human_review as review
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_history import retained
from test_task_context_pilot_delivery_advisory_exchange import standalone
from test_task_context_pilot_delivery_continuity_advisory import prepared
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def human(retained, tmp_path):
    common = retained[:4]
    source = tmp_path / 'history'
    source_pin = history.preview(*common, confirmed=True)[history.PIN]
    history.export(*common, source, source_pin, confirmed=True)
    common = (*common, source, source_pin)
    template_path = tmp_path / 'review-template.json'
    template = review.template(*common, template_path, confirmed=True)
    common = (*common, template_path, template[review.TEMPLATE_PIN])
    declaration_path = tmp_path / 'review-declaration.json'
    review.declaration_template(*common, declaration_path, confirmed=True)
    declaration = ws.load_json(declaration_path)
    return common, declaration_path, declaration, template


def pin(path, value):
    path.write_bytes(ws.json_bytes(value))
    return collector.sha(path.read_bytes())


def declare(human, tmp_path, state='investigate_listed_step'):
    common, path, value, template = human
    note = tmp_path / 'note.txt'
    collector.save(note, b'Private human review note. <script>not executable</script>')
    row = value['items'][0]
    row.update(state=state, reviewer_id='declared-person', review_date='2026-01-03',
               selected_step=template['items'][0]['allowed_review_steps'][0]
               if state == 'investigate_listed_step' else None,
               note_path=str(note.resolve()), note_bytes_sha256=collector.sha(note.read_bytes()))
    digest = pin(path, value)
    return (*common, path, digest), note


@pytest.mark.parametrize('state', review.STATES[1:])
def test_declaration_does_not_close_original_action(human, tmp_path, state):
    common, _ = declare(human, tmp_path, state)
    digest = review.preview(*common, confirmed=True)[review.PIN]
    target = tmp_path / 'review'
    review.export(*common, target, digest, confirmed=True)
    assert review.verify(*common, target, digest, confirmed=True)[review.PIN] == digest
    report = ws.load_json(target / review.FILES[0])
    row = report['items'][0]
    assert row['human_review']['state'] == state
    assert 'retained_disagreement' in row['concerns']
    assert report['human_review_state_counts'][state] == 1
    assert report['human_review_state_counts']['pending'] == 1
    assert not row['retained_concerns_resolved'] and not row['original_action_resolved']
    assert not report['all_selected_items_have_declared_review']
    assert not report['reviewer_identity_verified'] and not report['execution_authorized']
    assert b'declared-person' not in (target / review.FILES[1]).read_bytes()
    assert b'<script>' not in (target / review.FILES[1]).read_bytes()
    assert 'Private human review note' not in (target / review.FILES[0]).read_text()


def test_pending_template_retains_every_item(human):
    common, path, value, template = human
    assert len(value['items']) == template['selected_item_count'] == 2
    assert all(r['state'] == 'pending' for r in value['items'])
    raw, reviewed, notes = review._read_declaration(path, collector.sha(path.read_bytes()), template)
    assert not notes and len(reviewed) == 2
    assert review._report(template, collector.sha(raw), reviewed)['human_review_state_counts']['pending'] == 2


@pytest.mark.parametrize('which', [
    'wrong_pin', 'wrong_template', 'wrong_format', 'missing_item', 'duplicate_item',
    'boolean_item', 'bad_state', 'extra_field', 'bad_date', 'bad_reviewer',
    'bad_step', 'missing_note', 'relative_note', 'bad_note_pin', 'tampered_note',
    'pending_with_note', 'decline_with_step', 'noncanonical_declaration', 'reuse_note',
    'oversized_note', 'invalid_utf8_note', 'blank_note', 'nul_note',
])
def test_bad_declarations_refused(human, tmp_path, which):
    common, note = declare(human, tmp_path)
    _, path, value, template = human
    row, second = value['items']
    if which == 'wrong_pin':
        digest = '0'*64
    elif which == 'wrong_template':
        value['template_sha256'] = '0'*64
    elif which == 'wrong_format':
        value['format'] = 'other'
    elif which == 'missing_item':
        value['items'].pop()
    elif which == 'duplicate_item':
        second['item'] = row['item']
    elif which == 'boolean_item':
        row['item'] = True
    elif which == 'bad_state':
        row['state'] = 'approved'
    elif which == 'extra_field':
        row['execution_authorized'] = True
    elif which == 'bad_date':
        row['review_date'] = '2026-02-30'
    elif which == 'bad_reviewer':
        row['reviewer_id'] = '../other'
    elif which == 'bad_step':
        row['selected_step'] = 'close_gate'
    elif which == 'missing_note':
        row['note_path'] = None
    elif which == 'relative_note':
        row['note_path'] = 'note.txt'
    elif which == 'bad_note_pin':
        row['note_bytes_sha256'] = '0'*64
    elif which == 'tampered_note':
        note.write_bytes(b'changed')
    elif which == 'pending_with_note':
        row['state'] = 'pending'
    elif which == 'decline_with_step':
        row['state'] = 'decline_advice'
    elif which == 'noncanonical_declaration':
        path.write_bytes(path.read_bytes() + b' ')
        digest = collector.sha(path.read_bytes())
    elif which == 'reuse_note':
        second.update(row, item=second['item'], selected_step=template['items'][1]['allowed_review_steps'][0])
    else:
        raw = {'oversized_note': b'a'*(review.MAX_NOTE+1), 'invalid_utf8_note': b'\xff',
               'blank_note': b'  ', 'nul_note': b'a\x00b'}[which]
        note.write_bytes(raw)
        row['note_bytes_sha256'] = collector.sha(raw)
    if which not in ('wrong_pin', 'noncanonical_declaration'):
        digest = pin(path, value)
    with pytest.raises((ValueError, OSError, TypeError)):
        review.preview(*common[:-1], digest, confirmed=True)


@pytest.mark.parametrize('name', review.FILES)
def test_saved_bundle_tamper_refused(human, tmp_path, name):
    common, _ = declare(human, tmp_path)
    digest = review.preview(*common, confirmed=True)[review.PIN]
    target = tmp_path / 'review'
    review.export(*common, target, digest, confirmed=True)
    file = target / name
    file.write_bytes(file.read_bytes() + b' ')
    with pytest.raises(ValueError):
        review.verify(*common, target, digest, confirmed=True)


def test_source_and_template_pins(human, tmp_path):
    common, _ = declare(human, tmp_path)
    with pytest.raises(ValueError):
        review.preview(*common[:7], '0'*64, *common[8:], confirmed=True)
    source = common[4] / history.FILES[0]
    source.write_bytes(source.read_bytes() + b' ')
    with pytest.raises(ValueError):
        review.preview(*common, confirmed=True)


def test_wrong_preview_and_overlap(human, tmp_path):
    common, note = declare(human, tmp_path)
    target = tmp_path / 'wrong'
    with pytest.raises(ValueError):
        review.export(*common, target, '0'*64, confirmed=True)
    assert not target.exists()
    digest = review.preview(*common, confirmed=True)[review.PIN]
    with pytest.raises(ValueError):
        review.export(*common, common[4] / 'nested', digest, confirmed=True)
    with pytest.raises(ValueError):
        review.preview(*common)


def test_cli_preview_export_verify(human, tmp_path, capsys):
    common, _ = declare(human, tmp_path)
    flags = ['--confirm-local']
    for name, value in zip(('packet', 'packet-sha256', 'index', 'index-sha256',
                            'source', 'source-sha256', 'template', 'template-sha256',
                            'declaration', 'declaration-sha256'), common):
        flags.extend(['--' + name, str(value)])
    assert review.main(['preview', *flags]) == 0
    digest = capsys.readouterr().out.strip()
    flags.extend(['--bundle', str(tmp_path / 'review'), '--bundle-sha256', digest])
    assert review.main(['export', *flags]) == 0
    assert review.main(['verify', *flags]) == 0


def test_reused_note_bytes_with_distinct_paths_refused(human, tmp_path):
    common, note = declare(human, tmp_path)
    _, path, value, template = human
    second_note = tmp_path / 'second-note.txt'
    collector.save(second_note, note.read_bytes())
    value['items'][1].update(value['items'][0], item=2,
                            selected_step=template['items'][1]['allowed_review_steps'][0],
                            note_path=str(second_note.resolve()))
    digest = pin(path, value)
    with pytest.raises(ValueError):
        review.preview(*common[:-1], digest, confirmed=True)
