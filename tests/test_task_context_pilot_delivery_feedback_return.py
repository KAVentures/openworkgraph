"""Local reviewer return builder interoperates with the original coordinator."""
import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_action_feedback as feedback
from evals import task_context_pilot_delivery_feedback_return as returns
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_action_feedback import packets


@pytest.fixture
def local(tmp_path):
    packet = packets()['reviewer_a']
    directory = tmp_path / 'packet'
    directory.mkdir(mode=0o700)
    docs = directory / 'submissions'
    docs.mkdir(mode=0o700)
    collector.save(directory / 'packet.json', ws.json_bytes(packet))
    collector.save(directory / 'feedback-template.json',
                   ws.json_bytes(feedback.feedback_template(packet)))
    for i in (0, 2):
        raw = f'submission {i}'.encode()
        collector.save(docs / (collector.sha(raw) + '.bin'), raw)
    pin = packet['reviewer_packet_sha256']
    spec = returns.specification(returns.open_packet(directory, pin))
    notes = tmp_path / 'action-notes'
    notes.mkdir(mode=0o700)
    return directory, pin, spec, notes


def reviewed(local, state='declared_supported'):
    directory, pin, spec, notes = local
    spec['rows'][0].update(state=state, review_date='2026-01-05')
    aid = spec['rows'][0]['action_id']
    raw = b'Explicit reviewer note, not implementation authorization.'
    collector.save(notes / (aid + '.bin'), raw)
    return directory, pin, spec, notes, '2026-01-06'


def test_local_preview_build_and_coordinator_contract(local, tmp_path):
    args = reviewed(local)
    preview = returns.preview(*args, confirmed=True)
    target = tmp_path / 'return'
    result = returns.build(*args, preview['feedback_return_sha256'], target, confirmed=True)
    assert result == preview
    assert result['reviewed_action_count'] == 1 and result['pending_action_count'] == 1
    assert not result['original_queue_recomputed'] and not result['execution_authorized']
    assert not result['original_action_resolved']
    assert set(p.name for p in target.iterdir()) == set(returns.FILES)
    saved = ws.load_json(target / 'feedback.json')
    assert result['feedback_sha256'] == ab.digest(saved)
    rows, pins = feedback._feedback(returns.open_packet(args[0], args[1]), saved,
                                    result['feedback_sha256'], args[-1])
    assert len(pins) == 1
    assert {r['state'] for r in rows} == {'pending', 'declared_supported'}
    assert set(p.name for p in (target / 'notes').iterdir()) == {p + '.bin' for p in pins}
    assert returns.verify(*args[:2], target, result['feedback_return_sha256'], confirmed=True) == result


@pytest.mark.parametrize('which', ['packet_pin', 'packet_bytes', 'template', 'extra_submission',
                                  'altered_submission', 'extra_packet_file'])
def test_local_packet_must_match_independent_pin_and_exact_bytes(local, which):
    directory, pin, _, _ = local
    if which == 'packet_pin':
        pin = '0'*64
    elif which == 'packet_bytes':
        path = directory / 'packet.json'
        path.write_bytes(path.read_bytes() + b'\n')
    elif which == 'template':
        (directory / 'feedback-template.json').write_bytes(b'{}')
    elif which == 'extra_submission':
        collector.save(directory / 'submissions' / 'unexpected.bin', b'unexpected')
    elif which == 'altered_submission':
        next((directory / 'submissions').iterdir()).write_bytes(b'changed')
    else:
        collector.save(directory / 'unexpected.json', b'{}')
    with pytest.raises((ValueError, KeyError)):
        returns.open_packet(directory, pin)


@pytest.mark.parametrize('which', ['missing', 'duplicate', 'foreign', 'approved',
                                  'pending_date', 'missing_note', 'extra_note',
                                  'empty_note', 'duplicate_note', 'future',
                                  'before_submission', 'wrong_reviewer', 'wrong_packet',
                                  'before_queue'])
