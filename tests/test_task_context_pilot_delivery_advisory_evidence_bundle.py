"""Integration checks for bounded private multi-query context artifacts."""
import json
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_evidence_bundle as bundle
from evals import task_context_pilot_delivery_advisory_evidence_bundle_projection as packing
from evals import task_context_pilot_delivery_advisory_evidence_projection as projection
from evals import task_context_pilot_delivery_advisory_status_timeline as timeline
from test_task_context_pilot_delivery_advisory_evidence_query import verified
from test_task_context_pilot_delivery_advisory_status_continuity import snapshots
from test_task_context_pilot_delivery_advisory_workbench_status import declared, rounds
from test_task_context_pilot_delivery_advisory_workbench import kit
from test_task_context_pilot_delivery_advisory_batch import exported
from test_task_context_pilot_delivery_advisory_packet_plan import original, plan
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def planned(verified, tmp_path):
    args, rows = verified
    value = packing.plan([
        packing.entry(projection.query('packet', max_rows=1)),
        packing.entry(projection.query('round', max_rows=1)),
        packing.entry(projection.query('transition', change='changed')),
    ], max_pages=3)
    path = tmp_path / 'context-plan.json'
    raw = projection.canonical(value)
    collector.save(path, raw)
    return (*args, path, collector.sha(raw)), rows, value


def test_context_bundle_round_trip(planned, tmp_path):
    args, rows, value = planned
    receipt = bundle.preview(*args, confirmed=True)
    assert receipt['page_count'] == 3
    assert [row['query_number'] for row in receipt['pages']] == [1, 2, 3]
    assert [row['matching_rows'] for row in receipt['queries']] == [4, 2, 1]
    assert [row['returned_rows'] for row in receipt['queries']] == [1, 1, 1]
    assert not receipt['all_query_populations_included']
    assert not receipt['provider_delivery_verified']
    assert not receipt['execution_authorized']
    target = tmp_path / 'context'
    assert bundle.export(*args, target, receipt[packing.PIN], confirmed=True) == receipt
    assert bundle.verify(*args, target, receipt[packing.PIN], confirmed=True) == receipt
    assert json.loads((target / packing.RECEIPT).read_bytes()) == receipt
    assert sum(p.stat().st_size for p in target.iterdir()) <= value['max_total_bytes']
    for path in target.iterdir():
        raw = path.read_bytes()
        assert str(tmp_path).encode() not in raw
        assert b'member-a' not in raw
        assert b'first-local' not in raw


@pytest.mark.parametrize('fault', ['wrong_pin', 'changed_bytes', 'noncanonical', 'unknown_field'])
def test_plan_tamper(planned, fault):
    args, rows, value = planned
    path = args[-2]
    if fault == 'wrong_pin':
        args = (*args[:-1], '0' * 64)
    elif fault == 'changed_bytes':
        path.write_bytes(path.read_bytes() + b' ')
    elif fault == 'noncanonical':
        raw = path.read_bytes() + b' '
        path.write_bytes(raw)
        args = (*args[:-1], collector.sha(raw))
    else:
        value['approved'] = True
        raw = projection.canonical(value)
        path.write_bytes(raw)
        args = (*args[:-1], collector.sha(raw))
    with pytest.raises(ValueError):
        bundle.preview(*args, confirmed=True)


@pytest.mark.parametrize('name', [packing.RECEIPT, 'page-001.json', 'page-003.json'])
def test_saved_context_tamper(planned, tmp_path, name):
    args, rows, value = planned
    receipt = bundle.preview(*args, confirmed=True)
    target = tmp_path / 'context'
    bundle.export(*args, target, receipt[packing.PIN], confirmed=True)
    path = target / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        bundle.verify(*args, target, receipt[packing.PIN], confirmed=True)


def test_extra_file_rejected(planned, tmp_path):
    args, rows, value = planned
    receipt = bundle.preview(*args, confirmed=True)
    target = tmp_path / 'context'
    bundle.export(*args, target, receipt[packing.PIN], confirmed=True)
    collector.save(target / 'unexpected.json', b'{}')
    with pytest.raises(ValueError):
        bundle.verify(*args, target, receipt[packing.PIN], confirmed=True)


def test_source_and_output_protection(planned, tmp_path):
    args, rows, value = planned
    common = args[0]
    receipt = bundle.preview(*args, confirmed=True)
    for target in (common[1] / 'context', common[3] / 'context',
                   args[3] / 'context', Path(rows[0]['bundle']) / 'context',
                   args[-2]):
        with pytest.raises(ValueError):
            bundle.export(*args, target, receipt[packing.PIN], confirmed=True)
    wrong = tmp_path / 'wrong'
    with pytest.raises(ValueError):
        bundle.export(*args, wrong, '0' * 64, confirmed=True)
    assert not wrong.exists()


def test_original_timeline_tamper(planned):
    args, rows, value = planned
    path = args[3] / timeline.FILES[0]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        bundle.preview(*args, confirmed=True)


def test_confirmation_required(planned):
    args, rows, value = planned
    with pytest.raises(ValueError):
        bundle.preview(*args)


def test_cli_round_trip(planned, tmp_path, capsys):
    args, rows, value = planned
    common, index, index_pin, source_bundle, source_pin, context, context_pin = args
    plan_args, batch, batch_pin, desk, desk_pin = common
    descriptors, pins, source, source_digest, plan, plan_pin = plan_args
    flags = ['--source', str(source), '--source-sha256', source_digest,
             '--plan', str(plan), '--plan-sha256', plan_pin,
             '--batch', str(batch), '--batch-sha256', batch_pin,
             '--workbench', str(desk), '--workbench-sha256', desk_pin,
             '--timeline-index', str(index), '--timeline-index-sha256', index_pin,
             '--timeline-bundle', str(source_bundle), '--timeline-bundle-sha256', source_pin,
             '--context-plan', str(context), '--context-plan-sha256', context_pin,
             '--confirm-local']
    for descriptor, digest in zip(descriptors, pins):
        flags.extend(['--descriptor', str(descriptor), '--descriptor-sha256', digest])
    assert bundle.main(['preview', *flags]) == 0
    pin = capsys.readouterr().out.strip()
    assert bundle.main(['preview', *flags, '--show-private-json']) == 0
    receipt = json.loads(capsys.readouterr().out)
    assert receipt[packing.PIN] == pin
    target = tmp_path / 'cli-context'
    extra = ['--output', str(target), '--bundle-sha256', pin]
    assert bundle.main(['export', *flags, *extra]) == 0
    assert capsys.readouterr().out.strip() == pin
    assert bundle.main(['verify', *flags, *extra]) == 0
    assert capsys.readouterr().out.strip() == pin
