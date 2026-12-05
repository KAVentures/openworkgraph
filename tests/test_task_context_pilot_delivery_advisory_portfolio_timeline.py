"""Retained portfolio timeline verification across real immutable updates."""
import copy
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_packet_plan as planner
from evals import task_context_pilot_delivery_advisory_portfolio as portfolio
from evals import task_context_pilot_delivery_advisory_portfolio_progress as progress
from evals import task_context_pilot_delivery_advisory_portfolio_timeline as timeline
from evals import task_context_pilot_delivery_advisory_registration as registration
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_portfolio import planned, progressed, revised, register
from test_task_context_pilot_delivery_advisory_multi_packet import build_packet
from test_task_context_pilot_delivery_advisory_packet_plan import original
from test_task_context_pilot_delivery_advisory_human_review import pin
from test_task_context_pilot_delivery_registered_continuity import registered_pair


def retain_update(common, replacements, tmp_path, uid):
    patch = tmp_path / (uid + '-patch.json')
    value = progress.patch_template(*common, [row['packet_number'] for row in replacements],
                                    patch, confirmed=True)
    for change, replacement in zip(value['changes'], replacements):
        change['replacement'] = replacement
    patch_pin = pin(patch, value)
    args = (*common, patch, patch_pin)
    receipt = progress.preview(*args, confirmed=True)
    bundle = tmp_path / (uid + '-progress')
    progress.export(*args, bundle, receipt[progress.PIN], confirmed=True)
    row = {'update_id': uid, 'patch_path': str(patch.resolve()), 'patch_bytes_sha256': patch_pin,
           'bundle_path': str(bundle.resolve()), 'bundle_sha256': receipt[progress.PIN]}
    return (*common[:6], bundle / progress.FILES[0], receipt['revised_index_bytes_sha256']), row


def declaration(common, rows, tmp_path):
    value = {'format': timeline.INDEX, 'plan_sha256': common[5],
             'initial_index_bytes_sha256': common[7], 'updates': rows}
    path = tmp_path / 'timeline-index.json'
    collector.save(path, ws.json_bytes(value))
    return (*common, path, collector.sha(path.read_bytes())), value


@pytest.fixture
def retained_timeline(planned, tmp_path):
    common, value = planned
    original = build_packet(tmp_path / 'timeline-packet-a', common[:4], [2, 1],
                            ['investigate_listed_step', 'pending'])
    descriptor = tmp_path / 'timeline-review-descriptor.json'
    descriptor_pin = register(common, original, descriptor)
    first = dict(value['packets'][0], state='exported', packet_dir=original['packet_dir'])
    next_args, first_row = retain_update(common, [first], tmp_path, 'first')
    second = dict(first, state='review_registered', review_descriptor=str(descriptor.resolve()),
                  review_descriptor_sha256=descriptor_pin)
    packet_b = tmp_path / 'timeline-packet-b'
    planner.export_packet(*common[:6], 2, packet_b, confirmed=True)
    third = dict(value['packets'][1], state='exported', packet_dir=str(packet_b.resolve()))
    current_args, second_row = retain_update(next_args, [second, third], tmp_path, 'second')
    args, index = declaration(common, [first_row, second_row], tmp_path)
    return args, index, current_args


def report(args, destination):
    digest = timeline.preview(*args, confirmed=True)[timeline.PIN]
    receipt = timeline.export(*args, destination, digest, confirmed=True)
    assert timeline.verify(*args, destination, digest, confirmed=True) == receipt
    return ws.load_json(destination / timeline.FILES[0]), receipt


