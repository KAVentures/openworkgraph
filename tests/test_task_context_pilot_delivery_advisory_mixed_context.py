"""Verified mixed context bundles and continuation plans retain exact files."""
import json
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_evidence_projection as evidence
from evals import task_context_pilot_delivery_advisory_item_compact_projection as compact
from evals import task_context_pilot_delivery_advisory_item_projection as items
from evals import task_context_pilot_delivery_advisory_mixed_context as context
from evals import task_context_pilot_delivery_advisory_mixed_context_projection as mixed
from test_task_context_pilot_delivery_advisory_evidence_query import verified
from test_task_context_pilot_delivery_advisory_status_continuity import snapshots
from test_task_context_pilot_delivery_advisory_workbench_status import declared, rounds
from test_task_context_pilot_delivery_advisory_workbench import kit
from test_task_context_pilot_delivery_advisory_batch import exported
from test_task_context_pilot_delivery_advisory_packet_plan import original, plan
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def planned_mixed(verified, tmp_path):
    args, rows = verified
    value = mixed.plan([
        mixed.entry(evidence.query('packet', max_rows=1)),
        mixed.entry(items.query('original_item', max_rows=1)),
        mixed.entry(compact.query(items.query('snapshot_item', max_rows=1))),
    ], max_pages=3)
    path = tmp_path / 'mixed-plan.json'
    raw = evidence.canonical(value)
    collector.save(path, raw)
    return (*args, path, collector.sha(raw)), rows, value


def test_mixed_bundle_round_trip(planned_mixed, tmp_path):
    args, rows, value = planned_mixed
    receipt = context.preview(*args, confirmed=True)
    assert receipt['page_count'] == 3
    assert [row['unit_kind'] for row in receipt['queries']] == ['row', 'item_row', 'item_group']
    assert [row['matching_rows'] for row in receipt['queries']] == [4, 3, 6]
    assert not receipt['all_query_populations_included']
    target = tmp_path / 'mixed-context'
    assert context.export(*args, target, receipt[mixed.PIN], confirmed=True) == receipt
    assert context.verify(*args, target, receipt[mixed.PIN], confirmed=True) == receipt
    assert json.loads((target / mixed.RECEIPT).read_bytes()) == receipt
    for path in target.iterdir():
        raw = path.read_bytes()
        assert str(tmp_path).encode() not in raw
        assert b'member-a' not in raw and b'untrusted_advice' not in raw


def test_verified_continuation_reuses_exact_cursors(planned_mixed, tmp_path):
    args, rows, value = planned_mixed
    receipt = context.preview(*args, confirmed=True)
    target = tmp_path / 'mixed-context'
    context.export(*args, target, receipt[mixed.PIN], confirmed=True)
    prior = {path.name: path.read_bytes() for path in target.iterdir()}
    params = (args, target, receipt[mixed.PIN], 48, 131072)
    result = context.preview_resume(*params, confirmed=True)
    resumed = tmp_path / 'mixed-resume.json'
    assert context.export_resume(*params, resumed, result[context.RESUME_PIN],
                                 confirmed=True) == result
    assert context.verify_resume(*params, resumed, result[context.RESUME_PIN],
                                 confirmed=True) == result
    next_receipt = context.preview(*args[:-2], resumed, result['resumed_plan_bytes_sha256'],
                                   confirmed=True)
    assert next_receipt['all_queries_complete_from_declared_start']
    for left, right in zip(receipt['queries'], next_receipt['queries']):
        assert right['units_before_start'] == left['emitted_units']
        assert right['rows_before_start'] == left['emitted_rows']
        assert right['emitted_rows'] + left['emitted_rows'] == left['matching_rows']
    assert {path.name: path.read_bytes() for path in target.iterdir()} == prior


@pytest.mark.parametrize('name', [mixed.RECEIPT, 'page-001.json', 'page-003.json'])
def test_tamper_refused_for_verify_and_resume(planned_mixed, tmp_path, name):
    args, rows, value = planned_mixed
    receipt = context.preview(*args, confirmed=True)
    target = tmp_path / 'mixed-context'
    context.export(*args, target, receipt[mixed.PIN], confirmed=True)
    path = target / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        context.verify(*args, target, receipt[mixed.PIN], confirmed=True)
    with pytest.raises(ValueError):
        context.preview_resume(args, target, receipt[mixed.PIN], 48, 131072, confirmed=True)


def test_plan_and_output_pin_protection(planned_mixed, tmp_path):
    args, rows, value = planned_mixed
    receipt = context.preview(*args, confirmed=True)
    for target in (args[-2], args[3] / 'nested', args[0][1] / 'nested', args[0][3] / 'nested'):
        with pytest.raises(ValueError):
            context.export(*args, target, receipt[mixed.PIN], confirmed=True)
    target = tmp_path / 'wrong-pin'
    with pytest.raises(ValueError):
        context.export(*args, target, '0' * 64, confirmed=True)
    assert not target.exists()
    args[-2].write_bytes(args[-2].read_bytes() + b' ')
    with pytest.raises(ValueError):
        context.preview(*args, confirmed=True)


def test_confirmation_required(planned_mixed):
    args, rows, value = planned_mixed
    with pytest.raises(ValueError):
        context.preview(*args)
