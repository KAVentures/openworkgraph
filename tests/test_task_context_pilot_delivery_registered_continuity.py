"""Registered continuity checks original bundle bytes, not just descriptors."""
import copy
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_review_continuity as continuity
from evals import task_context_pilot_delivery_review_registration as registration
from evals import task_context_pilot_delivery_registered_continuity as registered
from evals import task_context_pilot_delivery_review_worklist as worklist
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_review_continuity import action, synthetic, digest
from test_task_context_pilot_delivery_review_registration import descriptor, rehash


@pytest.fixture
def registered_pair(tmp_path, monkeypatch):
    pairs = [synthetic('first', '2026-01-03', [action('failure'), action('same')]),
             synthetic('second', '2026-01-04', [action('same'), action('new')])]
    paths, pins, reports, rows = [], [], {}, []
    for snapshot, report in pairs:
        report['due_state_counts'] = {'not_declared': len(report['actions'])}
        report['next_review_action_counts'] = {'assign_owner_reviewer_and_due_date': len(report['actions'])}
        for row in report['actions']:
            row['due_state'] = 'not_declared'
        report = digest(report, 'delivery_review_worklist_sha256')
        snapshot['worklist_pin'] = report['delivery_review_worklist_sha256']
        sid = snapshot['snapshot_id']
        value = descriptor(tmp_path, sid, snapshot['as_of'])
        value['snapshot'].update(
            delivery_plan_sha256=snapshot['args'][5],
            delivery_review_sha256=snapshot['args'][10],
            queue_sha256=snapshot['queue_pin'],
            feedback_basis_sha256=snapshot['basis_pin'],
            worklist_sha256=snapshot['worklist_pin'])
        bundle = Path(value['worklist_bundle_dir'])
        bundle.mkdir(parents=True, mode=0o700)
        computed = worklist._values(report)
        for name, raw in zip(worklist.FILES, computed[:3]):
            collector.save(bundle / name, raw)
        value['worklist_bundle_sha256'] = computed[-1]['delivery_review_worklist_bundle_sha256']
        value = rehash(value)
        path = tmp_path / (sid + '.json')
        collector.save(path, ws.json_bytes(value))
        paths.append(path)
        pins.append(value['descriptor_sha256'])
        reports[snapshot['queue_pin']] = report
        rows.append(snapshot)
    # Substitute only original workspace loading and source review. The actual
    # registration, original bundle bytes, projection and export are exercised.
    def load(index, *, protected=()):
        assert [r['snapshot_id'] for r in index['snapshots']] == [
            row['snapshot_id'] for row in rows]
        return rows, list(protected)
    monkeypatch.setattr(continuity, '_load_index_value', load)
    monkeypatch.setattr(continuity, '_statuses', lambda snapshots: ['fixed'])
    monkeypatch.setattr(continuity, '_protected', lambda snapshots: [])
    monkeypatch.setattr(worklist, '_protected', lambda *args: [])
    monkeypatch.setattr(worklist, 'review',
                        lambda *args, queue_pin, **kwargs: copy.deepcopy(reports[queue_pin]))
    return paths, pins


def test_preview_export_verify_and_original_failure_retained(registered_pair, tmp_path, capsys):
    paths, pins = registered_pair
    flags = ['--confirm-local']
    for path, pin in zip(paths, pins):
        flags += ['--descriptor', str(path), '--descriptor-sha256', pin]
    assert registered.main(['preview', *flags]) == 0
    pin = capsys.readouterr().out.strip()
    target = tmp_path / 'result'
    assert registered.main(['export', *flags, '--bundle', str(target), '--bundle-sha256', pin]) == 0
    assert capsys.readouterr().out.strip() == pin
    assert registered.main(['verify', *flags, '--bundle', str(target), '--bundle-sha256', pin]) == 0
    receipt = ws.load_json(target / registered.FILES[-1])
    report = ws.load_json(target / 'continuity.json')
    assert receipt[registered.PIN] == pin
    assert receipt['descriptor_sha256s'] == pins
    assert len(receipt['original_worklist_bundle_sha256s']) == 2
    assert report['retained_original_failure_count'] == 1
    assert report['earlier_only_actions_with_retained_failure_or_adverse'] == 1
    assert not receipt['execution_authorized'] and not report['execution_authorized']
    assert set(p.name for p in target.iterdir()) == set(registered.FILES)


@pytest.mark.parametrize('name', worklist.FILES)
def test_original_bundle_tampering_refused(registered_pair, name):
    paths, pins = registered_pair
    value = registration.read_descriptor(paths[0], pins[0])
    path = Path(value['worklist_bundle_dir']) / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        registered.preview(paths, pins, confirmed=True)


def test_wrong_preview_and_overlap_do_not_write(registered_pair, tmp_path):
    paths, pins = registered_pair
    target = tmp_path / 'new'
    with pytest.raises(ValueError):
        registered.export(paths, pins, target, '0'*64, confirmed=True)
    assert not target.exists()
    value = registration.read_descriptor(paths[0], pins[0])
    protected = Path(value['worklist_bundle_dir']) / 'child'
    pin = registered.preview(paths, pins, confirmed=True)[registered.PIN]
    with pytest.raises(ValueError):
        registered.export(paths, pins, protected, pin, confirmed=True)
    assert not protected.exists()
    with pytest.raises(ValueError):
        registered.preview(paths, pins)


@pytest.mark.parametrize('name', registered.FILES)
def test_saved_bundle_tampering_refused(registered_pair, tmp_path, name):
    paths, pins = registered_pair
    target = tmp_path / 'result'
    pin = registered.preview(paths, pins, confirmed=True)[registered.PIN]
    registered.export(paths, pins, target, pin, confirmed=True)
    path = target / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        registered.verify(paths, pins, target, pin, confirmed=True)


def test_original_review_mismatch_refused(registered_pair, monkeypatch):
    paths, pins = registered_pair
    original = worklist.review
    def changed(*args, **kwargs):
        report = original(*args, **kwargs)
        report['delivery_review_worklist_sha256'] = '0'*64
        return report
    monkeypatch.setattr(worklist, 'review', changed)
    with pytest.raises(ValueError):
        registered.preview(paths, pins, confirmed=True)
