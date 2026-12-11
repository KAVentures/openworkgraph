"""Private registration verifies worklist bundles and composes pinned descriptors."""
import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_action_queue as queue
from evals import task_context_pilot_delivery_review_continuity as continuity
from evals import task_context_pilot_delivery_review_registration as registration
from evals import task_context_pilot_delivery_review_worklist as worklist
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_review_continuity import retained_snapshot, local_row
from test_task_context_pilot_delivery_action_queue import actual, opts
from test_task_context_pilot_input_lineage import chain, build
from test_task_context_pilot_context_evidence import approved
from test_task_context_pilot_enrollment import setup


def descriptor(tmp_path, sid, date='2026-01-03', mode='intake'):
    row = {k: str((tmp_path / sid / k).resolve()) for k in continuity.PATH_FIELDS}
    row.update({k: ab.digest({'sid': sid, 'field': k}) for k in continuity.PIN_FIELDS})
    row.update(snapshot_id=sid, as_of=date, queue_as_of='2026-01-01', mode=mode,
               intake_index=None, intake_index_sha256=None, history_index=None,
               history_spec=None, history_spec_sha256=None)
    if mode == 'intake':
        row.update(intake_index=str((tmp_path / sid / 'intake').resolve()),
                   intake_index_sha256='a'*64)
    else:
        row.update(history_index=str((tmp_path / sid / 'history').resolve()),
                   history_spec=str((tmp_path / sid / 'history-spec').resolve()),
                   history_spec_sha256='b'*64)
    return queue._digest({
        'format': registration.FORMAT, 'suite_sha256': 'd'*64,
        'snapshot': row, 'worklist_bundle_sha256': 'c'*64,
        'worklist_bundle_dir': str((tmp_path / sid / 'bundle').resolve()),
        'execution_authorized': False,
    }, 'descriptor_sha256')


def rehash(value):
    return queue._digest({k: v for k, v in value.items() if k != 'descriptor_sha256'},
                         'descriptor_sha256')


def pairs(*values):
    return [(v, v['descriptor_sha256']) for v in values]


@pytest.mark.parametrize('which', ['pin', 'wrong_format', 'authorization', 'path', 'bad_id',
                                  'bad_date', 'extra_field', 'bad_mode', 'mixed_basis',
                                  'missing_history', 'bad_worklist_pin'])
def test_exact_descriptor_integrity(tmp_path, which):
    value = descriptor(tmp_path, 'first')
    row = value['snapshot']
    if which == 'pin':
        with pytest.raises(ValueError):
            registration._check_descriptor(value, '0'*64)
        return
    if which == 'wrong_format':
        value['format'] = 'other'
    elif which == 'authorization':
        value['execution_authorized'] = True
    elif which == 'path':
        row['members'] = 'relative'
    elif which == 'bad_id':
        row['snapshot_id'] = '../other'
    elif which == 'bad_date':
        row['as_of'] = '2025-01-01'
    elif which == 'extra_field':
        row['approved'] = True
    elif which == 'bad_mode':
        row['mode'] = 'other'
    elif which == 'mixed_basis':
        row['history_spec_sha256'] = 'a'*64
    elif which == 'missing_history':
        row['mode'] = 'history'
    else:
        row['worklist_sha256'] = 'bad'
    value = rehash(value)
    with pytest.raises((ValueError, TypeError)):
        registration._check_descriptor(value, value['descriptor_sha256'])


@pytest.mark.parametrize('which', ['different_suite', 'duplicate_id', 'duplicate_review',
                                  'duplicate_queue', 'duplicate_worklist', 'reverse_date',
                                  'too_few', 'too_many'])
