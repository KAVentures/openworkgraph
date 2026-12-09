"""Progress authoring derives packet custody instead of accepting copied metadata."""
import copy
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_packet_plan as planner
from evals import task_context_pilot_delivery_advisory_portfolio as portfolio
from evals import task_context_pilot_delivery_advisory_portfolio_progress as progress
from evals import task_context_pilot_delivery_advisory_progress_authoring as author
from evals import task_context_pilot_delivery_advisory_registration as registration
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_portfolio import planned, progressed, revised, register
from test_task_context_pilot_delivery_advisory_multi_packet import build_packet
from test_task_context_pilot_delivery_advisory_packet_plan import original
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def authored(planned, tmp_path):
    common, value = planned
    original = build_packet(tmp_path / 'authoring-packet-a', common[:4], [2, 1],
                            ['investigate_listed_step', 'pending'])
    descriptor = tmp_path / 'authoring-descriptor.json'
    descriptor_pin = register(common, original, descriptor)
    packet_b = tmp_path / 'authoring-packet-b'
    planner.export_packet(*common[:6], 2, packet_b, confirmed=True)
    changes = author.spec([author.exported(2, packet_b),
                           author.registered(1, descriptor, descriptor_pin)])
    return (*common, changes), descriptor, packet_b


def test_patch_uses_exact_review_descriptor(authored, tmp_path):
    common, descriptor, packet_b = authored
    digest = author.preview(*common, confirmed=True)
    target = tmp_path / 'patch.json'
    author.export(*common, target, digest, confirmed=True)
    assert author.verify(*common, target, digest, confirmed=True) == digest
    patch = ws.load_json(target)
    assert [r['packet_number'] for r in patch['changes']] == [1, 2]
    first, second = [r['replacement'] for r in patch['changes']]
    registered = ws.load_json(descriptor)['packet_review']
    assert first['packet_dir'] == registered['packet_dir']
    assert second['packet_dir'] == str(packet_b.resolve())
    assert first['state'] == 'review_registered'
    assert second['state'] == 'exported'
    args = (*common[:-1], target, digest)
    receipt = progress.preview(*args, confirmed=True)
    bundle = tmp_path / 'progress'
    progress.export(*args, bundle, receipt[progress.PIN], confirmed=True)
    assert progress.verify(*args, bundle, receipt[progress.PIN], confirmed=True) == receipt
    assert receipt['current_action_state_counts']['human_review_declared'] == 1
    assert receipt['current_action_state_counts']['review_pending'] == 1
    assert receipt['current_action_state_counts']['packet_exported'] == 1
    assert not receipt['execution_authorized']


def test_input_order_is_canonical(authored):
    common, _, _ = authored
    value = dict(common[-1], changes=list(reversed(common[-1]['changes'])))
    assert author.preview(*common, confirmed=True) == author.preview(*common[:-1], value, confirmed=True)


@pytest.mark.parametrize('which', [
    'wrong_descriptor_pin', 'wrong_packet', 'copied_directory', 'duplicate',
    'extra_field', 'unknown_state', 'bad_number', 'boolean_number',
    'synthetic_review', 'wrong_export_path', 'wrong_base_pin', 'wrong_plan_pin',
    'empty', 'wrong_format',
])
def test_bad_changes_refused(authored, which):
    common, descriptor, packet_b = authored
    value = copy.deepcopy(common[-1])
    args = list(common[:-1])
    exported, registered = value['changes']
    if which == 'wrong_descriptor_pin':
        registered['review_descriptor_sha256'] = '0'*64
    elif which == 'wrong_packet':
        registered['packet_number'], exported['packet_number'] = 2, 1
    elif which == 'copied_directory':
        registered['packet_dir'] = str(packet_b.resolve())
    elif which == 'duplicate':
        exported['packet_number'] = registered['packet_number']
    elif which == 'extra_field':
        registered['approved'] = True
    elif which == 'unknown_state':
        exported['state'] = 'approved'
    elif which == 'bad_number':
        exported['packet_number'] = 3
    elif which == 'boolean_number':
        exported['packet_number'] = True
    elif which == 'synthetic_review':
        exported['review_descriptor'] = str(descriptor.resolve())
    elif which == 'wrong_export_path':
        exported['packet_dir'] = str(common[2].resolve())
    elif which == 'wrong_base_pin':
        args[7] = '0'*64
    elif which == 'wrong_plan_pin':
        args[5] = '0'*64
    elif which == 'empty':
        value['changes'] = []
    else:
        value['format'] = 'other'
    with pytest.raises((ValueError, OSError)):
        author.preview(*args, value, confirmed=True)