def test_timeline_preserves_every_original_action(retained_timeline, tmp_path):
    common, value, current = retained_timeline
    target = tmp_path / 'timeline'
    result, receipt = report(common, target)
    assert result['original_action_count'] == 3 and result['update_count'] == 2
    assert result['initial_action_state_counts']['planned_not_exported'] == 3
    assert result['current_action_state_counts'] == {
        'outside_plan': 0, 'planned_not_exported': 0, 'packet_exported': 1,
        'review_pending': 1, 'human_review_declared': 1}
    first, second, third = result['actions']
    assert first['state_history'] == ['planned_not_exported', 'packet_exported', 'review_pending']
    assert second['state_history'] == ['planned_not_exported', 'packet_exported', 'human_review_declared']
    assert third['state_history'] == ['planned_not_exported', 'planned_not_exported', 'packet_exported']
    assert second['ever_reviewed_in_declared_snapshots']
    assert not first['ever_reviewed_in_declared_snapshots']
    assert [len(r['changes']) for r in result['actions']] == [2, 2, 1]
    assert [len(r['transitions']) for r in result['packets']] == [2, 1]
    assert receipt['current_index_bytes_sha256'] == current[-1]
    assert result['current_portfolio_sha256'] == portfolio.preview(*current, confirmed=True)['advisory_portfolio_sha256']
    assert result['resolved_original_action_count'] == 0
    assert not result['historical_completeness_verified'] and not result['trusted_chronology_verified']
    assert all(r['retained_withdrawal_count'] is None for r in result['actions'])
    html = (target / timeline.FILES[1]).read_bytes()
    assert b'timeline-packet-a' not in html and str(tmp_path).encode() not in html


def test_retained_withdrawal_not_lost_when_current_pending(revised, tmp_path):
    common, value, _, _ = revised
    current = copy.deepcopy(value['packets'][0])
    before = copy.deepcopy(value)
    descriptor = tmp_path / 'review-descriptor.json'
    before['packets'][0].update(review_descriptor=str(descriptor.resolve()),
                                review_descriptor_sha256=ws.load_json(descriptor)[registration.PIN],
                                revision_chain=None)
    initial = tmp_path / 'initial-index.json'
    collector.save(initial, ws.json_bytes(before))
    args = (*common[:6], initial, collector.sha(initial.read_bytes()))
    _, row = retain_update(args, [current], tmp_path, 'timeline-withdrawal')
    declared, _ = declaration(args, [row], tmp_path)
    result, _ = report(declared, tmp_path / 'timeline')
    action = result['actions'][1]
    assert action['state_history'] == ['human_review_declared', 'review_pending']
    assert action['ever_reviewed_in_declared_snapshots']
    assert action['review_no_longer_current_in_snapshots']
    assert action['prior_review_no_longer_current_in_chain']
    assert action['retained_withdrawal_count'] == 1
    assert result['review_no_longer_current_in_snapshots_count'] == 1
    assert result['retained_withdrawal_count_in_declared_chains'] == 1


@pytest.mark.parametrize('which', ['pin', 'plan', 'initial', 'format', 'missing', 'too_many',
                                  'duplicate_id', 'duplicate_patch', 'duplicate_bundle',
                                  'wrong_patch_pin', 'wrong_bundle_pin', 'duplicate_pin',
                                  'reverse', 'skip_first', 'relative_path', 'extra_field',
                                  'boolean_id', 'noncanonical'])
def test_bad_timeline_refused(retained_timeline, which):
    common, value, _ = retained_timeline
    first, second = value['updates']
    if which == 'pin':
        digest = '0'*64
    elif which == 'plan':
        value['plan_sha256'] = '0'*64
    elif which == 'initial':
        value['initial_index_bytes_sha256'] = '0'*64
    elif which == 'format':
        value['format'] = 'other'
    elif which == 'missing':
        value['updates'] = []
    elif which == 'too_many':
        value['updates'] *= 7
    elif which == 'duplicate_id':
        second['update_id'] = first['update_id'].upper()
    elif which == 'duplicate_patch':
        second['patch_path'] = first['patch_path']
    elif which == 'duplicate_bundle':
        second['bundle_path'] = first['bundle_path']
    elif which == 'wrong_patch_pin':
        first['patch_bytes_sha256'] = '0'*64
    elif which == 'wrong_bundle_pin':
        first['bundle_sha256'] = '0'*64
    elif which == 'duplicate_pin':
        second['bundle_sha256'] = first['bundle_sha256']
    elif which == 'reverse':
        value['updates'].reverse()
    elif which == 'skip_first':
        value['updates'] = [second]
    elif which == 'relative_path':
        first['patch_path'] = 'relative'
    elif which == 'extra_field':
        first['approved'] = True
    elif which == 'boolean_id':
        first['update_id'] = True
    else:
        common[-2].write_bytes(common[-2].read_bytes() + b' ')
        digest = collector.sha(common[-2].read_bytes())
    if which not in ('pin', 'noncanonical'):
        digest = pin(common[-2], value)
    with pytest.raises(ValueError):
        timeline.preview(*common[:-1], digest, confirmed=True)


