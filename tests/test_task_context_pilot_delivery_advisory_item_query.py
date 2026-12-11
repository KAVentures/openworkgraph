"""Integration of item retrieval with original verified local timeline custody."""
import json
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_comparison as comparison
from evals import task_context_pilot_delivery_advisory_evidence_projection as evidence
from evals import task_context_pilot_delivery_advisory_intake as intake
from evals import task_context_pilot_delivery_advisory_item_projection as items
from evals import task_context_pilot_delivery_advisory_item_query as query
from evals import task_context_pilot_delivery_advisory_status_timeline as timeline
from evals import task_context_pilot_delivery_advisory_workbench_status as status
from test_task_context_pilot_delivery_advisory_evidence_query import verified
from test_task_context_pilot_delivery_advisory_status_continuity import snapshots
from test_task_context_pilot_delivery_advisory_workbench_status import declared, rounds
from test_task_context_pilot_delivery_advisory_workbench import kit
from test_task_context_pilot_delivery_advisory_batch import exported
from test_task_context_pilot_delivery_advisory_packet_plan import original, plan
from test_task_context_pilot_delivery_registered_continuity import registered_pair


def test_exact_original_item_population(verified):
    args, rows = verified
    page = query.read(*args, items.query('original_item'), confirmed=True)
    assert page['coverage']['selected_workbench_action_count'] == 3
    assert len(page['rows']) == 3
    assert len({row['original_action_ordinal'] for row in page['rows']}) == 3
    assert [(row['packet_number'], row['item_number']) for row in page['rows']] == [
        (1, 1), (1, 2), (2, 1)]
    assert all(len(row['original_observations']) >= 2 for row in page['rows'])
    assert not page['semantic_advice_verified']
    assert not page['execution_authorized']


def test_retained_item_comparison_and_missingness(verified, tmp_path):
    args, rows = verified
    value = items.query('snapshot_item', max_bytes=65536)
    page = query.read(*args, value, confirmed=True)
    assert len(page['rows']) == 6
    assert page['coverage']['distinct_retained_intake_pin_count'] == 2
    early = [r for r in page['rows'] if r['snapshot_number'] == 1]
    assert len(early) == 3 and all(r['comparison'] is None for r in early)
    selected = [r for r in page['rows'] if r['snapshot_number'] == 2 and r['packet_number'] == 1]
    assert len(selected) == 2
    assert all(r['round_number'] == 2 for r in selected)
    assert all(r['declared_member_state_counts']['returned'] == 2 for r in selected)
    assert all(r['comparison']['returned_count'] == 2 for r in selected)
    assert all(r['status_bundle_sha256'] == rows[1]['bundle_sha256'] for r in selected)
    raw = evidence.canonical(page)
    for forbidden in (str(tmp_path).encode(), b'member-a', b'first-local', b'untrusted_advice',
                      b'rationale', b'uncertainty'):
        assert forbidden not in raw


def test_round_filter_retrieves_exact_original_item_reference(verified):
    args, rows = verified
    value = items.query('round_item', item_selectors=[(1, 2)], max_bytes=65536)
    page = query.read(*args, value, confirmed=True)
    assert len(page['rows']) == 2
    assert [r['round_number'] for r in page['rows']] == [1, 2]
    assert [r['comparison']['returned_count'] for r in page['rows']] == [1, 2]
    assert len({r['original_action_payload_sha256'] for r in page['rows']}) == 1
    assert len({r['comparison_report_sha256'] for r in page['rows']}) == 2
    assert page['coverage']['matching_rows'] == 2
    assert page['coverage']['total_rows_before_filters'] == 4


def test_preview_export_verify_and_cursor(verified, tmp_path):
    args, rows = verified
    value = items.query('original_item', max_rows=1)
    page = query.read(*args, value, confirmed=True)
    target = tmp_path / 'item-page.json'
    assert query.export(*args, value, None, target, page[items.PIN], confirmed=True) == page
    assert query.verify(*args, value, None, target, page[items.PIN], confirmed=True) == page
    assert target.read_bytes() == evidence.canonical(page)
    second = query.read(*args, value, page['next_cursor'], confirmed=True)
    assert second['rows'][0]['item_number'] == 2
    assert second['coverage']['rows_before_page'] == 1
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        query.verify(*args, value, None, target, page[items.PIN], confirmed=True)


@pytest.mark.parametrize('artifact', ['timeline', 'status', 'comparison', 'intake_receipt'])
def test_original_tampering_refused(verified, artifact):
    args, rows = verified
    if artifact == 'timeline':
        target = args[3] / timeline.FILES[0]
    elif artifact == 'status':
        target = Path(rows[1]['bundle']) / status.FILES[0]
    else:
        index = json.loads(Path(rows[1]['status_index']).read_bytes())
        retained = Path(index['packets'][0]['rounds'][0]['intake_bundle'])
        target = (retained / intake.RECEIPT if artifact == 'intake_receipt'
                  else retained / intake.COMPARISON / comparison.FILES[0])
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        query.read(*args, items.query('round_item'), confirmed=True)


def test_wrong_page_pin_and_protected_output(verified, tmp_path):
    args, rows = verified
    value = items.query('original_item')
    page = query.read(*args, value, confirmed=True)
    for target in (args[1], args[3] / 'nested.json',
                   args[0][1] / 'nested.json', args[0][3] / 'nested.json'):
        with pytest.raises(ValueError):
            query.export(*args, value, None, target, page[items.PIN], confirmed=True)
    target = tmp_path / 'wrong-pin.json'
    with pytest.raises(ValueError):
        query.export(*args, value, None, target, '0' * 64, confirmed=True)
    assert not target.exists()


def test_explicit_confirmation_required(verified):
    args, rows = verified
    with pytest.raises(ValueError):
        query.read(*args, items.query('original_item'))


@pytest.mark.parametrize('raw', ['1', '1:2:3', 'one:two', '-1:1', '1:１', ' 1:2'])
def test_invalid_item_selector(raw):
    with pytest.raises(ValueError):
        query._selector(raw)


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
             '--kind', 'round_item', '--item', '1:1', '--max-rows', '1', '--confirm-local']
    for descriptor, digest in zip(descriptors, pins):
        flags.extend(['--descriptor', str(descriptor), '--descriptor-sha256', digest])
    assert query.main(['preview', *flags]) == 0
    expected = capsys.readouterr().out.strip()
    assert query.main(['preview', *flags, '--show-private-json']) == 0
    page = json.loads(capsys.readouterr().out)
    assert page[items.PIN] == expected
    assert page['coverage']['matching_rows'] == 2
    target = tmp_path / 'cli-item-page.json'
    output = ['--output', str(target), '--page-sha256', expected]
    assert query.main(['export', *flags, *output]) == 0
    assert capsys.readouterr().out.strip() == expected
    assert query.main(['verify', *flags, *output]) == 0
    assert capsys.readouterr().out.strip() == expected
    assert query.main(['preview', *flags, '--cursor-json',
                       json.dumps(page['next_cursor']), '--show-private-json']) == 0
    second = json.loads(capsys.readouterr().out)
    assert second['rows'][0]['round_number'] == 2
