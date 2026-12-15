"""Integration of the compact evidence query with original retained artifacts."""
import json
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_evidence_projection as projection
from evals import task_context_pilot_delivery_advisory_evidence_query as evidence
from evals import task_context_pilot_delivery_advisory_status_timeline as timeline
from evals import task_context_pilot_delivery_advisory_workbench_status as status
from test_task_context_pilot_delivery_advisory_status_continuity import snapshots
from test_task_context_pilot_delivery_advisory_workbench_status import declared, rounds
from test_task_context_pilot_delivery_advisory_workbench import kit
from test_task_context_pilot_delivery_advisory_batch import exported
from test_task_context_pilot_delivery_advisory_packet_plan import original, plan
from test_task_context_pilot_delivery_registered_continuity import registered_pair
from test_task_context_pilot_delivery_advisory_status_timeline_extend import retain_timeline


@pytest.fixture
def verified(snapshots, tmp_path):
    common, before, after = snapshots
    rows = [timeline.snapshot_entry('first', *before),
            timeline.snapshot_entry('second', *after)]
    original = retain_timeline(common, rows, tmp_path, 'query-source')
    return (common, *original), rows


def test_query_returns_exact_provenance_and_coverage(verified):
    args, rows = verified
    query = projection.query('packet', max_rows=1)
    first = evidence.read(*args, query, confirmed=True)
    assert first['coverage']['matching_rows'] == 4
    assert first['coverage']['remaining_matching_rows'] == 3
    assert first['rows'][0]['status_bundle_sha256'] == rows[0]['bundle_sha256']
    assert first['rows'][0]['retained_round_count'] == 0
    assert first['rows'][0]['latest_member_counts'] is None
    observations = list(first['rows'])
    while first['next_cursor'] is not None:
        first = evidence.read(*args, query, first['next_cursor'], confirmed=True)
        observations.extend(first['rows'])
    assert [(r['snapshot_number'], r['packet_number']) for r in observations] == [
        (1, 1), (1, 2), (2, 1), (2, 2)]
    assert observations[2]['retained_round_count'] == 2
    assert not first['historical_completeness_verified']
    assert not first['execution_authorized']


def test_round_query_does_not_expose_raw_private_fields(verified, tmp_path):
    args, rows = verified
    page = evidence.read(*args, projection.query('round'), confirmed=True)
    assert page['coverage']['matching_rows'] == 2
    assert all(r['snapshot_number'] == 2 and r['packet_number'] == 1 for r in page['rows'])
    assert page['rows'][0]['declared_member_counts']['declared_failed'] == 1
    assert page['rows'][1]['declared_member_counts']['returned'] == 2
    raw = projection.canonical(page)
    assert str(tmp_path).encode() not in raw
    assert b'member-a' not in raw
    assert b'first-local' not in raw
    assert b'member_states' not in raw


def test_export_and_verify_exact_bytes(verified, tmp_path):
    args, rows = verified
    query = projection.query('transition', change='changed')
    page = evidence.read(*args, query, confirmed=True)
    assert len(page['rows']) == 1
    assert page['rows'][0]['round_change'] == 'appended'
    target = tmp_path / 'evidence-page.json'
    assert evidence.export(*args, query, None, target, page[projection.PIN],
                           confirmed=True) == page
    assert target.read_bytes() == projection.canonical(page)
    assert evidence.verify(*args, query, None, target, page[projection.PIN],
                           confirmed=True) == page
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        evidence.verify(*args, query, None, target, page[projection.PIN], confirmed=True)


@pytest.mark.parametrize('which', ['index', 'bundle'])
def test_bad_original_pin(verified, which):
    args, rows = verified
    args = list(args)
    args[2 if which == 'index' else 4] = '0' * 64
    with pytest.raises(ValueError):
        evidence.read(*args, projection.query('packet'), confirmed=True)


@pytest.mark.parametrize('name', timeline.FILES)
def test_original_timeline_tamper(verified, name):
    args, rows = verified
    path = args[3] / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        evidence.read(*args, projection.query('packet'), confirmed=True)


def test_underlying_snapshot_tamper(verified):
    args, rows = verified
    path = Path(rows[0]['bundle']) / status.FILES[0]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        evidence.read(*args, projection.query('packet'), confirmed=True)


def test_export_protects_original_sources(verified, tmp_path):
    args, rows = verified
    common = args[0]
    query = projection.query('packet')
    page = evidence.read(*args, query, confirmed=True)
    for target in (args[1], args[3] / 'nested.json',
                   common[1] / 'nested.json', common[3] / 'nested.json',
                   Path(rows[0]['bundle']) / 'nested.json'):
        with pytest.raises(ValueError):
            evidence.export(*args, query, None, target, page[projection.PIN],
                            confirmed=True)
    target = tmp_path / 'wrong-pin.json'
    with pytest.raises(ValueError):
        evidence.export(*args, query, None, target, '0' * 64, confirmed=True)
    assert not target.exists()


def test_cursor_rejects_changed_query(verified):
    args, rows = verified
    query = projection.query('packet', max_rows=1)
    first = evidence.read(*args, query, confirmed=True)
    with pytest.raises(ValueError):
        evidence.read(*args, projection.query('round'), first['next_cursor'], confirmed=True)


def test_confirmation_is_required(verified):
    args, rows = verified
    with pytest.raises(ValueError):
        evidence.read(*args, projection.query('packet'))


@pytest.mark.parametrize('raw', ['{}', '{"offset":1,"offset":2}', '[]', ' ' * 2049])
def test_bad_cli_cursor(raw):
    with pytest.raises(ValueError):
        evidence._decode_cursor(raw)


def test_cli_round_trip(verified, tmp_path, capsys):
    args, rows = verified
    common, index, index_pin, bundle, bundle_pin = args
    plan_args, batch, batch_pin, desk, desk_pin = common
    descriptors, pins, source, source_pin, plan, plan_pin = plan_args
    flags = ['--source', str(source), '--source-sha256', source_pin,
             '--plan', str(plan), '--plan-sha256', plan_pin,
             '--batch', str(batch), '--batch-sha256', batch_pin,
             '--workbench', str(desk), '--workbench-sha256', desk_pin,
             '--timeline-index', str(index), '--timeline-index-sha256', index_pin,
             '--timeline-bundle', str(bundle), '--timeline-bundle-sha256', bundle_pin,
             '--kind', 'packet', '--max-rows', '1', '--confirm-local']
    for descriptor, digest in zip(descriptors, pins):
        flags.extend(['--descriptor', str(descriptor), '--descriptor-sha256', digest])
    assert evidence.main(['preview', *flags]) == 0
    pin = capsys.readouterr().out.strip()
    assert evidence.main(['preview', *flags, '--show-private-json']) == 0
    page = json.loads(capsys.readouterr().out)
    assert page[projection.PIN] == pin
    target = tmp_path / 'cli-page.json'
    output = ['--output', str(target), '--page-sha256', pin]
    assert evidence.main(['export', *flags, *output]) == 0
    assert capsys.readouterr().out.strip() == pin
    assert evidence.main(['verify', *flags, *output]) == 0
    assert capsys.readouterr().out.strip() == pin
    assert evidence.main(['preview', *flags, '--cursor-json',
                          json.dumps(page['next_cursor']), '--show-private-json']) == 0
    second = json.loads(capsys.readouterr().out)
    assert second['coverage']['rows_before_page'] == 1
    assert second['rows'][0]['packet_number'] == 2
