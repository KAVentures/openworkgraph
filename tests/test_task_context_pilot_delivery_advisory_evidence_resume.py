"""Verified continuation plans retain exact query offsets and previous custody."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_evidence_bundle as bundle
from evals import task_context_pilot_delivery_advisory_evidence_bundle_projection as packing
from evals import task_context_pilot_delivery_advisory_evidence_projection as projection
from evals import task_context_pilot_delivery_advisory_evidence_resume as resume
from test_task_context_pilot_delivery_advisory_evidence_bundle import planned
from test_task_context_pilot_delivery_advisory_evidence_query import verified
from test_task_context_pilot_delivery_advisory_status_continuity import snapshots
from test_task_context_pilot_delivery_advisory_workbench_status import declared, rounds
from test_task_context_pilot_delivery_advisory_workbench import kit
from test_task_context_pilot_delivery_advisory_batch import exported
from test_task_context_pilot_delivery_advisory_packet_plan import original, plan
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.fixture
def resumable(planned, tmp_path):
    args, rows, value = planned
    receipt = bundle.preview(*args, confirmed=True)
    previous = tmp_path / 'previous-context'
    bundle.export(*args, previous, receipt[packing.PIN], confirmed=True)
    return (*args, previous, receipt[packing.PIN], 12, 65536), receipt, value


def test_resume_creates_exact_consumable_plan(resumable, tmp_path):
    args, previous, original = resumable
    previous_path = args[-4]
    saved = {path.name: path.read_bytes() for path in previous_path.iterdir()}
    result = resume.preview(*args, confirmed=True)
    assert result['original_query_count'] == 3
    assert result['resumed_query_count'] == 2
    assert result['completed_queries_not_repeated'] == 1
    assert [row['original_query_number'] for row in result['query_mapping']] == [1, 2]
    assert [row['previous_returned_rows'] for row in result['query_mapping']] == [1, 1]
    assert [row['remaining_matching_rows'] for row in result['query_mapping']] == [3, 1]
    assert not result['prior_context_consumption_verified']
    assert not result['historical_completeness_verified']
    assert not result['execution_authorized']
    assert result['resolved_original_action_count'] == 0
    target = tmp_path / 'resumed-plan.json'
    assert resume.export(*args, target, result[resume.PIN], confirmed=True) == result
    assert resume.verify(*args, target, result[resume.PIN], confirmed=True) == result
    value = json.loads(target.read_bytes())
    assert len(value['queries']) == 2
    assert value['queries'][0]['start_cursor']['offset'] == 1
    assert value['queries'][1]['start_cursor']['offset'] == 1
    for path in previous_path.iterdir():
        assert path.read_bytes() == saved[path.name]
    new_args = (*args[:5], target, result['resumed_context_plan_bytes_sha256'])
    continued = bundle.preview(*new_args, confirmed=True)
    assert [row['returned_rows'] for row in continued['queries']] == [3, 1]
    assert all(row['disposition'] == 'complete_from_declared_cursor'
               for row in continued['queries'])
    assert not continued['all_query_populations_included']
    assert continued['all_queries_complete_from_declared_start']


def test_unemitted_query_repeats_same_start(resumable):
    args, receipt, value = resumable
    # A pure derivation check for an explicitly unemitted second query.
    coverage = receipt['queries'][1]
    coverage.update(disposition='not_emitted', returned_rows=0, page_count=0,
                    remaining_matching_rows=2, resume_cursor=None, page_files=[])
    new_value, mapping = resume._derive(value, receipt, 12, 65536)
    assert new_value['queries'][1]['start_cursor'] is None
    assert mapping[1]['previous_disposition'] == 'not_emitted'


def test_complete_plan_refuses_unnecessary_resume(resumable):
    args, receipt, value = resumable
    for row in receipt['queries']:
        row.update(disposition='complete_matching_population', returned_rows=row['matching_rows'],
                   remaining_matching_rows=0, resume_cursor=None, page_count=1)
    with pytest.raises(ValueError, match='already complete'):
        resume._derive(value, receipt, 12, 65536)


@pytest.mark.parametrize('fault', [
    'wrong_plan', 'query_order', 'query_pin', 'start', 'gap', 'cursor',
    'negative_count', 'complete_with_remaining', 'unknown_disposition',
])
def test_bad_coverage_derivation(resumable, fault):
    args, receipt, value = resumable
    receipt = deepcopy(receipt)
    row = receipt['queries'][0]
    if fault == 'wrong_plan':
        receipt['plan_sha256'] = '0' * 64
    elif fault == 'query_order':
        receipt['queries'].reverse()
    elif fault == 'query_pin':
        row['query_sha256'] = '0' * 64
    elif fault == 'start':
        row['rows_before_start_not_included'] = 1
    elif fault == 'gap':
        row['remaining_matching_rows'] += 1
    elif fault == 'cursor':
        row['resume_cursor']['offset'] += 1
    elif fault == 'negative_count':
        row['returned_rows'] = -1
    elif fault == 'complete_with_remaining':
        row['disposition'] = 'complete_matching_population'
    else:
        row['disposition'] = 'automatic'
    with pytest.raises(ValueError):
        resume._derive(value, receipt, 12, 65536)


@pytest.mark.parametrize('name', [packing.RECEIPT, 'page-001.json'])
def test_tampered_prior_context_bundle_refused(resumable, name):
    args, receipt, value = resumable
    path = args[-4] / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        resume.preview(*args, confirmed=True)


def test_wrong_prior_bundle_pin(resumable):
    args, receipt, value = resumable
    bad = (*args[:-3], '0' * 64, *args[-2:])
    with pytest.raises(ValueError):
        resume.preview(*bad, confirmed=True)


def test_invalid_new_budget(resumable):
    args, receipt, value = resumable
    with pytest.raises(ValueError):
        resume.preview(*args[:-2], 0, 65536, confirmed=True)
    with pytest.raises(ValueError):
        resume.preview(*args[:-2], 12, 1, confirmed=True)


def test_resume_destination_protected(resumable, tmp_path):
    args, receipt, value = resumable
    result = resume.preview(*args, confirmed=True)
    common = args[0]
    for target in (args[5], args[-4] / 'nested.json',
                   args[3] / 'nested.json', common[1] / 'nested.json',
                   common[3] / 'nested.json'):
        with pytest.raises(ValueError):
            resume.export(*args, target, result[resume.PIN], confirmed=True)
    wrong = tmp_path / 'wrong-pin.json'
    with pytest.raises(ValueError):
        resume.export(*args, wrong, '0' * 64, confirmed=True)
    assert not wrong.exists()


def test_saved_resume_plan_tamper(resumable, tmp_path):
    args, receipt, value = resumable
    result = resume.preview(*args, confirmed=True)
    target = tmp_path / 'resume.json'
    resume.export(*args, target, result[resume.PIN], confirmed=True)
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        resume.verify(*args, target, result[resume.PIN], confirmed=True)


def test_confirmation_required(resumable):
    args, receipt, value = resumable
    with pytest.raises(ValueError):
        resume.preview(*args)


def test_cli_round_trip(resumable, tmp_path, capsys):
    args, receipt, value = resumable
    common, index, index_pin, source_bundle, source_pin, context, context_pin, previous, previous_pin, pages, maximum = args
    plan_args, batch, batch_pin, desk, desk_pin = common
    descriptors, pins, source, source_digest, plan, plan_pin = plan_args
    flags = ['--source', str(source), '--source-sha256', source_digest,
             '--plan', str(plan), '--plan-sha256', plan_pin,
             '--batch', str(batch), '--batch-sha256', batch_pin,
             '--workbench', str(desk), '--workbench-sha256', desk_pin,
             '--timeline-index', str(index), '--timeline-index-sha256', index_pin,
             '--timeline-bundle', str(source_bundle), '--timeline-bundle-sha256', source_pin,
             '--context-plan', str(context), '--context-plan-sha256', context_pin,
             '--context-bundle', str(previous), '--context-bundle-sha256', previous_pin,
             '--max-pages', str(pages), '--max-total-bytes', str(maximum), '--confirm-local']
    for descriptor, digest in zip(descriptors, pins):
        flags.extend(['--descriptor', str(descriptor), '--descriptor-sha256', digest])
    assert resume.main(['preview', *flags]) == 0
    expected = capsys.readouterr().out.strip()
    assert resume.main(['preview', *flags, '--show-private-json']) == 0
    result = json.loads(capsys.readouterr().out)
    assert result[resume.PIN] == expected
    target = tmp_path / 'cli-resume.json'
    extra = ['--output', str(target), '--resume-sha256', expected]
    assert resume.main(['export', *flags, *extra]) == 0
    digest = capsys.readouterr().out.strip()
    assert digest == result['resumed_context_plan_bytes_sha256']
    assert resume.main(['verify', *flags, *extra]) == 0
    assert capsys.readouterr().out.strip() == digest
