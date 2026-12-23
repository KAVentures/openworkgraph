"""Integration of cumulative context coverage and actual serialized file bytes."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_evidence_bundle as bundle
from evals import task_context_pilot_delivery_advisory_evidence_bundle_projection as packing
from evals import task_context_pilot_delivery_advisory_evidence_chain as audit
from evals import task_context_pilot_delivery_advisory_evidence_chain_projection as chain
from evals import task_context_pilot_delivery_advisory_evidence_projection as projection
from evals import task_context_pilot_delivery_advisory_evidence_resume as resume
from evals import task_context_pilot_delivery_advisory_workbench_status as status
from test_task_context_pilot_delivery_advisory_evidence_resume import resumable
from test_task_context_pilot_delivery_advisory_evidence_bundle import planned
from test_task_context_pilot_delivery_advisory_evidence_query import verified
from test_task_context_pilot_delivery_advisory_status_continuity import snapshots
from test_task_context_pilot_delivery_advisory_workbench_status import declared, rounds
from test_task_context_pilot_delivery_advisory_workbench import kit
from test_task_context_pilot_delivery_advisory_batch import exported
from test_task_context_pilot_delivery_advisory_packet_plan import original, plan
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def retained_chain(resumable, tmp_path):
    args, first, original = resumable
    common_args = args[:5]
    next_plan = tmp_path / 'resumed-context-plan.json'
    result = resume.preview(*args, confirmed=True)
    resume.export(*args, next_plan, result[resume.PIN], confirmed=True)
    next_pin = result['resumed_context_plan_bytes_sha256']
    next_args = (*common_args, next_plan, next_pin)
    second = bundle.preview(*next_args, confirmed=True)
    next_bundle = tmp_path / 'resumed-context-bundle'
    bundle.export(*next_args, next_bundle, second[packing.PIN], confirmed=True)
    rows = [audit.entry(args[5], args[6], args[7], args[8]),
            audit.entry(next_plan, next_pin, next_bundle, second[packing.PIN])]
    return common_args, rows


@pytest.fixture
def indexed_chain(retained_chain, tmp_path):
    args, rows = retained_chain
    path = tmp_path / 'chain-index.json'
    digest = audit.preview_index(*args, rows, confirmed=True)
    assert audit.export_index(*args, rows, path, digest, confirmed=True) == digest
    return (*args, path, digest), rows


def test_complete_chain_reconciles_real_retained_page_files(indexed_chain, tmp_path):
    args, rows = indexed_chain
    report = audit.preview(*args, confirmed=True)
    assert report['stage_count'] == 2
    assert report['original_query_count'] == 3
    assert report['all_query_populations_included']
    assert report['all_queries_complete_from_original_starts']
    assert [row['returned_rows'] for row in report['queries']] == [4, 2, 1]
    assert report['page_count'] == 7
    actual = sum(p.stat().st_size for row in rows for p in Path(row['bundle']).iterdir())
    assert report['serialization_measurement']['emitted_total_context_bytes'] == actual
    index_value = json.loads(args[1].read_bytes())
    original_bytes = sum((Path(row['bundle']) / status.FILES[0]).stat().st_size
                         for row in index_value['snapshots'])
    assert report['serialization_measurement']['verified_source_status_report_bytes'] == original_bytes
    assert not report['serialization_measurement']['token_usage_measured']
    assert not report['serialization_measurement']['semantic_equivalence_established']
    assert not report['prior_context_consumption_verified']
    assert not report['execution_authorized']
    assert not report['external_distribution_authorized']
    target = tmp_path / 'chain-report.json'
    assert audit.export(*args, target, report[chain.PIN], confirmed=True) == report
    assert audit.verify(*args, target, report[chain.PIN], confirmed=True) == report
    raw = target.read_bytes()
    assert raw == projection.canonical(report)
    assert str(tmp_path).encode() not in raw
    assert b'member-a' not in raw
    assert b'first-local' not in raw


def test_partial_chain_with_one_stage_is_not_complete(retained_chain, tmp_path):
    args, rows = retained_chain
    path = tmp_path / 'partial-index.json'
    digest = audit.preview_index(*args, rows[:1], confirmed=True)
    audit.export_index(*args, rows[:1], path, digest, confirmed=True)
    report = audit.preview(*args, path, digest, confirmed=True)
    assert not report['all_query_populations_included']
    assert [row['remaining_matching_rows'] for row in report['queries']] == [3, 1, 0]


@pytest.mark.parametrize('fault', ['empty', 'reverse', 'repeat', 'plan_pin',
                                  'bundle_pin', 'relative_path', 'alias', 'extra'])
def test_bad_chain_declaration(retained_chain, fault):
    args, rows = retained_chain
    rows = deepcopy(rows)
    if fault == 'empty':
        rows = []
    elif fault == 'reverse':
        rows.reverse()
    elif fault == 'repeat':
        rows.append(rows[0])
    elif fault == 'plan_pin':
        rows[-1]['plan_sha256'] = '0' * 64
    elif fault == 'bundle_pin':
        rows[-1]['bundle_sha256'] = '0' * 64
    elif fault == 'relative_path':
        rows[-1]['plan'] = 'relative'
    elif fault == 'alias':
        rows[-1]['plan'] = rows[0]['bundle']
    else:
        rows[0]['approved'] = True
    with pytest.raises(ValueError):
        audit.preview_index(*args, rows, confirmed=True)


@pytest.mark.parametrize('fault', ['changed_bytes', 'wrong_source', 'unknown_field', 'noncanonical'])
def test_chain_index_tamper(indexed_chain, fault):
    args, rows = indexed_chain
    path = args[-2]
    value = json.loads(path.read_bytes())
    if fault == 'changed_bytes':
        path.write_bytes(path.read_bytes() + b' ')
    elif fault == 'noncanonical':
        raw = path.read_bytes() + b' '
        path.write_bytes(raw)
        args = (*args[:-1], collector.sha(raw))
    else:
        if fault == 'wrong_source':
            value['timeline_bundle_sha256'] = '0' * 64
        else:
            value['approved'] = True
        raw = projection.canonical(value)
        path.write_bytes(raw)
        args = (*args[:-1], collector.sha(raw))
    with pytest.raises(ValueError):
        audit.preview(*args, confirmed=True)


@pytest.mark.parametrize('name', [packing.RECEIPT, 'page-001.json'])
def test_underlying_context_stage_tamper(indexed_chain, name):
    args, rows = indexed_chain
    path = Path(rows[-1]['bundle']) / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        audit.preview(*args, confirmed=True)


def test_stage_plan_tamper(indexed_chain):
    args, rows = indexed_chain
    path = Path(rows[-1]['plan'])
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        audit.preview(*args, confirmed=True)


def test_private_report_output_protection(indexed_chain, tmp_path):
    args, rows = indexed_chain
    common = args[0]
    report = audit.preview(*args, confirmed=True)
    for target in (args[-2], Path(rows[0]['bundle']) / 'nested.json',
                   Path(rows[1]['plan']), args[3] / 'nested.json',
                   common[1] / 'nested.json', common[3] / 'nested.json'):
        with pytest.raises(ValueError):
            audit.export(*args, target, report[chain.PIN], confirmed=True)
    target = tmp_path / 'wrong-report.json'
    with pytest.raises(ValueError):
        audit.export(*args, target, '0' * 64, confirmed=True)
    assert not target.exists()


def test_saved_report_tamper(indexed_chain, tmp_path):
    args, rows = indexed_chain
    report = audit.preview(*args, confirmed=True)
    target = tmp_path / 'chain-report.json'
    audit.export(*args, target, report[chain.PIN], confirmed=True)
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        audit.verify(*args, target, report[chain.PIN], confirmed=True)


def test_confirmation_required(retained_chain, indexed_chain):
    args, rows = retained_chain
    with pytest.raises(ValueError):
        audit.preview_index(*args, rows)
    args, rows = indexed_chain
    with pytest.raises(ValueError):
        audit.preview(*args)


def test_cli_round_trip(retained_chain, tmp_path, capsys):
    args, rows = retained_chain
    common, index, index_pin, source_bundle, source_pin = args
    plan_args, batch, batch_pin, desk, desk_pin = common
    descriptors, pins, source, source_digest, plan, plan_pin = plan_args
    flags = ['--source', str(source), '--source-sha256', source_digest,
             '--plan', str(plan), '--plan-sha256', plan_pin,
             '--batch', str(batch), '--batch-sha256', batch_pin,
             '--workbench', str(desk), '--workbench-sha256', desk_pin,
             '--timeline-index', str(index), '--timeline-index-sha256', index_pin,
             '--timeline-bundle', str(source_bundle), '--timeline-bundle-sha256', source_pin,
             '--confirm-local']
    for descriptor, digest in zip(descriptors, pins):
        flags.extend(['--descriptor', str(descriptor), '--descriptor-sha256', digest])
    stage_flags = []
    for row in rows:
        stage_flags.extend(['--stage', *(row[key] for key in audit.ENTRY_KEYS)])
    assert audit.main(['preview-index', *flags, *stage_flags]) == 0
    index_digest = capsys.readouterr().out.strip()
    chain_index = tmp_path / 'cli-chain-index.json'
    assert audit.main(['export-index', *flags, *stage_flags, '--output', str(chain_index),
                       '--index-sha256', index_digest]) == 0
    assert capsys.readouterr().out.strip() == index_digest
    index_flags = ['--chain-index', str(chain_index), '--chain-index-sha256', index_digest]
    assert audit.main(['preview', *flags, *index_flags]) == 0
    report_pin = capsys.readouterr().out.strip()
    assert audit.main(['preview', *flags, *index_flags, '--show-private-json']) == 0
    assert json.loads(capsys.readouterr().out)[chain.PIN] == report_pin
    target = tmp_path / 'cli-chain-report.json'
    extra = ['--output', str(target), '--report-sha256', report_pin]
    assert audit.main(['export', *flags, *index_flags, *extra]) == 0
    assert capsys.readouterr().out.strip() == report_pin
    assert audit.main(['verify', *flags, *index_flags, *extra]) == 0
    assert capsys.readouterr().out.strip() == report_pin
