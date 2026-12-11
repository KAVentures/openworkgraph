"""Prepared packet batches retain exact local custody and initial progress."""
import os
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_batch as prepared
from evals import task_context_pilot_delivery_advisory_packet_plan as planner
from evals import task_context_pilot_delivery_advisory_portfolio as portfolio
from evals import task_context_pilot_delivery_continuity_advisory as advisory
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_packet_plan import original, plan
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def exported(plan, tmp_path):
    common, value = plan
    target = tmp_path / 'prepared-batch'
    receipt = prepared.preview(*common, target, confirmed=True)
    prepared.export(*common, target, receipt[prepared.PIN], confirmed=True)
    return common, value, target, receipt


def test_batch_exact_round_trip(exported):
    common, plan, target, receipt = exported
    assert prepared.verify(*common, target, receipt[prepared.PIN], confirmed=True) == receipt
    assert receipt['packet_count'] == plan['packet_count'] == 2
    assert receipt['total_minimized_packet_bytes'] == plan['total_minimized_packet_bytes']
    assert set(p.name for p in target.iterdir()) == {prepared.INDEX, prepared.RECEIPT, prepared.PACKETS}
    index = ws.load_json(target / prepared.INDEX)
    assert collector.sha((target / prepared.INDEX).read_bytes()) == receipt['portfolio_index_bytes_sha256']
    assert all(r['state'] == 'exported' for r in index['packets'])
    for row, header in zip(index['packets'], receipt['packets']):
        path = target / header['relative_directory']
        assert row['packet_dir'] == str(path.resolve())
        assert planner.verify_packet(*common, row['packet_number'], path, confirmed=True)[advisory.PIN] == header['custody_sha256']
        assert len((path / advisory.FILES[0]).read_bytes()) == header['packet_bytes']
        assert header['files'] == {n: collector.sha((path / n).read_bytes()) for n in advisory.FILES}
        assert not ws.load_json(path / advisory.FILES[1])['external_distribution_authorized']
    assert not receipt['provider_delivery_verified'] and not receipt['execution_authorized']


def test_batch_index_works_directly_in_portfolio(exported, tmp_path):
    common, _, target, receipt = exported
    args = (*common, target / prepared.INDEX, receipt['portfolio_index_bytes_sha256'])
    digest = portfolio.preview(*args, confirmed=True)[portfolio.PIN]
    destination = tmp_path / 'portfolio'
    portfolio.export(*args, destination, digest, confirmed=True)
    report = ws.load_json(destination / portfolio.FILES[0])
    assert report['action_state_counts']['packet_exported'] == 3
    assert report['packet_state_counts']['exported'] == 2
    assert not report['resolved_original_action_count']


def test_exclusive_target_and_private_permissions(exported):
    common, _, target, receipt = exported
    with pytest.raises(ValueError):
        prepared.export(*common, target, receipt[prepared.PIN], confirmed=True)
    if os.name == 'posix':
        assert target.stat().st_mode & 0o077 == 0
        for path in target.rglob('*'):
            assert path.stat().st_mode & 0o077 == 0


@pytest.mark.parametrize('which', ['index', 'receipt', 'packet', 'custody', 'extra_root',
                                  'extra_packet', 'missing_packet', 'symlink_packet'])
def test_tampering_refused(exported, tmp_path, which):
    common, _, target, receipt = exported
    packet = target / receipt['packets'][0]['relative_directory']
    if which == 'index':
        path = target / prepared.INDEX
    elif which == 'receipt':
        path = target / prepared.RECEIPT
    elif which == 'packet':
        path = packet / advisory.FILES[0]
    elif which == 'custody':
        path = packet / advisory.FILES[1]
    elif which == 'extra_root':
        collector.save(target / 'unexpected', b'extra')
        path = None
    elif which == 'extra_packet':
        collector.save(packet / 'unexpected', b'extra')
        path = None
    elif which == 'missing_packet':
        (packet / advisory.FILES[0]).unlink()
        path = None
    else:
        source = packet / advisory.FILES[0]
        copied = tmp_path / 'copied-packet.json'
        collector.save(copied, source.read_bytes())
        source.unlink()
        source.symlink_to(copied)
        path = None
    if path:
        path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises((ValueError, OSError)):
        prepared.verify(*common, target, receipt[prepared.PIN], confirmed=True)


def test_wrong_preview_leaves_no_directory(plan, tmp_path):
    common, _ = plan
    target = tmp_path / 'wrong'
    with pytest.raises(ValueError):
        prepared.export(*common, target, '0'*64, confirmed=True)
    assert not target.exists()
    with pytest.raises(ValueError):
        prepared.preview(*common, target)
    with pytest.raises(ValueError):
        prepared.preview(*common, common[2] / 'nested', confirmed=True)


def test_preview_is_bound_to_absolute_destination(plan, tmp_path):
    common, _ = plan
    a, b = tmp_path / 'a', tmp_path / 'b'
    first = prepared.preview(*common, a, confirmed=True)
    second = prepared.preview(*common, b, confirmed=True)
    assert first[prepared.PIN] != second[prepared.PIN]
    assert first['packets'] == second['packets']
    assert not a.exists() and not b.exists()
    with pytest.raises(ValueError):
        prepared.export(*common, b, first[prepared.PIN], confirmed=True)


def test_symlink_target_refused(plan, tmp_path):
    common, _ = plan
    path = tmp_path / 'symlink'
    path.symlink_to(tmp_path / 'nonexistent', target_is_directory=True)
    with pytest.raises(ValueError):
        prepared.preview(*common, path, confirmed=True)


def test_failed_export_never_writes_complete_receipt(plan, tmp_path, monkeypatch):
    common, _ = plan
    target = tmp_path / 'partial'
    digest = prepared.preview(*common, target, confirmed=True)[prepared.PIN]
    real_save = collector.save
    def fail(path, raw):
        if Path(path).name == advisory.FILES[1]:
            raise OSError('synthetic disk failure')
        return real_save(path, raw)
    monkeypatch.setattr(collector, 'save', fail)
    with pytest.raises(OSError):
        prepared.export(*common, target, digest, confirmed=True)
    assert target.exists() and not (target / prepared.RECEIPT).exists()
    with pytest.raises((ValueError, OSError)):
        prepared.verify(*common, target, digest, confirmed=True)


def test_source_tamper_after_export_refused(exported):
    common, _, target, receipt = exported
    path = common[2] / 'continuity.json'
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        prepared.verify(*common, target, receipt[prepared.PIN], confirmed=True)


def test_cli_round_trip(plan, tmp_path, capsys):
    common, _ = plan
    paths, pins, source, source_pin, plan_path, plan_pin = common
    target = tmp_path / 'prepared'
    flags = ['--source', str(source), '--source-sha256', source_pin,
             '--plan', str(plan_path), '--plan-sha256', plan_pin,
             '--bundle', str(target), '--confirm-local']
    for path, digest in zip(paths, pins):
        flags.extend(['--descriptor', str(path), '--descriptor-sha256', digest])
    assert prepared.main(['preview', *flags]) == 0
    digest = capsys.readouterr().out.strip()
    flags.extend(['--bundle-sha256', digest])
    assert prepared.main(['export', *flags]) == 0
    assert prepared.main(['verify', *flags]) == 0