def test_invalid_local_declared_rows_or_note_files(local, which):
    directory, pin, spec, notes, as_of = reviewed(local)
    rows = spec['rows']
    first_note = notes / (rows[0]['action_id'] + '.bin')
    if which == 'missing':
        rows.pop()
    elif which == 'duplicate':
        rows[1] = dict(rows[0])
    elif which == 'foreign':
        rows[1]['action_id'] = '0'*64
    elif which == 'approved':
        rows[0]['state'] = 'approved'
    elif which == 'pending_date':
        rows[1]['review_date'] = '2026-01-05'
    elif which == 'missing_note':
        first_note.unlink()
    elif which == 'extra_note':
        collector.save(notes / (rows[1]['action_id'] + '.bin'), b'unassigned note')
    elif which == 'empty_note':
        first_note.write_bytes(b'')
    elif which == 'duplicate_note':
        rows[1].update(state='declared_blocked', review_date='2026-01-05')
        collector.save(notes / (rows[1]['action_id'] + '.bin'), first_note.read_bytes())
    elif which == 'future':
        rows[0]['review_date'] = '2026-01-07'
    elif which == 'before_submission':
        rows[0]['review_date'] = '2026-01-01'
    elif which == 'wrong_reviewer':
        spec['declared_reviewer_id'] = 'reviewer_b'
    elif which == 'wrong_packet':
        spec['reviewer_packet_sha256'] = '0'*64
    else:
        as_of = '2026-01-03'
    with pytest.raises(ValueError):
        returns.preview(directory, pin, spec, notes, as_of, confirmed=True)


@pytest.mark.parametrize('which', ['note', 'spec', 'pin'])
def test_changed_approved_preview_cannot_build(local, tmp_path, which):
    args = reviewed(local)
    pin = returns.preview(*args, confirmed=True)['feedback_return_sha256']
    if which == 'note':
        next(args[3].iterdir()).write_bytes(b'new note')
    elif which == 'spec':
        args[2]['rows'][0]['state'] = 'declared_blocked'
    else:
        pin = '0'*64
    target = tmp_path / 'return'
    with pytest.raises(ValueError):
        returns.build(*args, pin, target, confirmed=True)
    assert not target.exists()


@pytest.mark.parametrize('which', ['spec', 'declarations', 'receipt', 'note', 'extra', 'wrong_pin'])
def test_saved_return_must_reproduce_exactly(local, tmp_path, which):
    args = reviewed(local)
    target = tmp_path / 'return'
    pin = returns.preview(*args, confirmed=True)['feedback_return_sha256']
    returns.build(*args, pin, target, confirmed=True)
    if which == 'note':
        next((target / 'notes').iterdir()).write_bytes(b'changed')
    elif which == 'extra':
        collector.save(target / 'extra.json', b'{}')
    elif which == 'wrong_pin':
        pin = '0'*64
    else:
        path = {'spec': 'review-specification.json', 'declarations': 'feedback.json',
                'receipt': 'return-receipt.json'}[which]
        (target / path).write_bytes(b'{}')
    with pytest.raises((ValueError, KeyError)):
        returns.verify(*args[:2], target, pin, confirmed=True)


def test_all_pending_return_explicitly_retained(local, tmp_path):
    args = (*local, '2026-01-04')
    target = tmp_path / 'return'
    result = returns.preview(*args, confirmed=True)
    assert result['reviewed_action_count'] == 0 and result['pending_action_count'] == 2
    assert returns.build(*args, result['feedback_return_sha256'], target, confirmed=True) == result
    assert not list((target / 'notes').iterdir())


def test_overlapping_local_custody_refused(local):
    args = reviewed(local)
    pin = returns.preview(*args, confirmed=True)['feedback_return_sha256']
    with pytest.raises(ValueError):
        returns.build(*args, pin, args[0] / 'nested', confirmed=True)
    with pytest.raises(ValueError):
        returns.preview(*args[:3], args[0] / 'submissions', args[4], confirmed=True)


def test_complete_reviewer_cli(local, tmp_path, capsys):
    directory, pin, spec, notes = local
    common = ['--packet', str(directory), '--packet-sha256', pin, '--confirm-local']
    path = tmp_path / 'spec.json'
    assert returns.main(['template', *common, '--output', str(path)]) == 0
    assert capsys.readouterr().out.strip() == ab.digest(spec)
    args = reviewed(local, state='needs_changes')
    path.write_bytes(ws.json_bytes(args[2]))
    flags = [*common, '--specification', str(path), '--action-notes', str(notes), '--as-of', args[-1]]
    preview = tmp_path / 'preview.json'
    assert returns.main(['preview', *flags, '--output', str(preview)]) == 0
    approved = capsys.readouterr().out.strip()
    assert approved == ws.load_json(preview)['feedback_return_sha256']
    target = tmp_path / 'return'
    assert returns.main(['build', *flags, '--preview-sha256', approved,
                         '--return-dir', str(target)]) == 0
    assert capsys.readouterr().out.strip() == approved
    assert returns.main(['verify', *common, '--return-dir', str(target),
                         '--return-sha256', approved]) == 0
    assert capsys.readouterr().out.strip() == approved
