"""Partition packages retain exact original single-review population and custody."""
import copy
import zipfile

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_workspace as ws
from evals import task_context_pilot_workspace_review as output
from evals import task_context_reviewer_package as pkg
from evals import task_context_reviewer_partitions as parts
from test_task_context_pilot_workspace import setup, prepare
from test_task_context_pilot_workspace_review import fill, grade, session, costs


@pytest.fixture
def prepared(setup):
    root, pin, _ = prepare(setup)
    fill(root, pin)
    return session(root, pin, 'single')


def spec(args):
    result = parts.template(*args, confirmed=True)
    for i, row in enumerate(result['assignments']):
        row['reviewer_id'] = 'reviewer_' + str(i % 3)
    return result


def frozen(args):
    plan = parts.freeze(*args, spec(args), confirmed=True)
    return plan, plan['partition_sha256']


def submissions(args, plan, pin, dest):
    subsets = parts.verify(*args, plan, pin)
    dest.mkdir(mode=0o700)
    pins = {}
    for reviewer, (packet, _) in subsets.items():
        rows = grade(packet, reviewer)
        path = dest / (reviewer + '.json')
        collector.save(path, collector.encode(rows))
        pins[reviewer] = collector.sha(path.read_bytes())
    return pins


def test_partition_exports_and_original_review_integration(prepared, tmp_path):
    root, pin, packet, key, key_pin, saved, saved_pin = prepared
    plan, plan_pin = frozen(prepared)
    assert len(plan['reviewers']) == 3
    assert sum(r['entry_count'] for r in plan['reviewers']) == len(packet['entries'])
    assert not plan['reviewer_independence_verified']
    receipt = parts.export_packages(*prepared, plan, plan_pin, tmp_path / 'packages', confirmed=True)
    seen = set()
    for r in receipt['packages']:
        reviewer = r['reviewer_id']
        path = tmp_path / 'packages' / (reviewer + '.zip')
        verified = pkg.verify(path, r['packet_sha256'], r['package_sha256'], confirmed=True)
        assert not verified['private_key_included']
        with zipfile.ZipFile(path) as archive:
            sub = collector.decode(archive.read(pkg.PACKET))
            assert all(e['review_id'] not in seen for e in sub['entries'])
            seen.update(e['review_id'] for e in sub['entries'])
            assert key_pin not in archive.read(pkg.PACKET).decode()
            assert 'private_key_sha256' not in archive.read(pkg.MANIFEST).decode()
    assert seen == {e['review_id'] for e in packet['entries']}
    directory = tmp_path / 'returns'
    pins = submissions(prepared, plan, plan_pin, directory)
    rows, receipt = parts.merge(*prepared, plan, plan_pin, directory, pins, confirmed=True)
    assert [r['review_id'] for r in rows] == [e['review_id'] for e in packet['entries']]
    assert len({r['reviewer_id'] for r in rows}) == 3
    assert receipt['merged_submission_sha256'] == ab.digest(rows)
    assert not receipt['outcome_verification_performed']
    result = output.review_single(*prepared, rows, *costs(root, pin))
    assert result['decision'] == 'declared_criteria_met_review_required'


@pytest.mark.parametrize('bad', [
    'missing', 'duplicate', 'extra', 'wrong-id', 'unassigned', 'path', 'ground-truth',
    'case-alias', 'wrong-workspace', 'wrong-session', 'wrong-packet',
])
def test_exact_assignment_inventory_and_ground_truth_separation(prepared, bad):
    root, pin, packet, key, key_pin, saved, saved_pin = prepared
    value = spec(prepared)
    rows = value['assignments']
    if bad == 'missing':
        rows.pop()
    elif bad == 'duplicate':
        rows[1] = copy.deepcopy(rows[0])
    elif bad == 'extra':
        rows[0]['slot_id'] = 'private'
    elif bad == 'wrong-id':
        rows[0]['review_id'] = 'f'*32
    elif bad == 'unassigned':
        rows[0]['reviewer_id'] = None
    elif bad == 'path':
        rows[0]['reviewer_id'] = '../reviewer'
    elif bad == 'ground-truth':
        _, forbidden = parts._context(*prepared)
        rows[0]['reviewer_id'] = forbidden[rows[0]['review_id']].upper()
    elif bad == 'case-alias':
        rows[0]['reviewer_id'] = rows[1]['reviewer_id'].upper()
    else:
        value[{'wrong-workspace': 'workspace_sha256', 'wrong-session': 'session_sha256',
               'wrong-packet': 'packet_sha256'}[bad]] = '0'*64
    with pytest.raises(ValueError):
        parts.freeze(*prepared, value, confirmed=True)