def test_wrong_preview_and_overlap(authored, tmp_path):
    common, descriptor, packet_b = authored
    target = tmp_path / 'patch.json'
    with pytest.raises(ValueError):
        author.export(*common, target, '0'*64, confirmed=True)
    assert not target.exists()
    digest = author.preview(*common, confirmed=True)
    with pytest.raises(ValueError):
        author.export(*common, descriptor, digest, confirmed=True)
    with pytest.raises(ValueError):
        author.export(*common, packet_b / 'nested.json', digest, confirmed=True)
    with pytest.raises(ValueError):
        author.preview(*common)


def test_saved_patch_tamper_refused(authored, tmp_path):
    common, _, _ = authored
    digest = author.preview(*common, confirmed=True)
    target = tmp_path / 'patch.json'
    author.export(*common, target, digest, confirmed=True)
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        author.verify(*common, target, digest, confirmed=True)


def test_descriptor_tamper_after_preview_refused(authored, tmp_path):
    common, descriptor, _ = authored
    digest = author.preview(*common, confirmed=True)
    descriptor.write_bytes(descriptor.read_bytes() + b' ')
    target = tmp_path / 'patch.json'
    with pytest.raises(ValueError):
        author.export(*common, target, digest, confirmed=True)
    assert not target.exists()


def test_cannot_regress_registered_packet(progressed):
    common, value, _ = progressed
    row = value['packets'][0]
    changes = author.spec([author.exported(1, row['packet_dir'])])
    with pytest.raises(ValueError):
        author.preview(*common, changes, confirmed=True)


def test_revised_review_requires_exact_chain(revised, tmp_path):
    common, value, _, _ = revised
    current = value['packets'][0]
    prior = copy.deepcopy(value)
    descriptor = tmp_path / 'review-descriptor.json'
    prior['packets'][0].update(review_descriptor=str(descriptor.resolve()),
                                review_descriptor_sha256=ws.load_json(descriptor)[registration.PIN],
                                revision_chain=None)
    index = tmp_path / 'before.json'
    collector.save(index, ws.json_bytes(prior))
    args = (*common[:6], index, collector.sha(index.read_bytes()))
    unlinked = author.spec([author.registered(1, current['review_descriptor'],
                                              current['review_descriptor_sha256'])])
    with pytest.raises(ValueError):
        author.preview(*args, unlinked, confirmed=True)
    chain = current['revision_chain']
    ref = author.chain_reference(*(chain[k] for k in portfolio.CHAIN_FIELDS))
    changes = author.spec([author.registered(1, current['review_descriptor'],
                                             current['review_descriptor_sha256'], revision_chain=ref)])
    digest = author.preview(*args, changes, confirmed=True)
    target = tmp_path / 'progress-patch.json'
    author.export(*args, changes, target, digest, confirmed=True)
    receipt = progress.preview(*args, target, digest, confirmed=True)
    assert receipt['current_action_state_counts']['human_review_declared'] == 0
    assert receipt['transitions'][0]['new_chain_state'] == 'verified_declared_chain'


def test_cli_round_trip(authored, tmp_path, capsys):
    common, descriptor, packet_b = authored
    paths, pins, source, source_pin, plan, plan_pin, index, index_pin, value = common
    registered = value['changes'][1]
    flags = ['--source', str(source), '--source-sha256', source_pin,
             '--plan', str(plan), '--plan-sha256', plan_pin,
             '--index', str(index), '--index-sha256', index_pin,
             '--exported', '2', str(packet_b),
             '--registered', '1', str(descriptor), registered['review_descriptor_sha256'],
             '--confirm-local']
    for path, digest in zip(paths, pins):
        flags.extend(['--descriptor', str(path), '--descriptor-sha256', digest])
    assert author.main(['preview', *flags]) == 0
    digest = capsys.readouterr().out.strip()
    flags.extend(['--output', str(tmp_path / 'patch.json'), '--output-sha256', digest])
    assert author.main(['export', *flags]) == 0
    assert author.main(['verify', *flags]) == 0


def test_unattached_revision_chain_refused(authored, capsys):
    common, descriptor, packet_b = authored
    paths, pins, source, source_pin, plan, plan_pin, index, index_pin, value = common
    flags = ['--source', str(source), '--source-sha256', source_pin,
             '--plan', str(plan), '--plan-sha256', plan_pin,
             '--index', str(index), '--index-sha256', index_pin,
             '--exported', '2', str(packet_b), '--confirm-local',
             '--revision-chain', '1', str(index), '0'*64, str(index), '0'*64,
             str(packet_b), '0'*64]
    for path, digest in zip(paths, pins):
        flags.extend(['--descriptor', str(path), '--descriptor-sha256', digest])
    with pytest.raises(SystemExit) as exc:
        author.main(['preview', *flags])
    assert exc.value.code == 2 and not capsys.readouterr().out