def test_registration_order_and_distinct_reviews(tmp_path, which):
    a = descriptor(tmp_path, 'first')
    b = descriptor(tmp_path, 'second', '2026-01-04', 'history')
    if which == 'different_suite':
        b['suite_sha256'] = 'f'*64
    elif which == 'duplicate_id':
        b['snapshot']['snapshot_id'] = 'FIRST'
    elif which == 'duplicate_review':
        b['snapshot']['delivery_review_sha256'] = a['snapshot']['delivery_review_sha256']
    elif which == 'duplicate_queue':
        b['snapshot']['queue_sha256'] = a['snapshot']['queue_sha256']
    elif which == 'duplicate_worklist':
        b['snapshot']['worklist_sha256'] = a['snapshot']['worklist_sha256']
    elif which == 'reverse_date':
        b['snapshot']['as_of'] = '2026-01-02'
    elif which == 'too_few':
        with pytest.raises(ValueError):
            registration._index(pairs(a))
        return
    else:
        with pytest.raises(ValueError):
            registration._index(pairs(*([a] * 13)))
        return
    with pytest.raises(ValueError):
        registration._index(pairs(a, rehash(b)))


def test_same_day_descriptors_compose_original_index(tmp_path, capsys):
    a, b = descriptor(tmp_path, 'first'), descriptor(tmp_path, 'second', mode='history')
    paths = [tmp_path / 'first.json', tmp_path / 'second.json']
    for path, value in zip(paths, (a, b)):
        collector.save(path, ws.json_bytes(value))
        assert registration.read_descriptor(path, value['descriptor_sha256']) == value
    target = tmp_path / 'index.json'
    flags = ['assemble-index', '--output', str(target), '--confirm-local']
    for path, value in zip(paths, (a, b)):
        flags.extend(['--descriptor', str(path), '--descriptor-sha256', value['descriptor_sha256']])
    assert registration.main(flags) == 0
    index = ws.load_json(target)
    assert capsys.readouterr().out.strip() == ab.digest(index)
    assert index == {'format': continuity.INDEX, 'snapshots': [a['snapshot'], b['snapshot']]}
    assert 'execution_authorized' not in index
    with pytest.raises(ValueError):
        registration.assemble(paths, ['0'*64, b['descriptor_sha256']],
                              tmp_path / 'bad.json', confirmed=True)
    with pytest.raises(ValueError):
        registration.assemble([paths[0], paths[0]], [a['descriptor_sha256']]*2,
                              tmp_path / 'duplicate.json', confirmed=True)
    with pytest.raises(ValueError):
        registration.assemble(paths, [a['descriptor_sha256'], b['descriptor_sha256']],
                              target, confirmed=True)
    # Exact canonical bytes are required, not just equivalent JSON.
    paths[0].write_bytes(paths[0].read_bytes() + b' ')
    with pytest.raises(ValueError):
        registration.read_descriptor(paths[0], a['descriptor_sha256'])


def test_record_real_verified_worklist_descriptor(actual, tmp_path, capsys):
    args, original, actions, declarations, submissions, date = actual
    options = opts(actual)
    options.pop('confirmed')
    snapshot = retained_snapshot('actual', args, options)
    for mid, value in args[7].items():
        collector.save(args[0][mid].parent / 'review.json', ws.json_bytes(value))
    bundle = tmp_path / 'worklist-bundle'
    receipt = worklist.export(
        *args, queue_options=options, queue_pin=snapshot['queue_pin'], mode='intake',
        basis=snapshot['basis'], basis_pin=snapshot['basis_pin'], destination=bundle,
        confirmed=True)
    row = local_row(snapshot, tmp_path, 'actual')
    target = tmp_path / 'descriptor.json'
    flags = ['record', '--confirm-local', '--output', str(target),
             '--worklist-bundle', str(bundle),
             '--worklist-bundle-sha256', receipt['delivery_review_worklist_bundle_sha256']]
    for key in (*continuity.PATH_FIELDS, *continuity.PIN_FIELDS,
                'queue_as_of', 'snapshot_id', 'intake_index', 'intake_index_sha256', 'as_of'):
        if key == 'worklist_sha256':
            continue
        flags.extend(['--' + key.replace('_', '-'), row[key]])
    assert registration.main(flags) == 0
    pin = capsys.readouterr().out.strip()
    value = registration.read_descriptor(target, pin)
    assert value['snapshot'] == row
    assert value['suite_sha256'] == args[1]['suite_sha256']
    assert value['worklist_bundle_sha256'] == receipt['delivery_review_worklist_bundle_sha256']
    assert value['worklist_bundle_dir'] == str(bundle.resolve())
    assert not value['execution_authorized']
