"""Exact source navigation does not turn categorical evidence into permissions."""
import json
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_evidence_locator as locator
from evals import task_context_pilot_delivery_advisory_evidence_projection as projection
from evals import task_context_pilot_delivery_advisory_evidence_query as evidence
from evals import task_context_pilot_delivery_advisory_workbench_status as status
from test_task_context_pilot_delivery_advisory_evidence_query import verified
from test_task_context_pilot_delivery_advisory_status_continuity import snapshots
from test_task_context_pilot_delivery_advisory_workbench_status import declared, rounds
from test_task_context_pilot_delivery_advisory_workbench import kit
from test_task_context_pilot_delivery_advisory_batch import exported
from test_task_context_pilot_delivery_advisory_packet_plan import original, plan
from test_task_context_pilot_delivery_registered_continuity import registered_pair


def select(args, query, row_number=1, cursor=None, **kwargs):
    page = evidence.read(*args, query, cursor, confirmed=True)
    result = locator.locate(*args, query, cursor, page[projection.PIN],
                            row_number, confirmed=True, **kwargs)
    assert result['page_sha256'] == page[projection.PIN]
    assert result['row_sha256'] == projection.digest(page['rows'][row_number - 1])
    assert not result['source_contents_exported']
    assert not result['external_distribution_authorized']
    assert not result['execution_authorized']
    assert not result['provider_delivery_verified']
    assert result['resolved_original_action_count'] == 0
    return page, result


def test_packet_source_references_omit_paths_by_default(verified, tmp_path):
    args, rows = verified
    page, result = select(args, projection.query('packet'))
    assert result['packet_number'] == 1
    assert result['snapshot_numbers'] == [1]
    assert result['round_number'] is None
    artifacts = {row['role']: row for row in result['source_artifacts']}
    assert set(artifacts) == {'original_packet', 'fixed_roster', 'status_bundle',
                              'status_report', 'status_index', 'portfolio_index'}
    assert artifacts['status_bundle']['sha256'] == rows[0]['bundle_sha256']
    assert artifacts['status_index']['sha256'] == rows[0]['status_index_sha256']
    assert artifacts['status_index']['digest_kind'] == 'exact_bytes'
    assert artifacts['status_report']['digest_kind'] == 'logical_artifact'
    assert not result['private_local_paths_included']
    assert all('private_local_path' not in row for row in result['source_artifacts'])
    assert str(tmp_path) not in json.dumps(result)


def test_explicit_private_paths_are_exact_and_pin_bound(verified):
    args, rows = verified
    query = projection.query('packet')
    _, hidden = select(args, query)
    _, shown = select(args, query, include_private_paths=True)
    assert shown['private_local_paths_included']
    assert hidden[locator.PIN] != shown[locator.PIN]
    refs = {row['role']: row for row in shown['source_artifacts']}
    assert refs['status_index']['private_local_path'] == rows[0]['status_index']
    assert refs['status_bundle']['private_local_path'] == rows[0]['bundle']
    assert refs['status_report']['private_local_path'] == str(
        Path(rows[0]['bundle']) / status.FILES[0])
    assert all(Path(row['private_local_path']).exists() for row in refs.values())
    assert all(row['sha256'] == refs[row['role']]['sha256']
               for row in hidden['source_artifacts'])


def test_round_navigation_uses_exact_ordinal_and_original_pin(verified):
    args, rows = verified
    page, result = select(args, projection.query('round'), row_number=2,
                          include_private_paths=True)
    assert result['snapshot_numbers'] == [2]
    assert result['round_number'] == 2
    assert result['packet_number'] == 1
    refs = {row['role']: row for row in result['source_artifacts']}
    assert refs['round_intake_bundle']['sha256'] == page['rows'][1]['intake_bundle_sha256']
    assert refs['round_declaration']['digest_kind'] == 'exact_bytes'
    assert Path(refs['round_declaration']['private_local_path']).is_file()
    assert Path(refs['round_intake_bundle']['private_local_path']).is_dir()


def test_transition_navigation_keeps_both_source_snapshots(verified):
    args, rows = verified
    page, result = select(args, projection.query('transition', change='changed'))
    assert result['snapshot_numbers'] == [1, 2]
    refs = [row for row in result['source_artifacts'] if row['role'] == 'status_bundle']
    assert [row['snapshot_number'] for row in refs] == [1, 2]
    assert [row['sha256'] for row in refs] == [row['bundle_sha256'] for row in rows]
    assert len(result['source_artifacts']) == 10