def test_dual_mode_cannot_weaken_frozen_reviewer_roster(setup):
    root, pin, _ = prepare(setup)
    fill(root, pin)
    args = session(root, pin, 'dual')
    with pytest.raises(ValueError, match='single-review'):
        parts.template(*args, confirmed=True)


@pytest.mark.parametrize('bad', ['missing-file', 'extra-file', 'wrong-pin', 'modified-file',
                                 'wrong-reviewer', 'wrong-subset', 'missing-grade',
                                 'changed-plan', 'wrong-plan-pin', 'missing-reviewer-pin'])
def test_exact_returns_and_frozen_partition_required(prepared, tmp_path, bad):
    plan, plan_pin = frozen(prepared)
    folder = tmp_path / 'returns'
    pins = submissions(prepared, plan, plan_pin, folder)
    reviewers = list(pins)
    reviewer = reviewers[0]
    path = folder / (reviewer + '.json')
    if bad == 'missing-file':
        path.unlink()
    elif bad == 'extra-file':
        collector.save(folder / 'extra.json', b'[]')
    elif bad == 'wrong-pin':
        pins[reviewer] = '0'*64
    elif bad == 'modified-file':
        path.write_bytes(path.read_bytes() + b' ')
    elif bad in ('wrong-reviewer', 'wrong-subset', 'missing-grade'):
        rows = collector.decode(path.read_bytes())
        if bad == 'wrong-reviewer':
            rows[0]['reviewer_id'] = reviewers[1]
        elif bad == 'wrong-subset':
            other = collector.decode((folder / (reviewers[1] + '.json')).read_bytes())
            rows[0]['review_id'] = other[0]['review_id']
        else:
            rows.pop()
        path.write_bytes(collector.encode(rows))
        pins[reviewer] = collector.sha(path.read_bytes())
    elif bad == 'changed-plan':
        plan['execution_authorized'] = 0
    elif bad == 'wrong-plan-pin':
        plan_pin = '0'*64
    else:
        pins.pop(reviewer)
    with pytest.raises((ValueError, OSError)):
        parts.merge(*prepared, plan, plan_pin, folder, pins, confirmed=True)


def test_cli_template_freeze_export_and_merge(prepared, tmp_path, capsys):
    root, pin, packet, key, key_pin, saved, saved_pin = prepared
    packet_file, key_file, session_file = [tmp_path / (x + '.json') for x in ('packet', 'key', 'session')]
    for path, obj in zip((packet_file, key_file, session_file), (packet, key, saved)):
        collector.save(path, collector.encode(obj))
    common = ['--workspace', str(root), '--workspace-sha256', pin, '--packet', str(packet_file),
              '--key', str(key_file), '--key-sha256', key_pin, '--session', str(session_file),
              '--session-sha256', saved_pin, '--confirm-local']
    template_file = tmp_path / 'template.json'
    assert parts.main(['template', *common, '--output', str(template_file)]) == 0
    assert capsys.readouterr().out.strip() == ab.digest(ws.load_json(template_file))
    spec_file, plan_file = tmp_path / 'spec.json', tmp_path / 'plan.json'
    collector.save(spec_file, collector.encode(spec(prepared)))
    assert parts.main(['freeze', *common, '--specification', str(spec_file), '--output', str(plan_file)]) == 0
    plan_pin = capsys.readouterr().out.strip()
    plan = ws.load_json(plan_file)
    assert plan['partition_sha256'] == plan_pin
    tail = ['--partition', str(plan_file), '--partition-sha256', plan_pin]
    package_dir, package_receipt = tmp_path / 'packages', tmp_path / 'packages.json'
    assert parts.main(['export-packages', *common, *tail, '--output', str(package_dir),
                       '--receipt', str(package_receipt)]) == 0
    assert capsys.readouterr().out.strip() == ws.load_json(package_receipt)['package_inventory_sha256']
    returns, pins_file = tmp_path / 'returns', tmp_path / 'pins.json'
    pins = submissions(prepared, plan, plan_pin, returns)
    collector.save(pins_file, collector.encode(pins))
    merged_file, merge_receipt = tmp_path / 'merged.json', tmp_path / 'merged-receipt.json'
    assert parts.main(['merge', *common, *tail, '--submissions', str(returns),
                       '--submission-pins', str(pins_file), '--output', str(merged_file),
                       '--receipt', str(merge_receipt)]) == 0
    assert capsys.readouterr().out.strip() == ab.digest(ws.load_json(merged_file))
    assert ws.load_json(merge_receipt)['merged_submission_sha256'] == ab.digest(ws.load_json(merged_file))