@pytest.mark.parametrize('number', [0, 1])
@pytest.mark.parametrize('name', progress.FILES)
def test_retained_update_tampering_refused(retained_timeline, number, name):
    common, value, _ = retained_timeline
    path = Path(value['updates'][number]['bundle_path']) / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        timeline.preview(*common, confirmed=True)


@pytest.mark.parametrize('name', timeline.FILES)
def test_saved_timeline_tamper_refused(retained_timeline, tmp_path, name):
    common, _, _ = retained_timeline
    digest = timeline.preview(*common, confirmed=True)[timeline.PIN]
    target = tmp_path / 'timeline'
    timeline.export(*common, target, digest, confirmed=True)
    path = target / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        timeline.verify(*common, target, digest, confirmed=True)


def test_wrong_preview_and_overlap(retained_timeline, tmp_path):
    common, value, _ = retained_timeline
    target = tmp_path / 'wrong'
    with pytest.raises(ValueError):
        timeline.export(*common, target, '0'*64, confirmed=True)
    assert not target.exists()
    digest = timeline.preview(*common, confirmed=True)[timeline.PIN]
    protected = Path(value['updates'][0]['bundle_path']) / 'nested'
    with pytest.raises(ValueError):
        timeline.export(*common, protected, digest, confirmed=True)
    with pytest.raises(ValueError):
        timeline.preview(*common)


def test_original_source_change_invalidates_timeline(retained_timeline):
    common, _, _ = retained_timeline
    path = common[2] / 'continuity.json'
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        timeline.preview(*common, confirmed=True)


def test_undeclared_action_change_refused(retained_timeline):
    common, value, _ = retained_timeline
    snapshots, receipts, _ = timeline._walk(common[:6], common[6], common[7], value['updates'])
    snapshots[1]['actions'][2]['state'] = 'packet_exported'
    with pytest.raises(ValueError):
        timeline._project(snapshots, receipts, value['updates'], common[-1])


def test_original_ordinal_change_refused(retained_timeline):
    common, value, _ = retained_timeline
    snapshots, receipts, _ = timeline._walk(common[:6], common[6], common[7], value['updates'])
    snapshots[-1]['actions'][0]['source'] = 'invented'
    with pytest.raises(ValueError):
        timeline._project(snapshots, receipts, value['updates'], common[-1])


def test_cli_round_trip(retained_timeline, tmp_path, capsys):
    common, _, _ = retained_timeline
    paths, pins, source, source_pin, plan, plan_pin, initial, initial_pin, index, index_pin = common
    flags = ['--source', str(source), '--source-sha256', source_pin,
             '--plan', str(plan), '--plan-sha256', plan_pin,
             '--initial-index', str(initial), '--initial-index-sha256', initial_pin,
             '--timeline-index', str(index), '--timeline-index-sha256', index_pin, '--confirm-local']
    for path, digest in zip(paths, pins):
        flags.extend(['--descriptor', str(path), '--descriptor-sha256', digest])
    assert timeline.main(['preview', *flags]) == 0
    digest = capsys.readouterr().out.strip()
    flags.extend(['--bundle', str(tmp_path / 'timeline'), '--bundle-sha256', digest])
    assert timeline.main(['export', *flags]) == 0
    assert timeline.main(['verify', *flags]) == 0