def test_paginated_row_number_is_not_global_offset(verified):
    args, rows = verified
    query = projection.query('packet', max_rows=1)
    first = evidence.read(*args, query, confirmed=True)
    page, result = select(args, query, cursor=first['next_cursor'])
    assert result['page_row_number'] == 1
    assert result['matching_row_number'] == 2
    assert result['packet_number'] == 2
    assert result['snapshot_numbers'] == [1]


@pytest.mark.parametrize('row_number', [0, -1, True, 999, 1.5])
def test_bad_row_ordinal(verified, row_number):
    args, rows = verified
    query = projection.query('packet', max_rows=1)
    page = evidence.read(*args, query, confirmed=True)
    with pytest.raises(ValueError):
        locator.locate(*args, query, None, page[projection.PIN], row_number, confirmed=True)


def test_empty_page_cannot_be_located(verified):
    args, rows = verified
    query = projection.query('transition', first_snapshot=1, last_snapshot=1)
    page = evidence.read(*args, query, confirmed=True)
    assert page['rows'] == []
    with pytest.raises(ValueError):
        locator.locate(*args, query, None, page[projection.PIN], 1, confirmed=True)


def test_page_pin_and_query_scope_are_required(verified):
    args, rows = verified
    query = projection.query('packet')
    page = evidence.read(*args, query, confirmed=True)
    with pytest.raises(ValueError):
        locator.locate(*args, query, None, '0' * 64, 1, confirmed=True)
    with pytest.raises(ValueError):
        locator.locate(*args, projection.query('round'), None,
                        page[projection.PIN], 1, confirmed=True)
    with pytest.raises(ValueError):
        locator.locate(*args, query, None, page[projection.PIN], 1)
    with pytest.raises(ValueError):
        locator.locate(*args, query, None, page[projection.PIN], 1,
                        confirmed=True, include_private_paths=1)


def test_tampered_source_refused_even_with_original_page_pin(verified):
    args, rows = verified
    query = projection.query('packet')
    page = evidence.read(*args, query, confirmed=True)
    source = Path(rows[0]['status_index'])
    source.write_bytes(source.read_bytes() + b' ')
    with pytest.raises(ValueError):
        locator.locate(*args, query, None, page[projection.PIN], 1, confirmed=True)


def test_cli_private_paths_require_explicit_display(verified, capsys):
    args, rows = verified
    common, index, index_pin, bundle, bundle_pin = args
    plan_args, batch, batch_pin, desk, desk_pin = common
    descriptors, pins, source, source_pin, plan, plan_pin = plan_args
    query = projection.query('packet')
    page = evidence.read(*args, query, confirmed=True)
    flags = ['--source', str(source), '--source-sha256', source_pin,
             '--plan', str(plan), '--plan-sha256', plan_pin,
             '--batch', str(batch), '--batch-sha256', batch_pin,
             '--workbench', str(desk), '--workbench-sha256', desk_pin,
             '--timeline-index', str(index), '--timeline-index-sha256', index_pin,
             '--timeline-bundle', str(bundle), '--timeline-bundle-sha256', bundle_pin,
             '--kind', 'packet', '--confirm-local', '--page-sha256', page[projection.PIN],
             '--row-number', '1']
    for descriptor, digest in zip(descriptors, pins):
        flags.extend(['--descriptor', str(descriptor), '--descriptor-sha256', digest])
    assert locator.main(flags) == 0
    pin = capsys.readouterr().out.strip()
    assert locator.main([*flags, '--show-private-json']) == 0
    hidden = json.loads(capsys.readouterr().out)
    assert hidden[locator.PIN] == pin
    assert not hidden['private_local_paths_included']
    with pytest.raises(SystemExit) as exc:
        locator.main([*flags, '--include-private-paths'])
    assert exc.value.code == 2
    capsys.readouterr()
    assert locator.main([*flags, '--show-private-json', '--include-private-paths']) == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown['private_local_paths_included']
    assert shown[locator.PIN] != hidden[locator.PIN]
