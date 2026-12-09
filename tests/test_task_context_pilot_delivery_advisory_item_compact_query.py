"""Integration of compact item pages with verified original custody."""
import json
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_evidence_projection as evidence
from evals import task_context_pilot_delivery_advisory_item_compact_projection as compact
from evals import task_context_pilot_delivery_advisory_item_compact_query as query
from evals import task_context_pilot_delivery_advisory_item_projection as items
from evals import task_context_pilot_delivery_advisory_item_query as item_query
from evals import task_context_pilot_delivery_advisory_workbench_status as status
from test_task_context_pilot_delivery_advisory_evidence_query import verified
from test_task_context_pilot_delivery_advisory_status_continuity import snapshots
from test_task_context_pilot_delivery_advisory_workbench_status import declared, rounds
from test_task_context_pilot_delivery_advisory_workbench import kit
from test_task_context_pilot_delivery_advisory_batch import exported
from test_task_context_pilot_delivery_advisory_packet_plan import original, plan
from test_task_context_pilot_delivery_registered_continuity import registered_pair


@pytest.mark.parametrize('kind', compact.KINDS)
def test_verified_expansion_matches_original_item_query(verified, kind, tmp_path):
    args, rows = verified
    base = items.query(kind, max_bytes=65536)
    value = compact.query(base)
    page = query.read(*args, value, confirmed=True)
    flat = item_query.read(*args, base, confirmed=True)
    expanded = [row for group in page['rows'] for row in compact.expand(group)]
    expanded.sort(key=lambda r: (r['snapshot_number'], r['packet_number'],
                                 r['round_number'] or 0, r['item_number']))
    assert expanded == flat['rows']
    assert page['coverage']['matching_occurrences'] == flat['coverage']['matching_rows']
    assert not page['external_distribution_authorized']
    assert not page['execution_authorized']
    raw = evidence.canonical(page)
    assert str(tmp_path).encode() not in raw
    assert b'member-a' not in raw
    assert b'untrusted_advice' not in raw


def test_export_verify_and_continuation(verified, tmp_path):
    args, rows = verified
    value = compact.query(items.query('round_item', max_rows=1))
    first = query.read(*args, value, confirmed=True)
    target = tmp_path / 'compact.json'
    assert query.export(*args, value, None, target, first[compact.PIN], confirmed=True) == first
    assert query.verify(*args, value, None, target, first[compact.PIN], confirmed=True) == first
    assert target.read_bytes() == evidence.canonical(first)
    second = query.read(*args, value, first['next_cursor'], confirmed=True)
    assert second['coverage']['groups_before_page'] == 1
    assert second['coverage']['occurrences_before_page'] == first['coverage']['returned_occurrences']
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        query.verify(*args, value, None, target, first[compact.PIN], confirmed=True)


def test_wrong_pin_and_protected_destinations(verified, tmp_path):
    args, rows = verified
    value = compact.query(items.query('snapshot_item'))
    first = query.read(*args, value, confirmed=True)
    target = tmp_path / 'bad-pin.json'
    with pytest.raises(ValueError):
        query.export(*args, value, None, target, '0' * 64, confirmed=True)
    assert not target.exists()
    for target in (args[1], args[3] / 'nested.json',
                   args[0][1] / 'nested.json', args[0][3] / 'nested.json'):
        with pytest.raises(ValueError):
            query.export(*args, value, None, target, first[compact.PIN], confirmed=True)


def test_original_status_tamper_refused(verified):
    args, rows = verified
    path = Path(rows[0]['bundle']) / status.FILES[0]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        query.read(*args, compact.query(items.query('round_item')), confirmed=True)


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
             '--kind', 'round_item', '--max-rows', '1', '--confirm-local']
    for descriptor, digest in zip(descriptors, pins):
        flags.extend(['--descriptor', str(descriptor), '--descriptor-sha256', digest])
    assert query.main(['preview', *flags]) == 0
    expected = capsys.readouterr().out.strip()
    assert query.main(['preview', *flags, '--show-private-json']) == 0
    first = json.loads(capsys.readouterr().out)
    assert first[compact.PIN] == expected
    target = tmp_path / 'cli-compact.json'
    output = ['--output', str(target), '--page-sha256', expected]
    assert query.main(['export', *flags, *output]) == 0
    assert capsys.readouterr().out.strip() == expected
    assert query.main(['verify', *flags, *output]) == 0
    assert capsys.readouterr().out.strip() == expected
    assert query.main(['preview', *flags, '--cursor-json',
                       json.dumps(first['next_cursor']), '--show-private-json']) == 0
    second = json.loads(capsys.readouterr().out)
    assert second['coverage']['groups_before_page'] == 1
