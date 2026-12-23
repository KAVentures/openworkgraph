"""Original item drilldown preserves exact sources and explicit private modes."""
import json
from pathlib import Path

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_advisory_evidence_projection as evidence
from evals import task_context_pilot_delivery_advisory_item_locator as locator
from evals import task_context_pilot_delivery_advisory_item_projection as projection
from evals import task_context_pilot_delivery_advisory_item_query as query
from evals import task_context_pilot_delivery_review_continuity as continuity
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_advisory_evidence_query import verified
from test_task_context_pilot_delivery_advisory_status_continuity import snapshots
from test_task_context_pilot_delivery_advisory_workbench_status import declared, rounds
from test_task_context_pilot_delivery_advisory_workbench import kit
from test_task_context_pilot_delivery_advisory_batch import exported
from test_task_context_pilot_delivery_advisory_packet_plan import original, plan
from test_task_context_pilot_delivery_registered_continuity import registered_pair


def select(args, value, row=1, cursor=None, **options):
    page = query.read(*args, value, cursor, confirmed=True)
    result = locator.locate(*args, value, cursor, page[projection.PIN], row,
                            confirmed=True, **options)
    assert result['page_sha256'] == page[projection.PIN]
    assert result['projected_row_sha256'] == evidence.digest(page['rows'][row - 1])
    assert not result['external_distribution_authorized']
    assert not result['execution_authorized']
    assert not result['semantic_advice_verified']
    assert result['resolved_original_action_count'] == 0
    return page, result


def test_default_reference_only_output(verified, tmp_path):
    args, rows = verified
    page, result = select(args, projection.query('original_item'))
    assert result['private_source_payloads'] == {}
    assert result['private_source_payload_mode'] == 'none'
    assert not result['private_local_paths_included']
    assert result['original_action_ordinal'] == page['rows'][0]['original_action_ordinal']
    assert result['original_action_payload_sha256'] == page['rows'][0]['original_action_payload_sha256']
    refs = {row['role']: row for row in result['source_artifacts']}
    assert set(refs) == {'registered_continuity_bundle', 'registered_continuity_report',
                         'original_action_row', 'original_minimized_packet',
                         'private_packet_custody', 'fixed_roster'}
    assert refs['original_minimized_packet']['digest_kind'] == 'exact_bytes'
    assert refs['original_action_row']['digest_kind'] == 'logical_row'
    assert refs['original_action_row']['one_based_row_ordinal'] == result['original_action_ordinal']
    raw = evidence.canonical(result)
    assert str(tmp_path).encode() not in raw
    assert b'member-a' not in raw
    assert b'private_local_path"' not in raw


def test_explicit_original_payload_exactly_matches_registered_report(verified):
    args, rows = verified
    value = projection.query('original_item', item_selectors=[(1, 2)])
    _, result = select(args, value, include_private_paths=True,
                       private_payload_mode='original_action')
    action = result['private_source_payloads']['original_action']
    refs = {row['role']: row for row in result['source_artifacts']}
    path = Path(refs['registered_continuity_report']['private_local_path'])
    report = ws.load_json(path)
    assert action == report['actions'][result['original_action_ordinal'] - 1]
    assert collector.sha(path.read_bytes()) == refs['registered_continuity_report']['sha256']
    assert ab.digest(action) == refs['original_action_row']['sha256']
    assert ab.digest(continuity._payload(action)) == result['original_action_payload_sha256']
    assert result['private_source_payload_mode'] == 'original_action'
    assert result['private_local_paths_included']
    assert all(Path(ref['private_local_path']).exists() for ref in refs.values())


def test_comparison_payload_exactly_matches_retained_comparison_item(verified):
    args, rows = verified
    value = projection.query('round_item', item_selectors=[(1, 2)])
    page, result = select(args, value, row=2, include_private_paths=True,
                          private_payload_mode='both')
    assert result['snapshot_number'] == 2 and result['round_number'] == 2
    assert set(result['private_source_payloads']) == {'original_action', 'comparison_item'}
    refs = {row['role']: row for row in result['source_artifacts']}
    raw_path = Path(refs['comparison_report']['private_local_path'])
    report = ws.load_json(raw_path)
    row = result['private_source_payloads']['comparison_item']
    assert row == report['items'][1]
    assert ab.digest(row) == refs['comparison_item_row']['sha256']
    assert collector.sha(raw_path.read_bytes()) == refs['comparison_report']['sha256']
    assert refs['round_intake_bundle']['sha256'] == page['rows'][1]['intake_bundle_sha256']
    assert row['returned_count'] == page['rows'][1]['comparison']['returned_count']
    assert 'members' in row


def test_missing_round_cannot_be_fabricated_as_raw_comparison(verified):
    args, rows = verified
    value = projection.query('snapshot_item', comparison_state='not_declared')
    page, result = select(args, value)
    assert result['round_number'] is None
    assert 'comparison_item_row' not in {r['role'] for r in result['source_artifacts']}
    with pytest.raises(ValueError, match='No declared comparison'):
        locator.locate(*args, value, None, page[projection.PIN], 1,
                        confirmed=True, private_payload_mode='comparison_item')


def test_payload_and_path_modes_are_digest_bound(verified):
    args, rows = verified
    value = projection.query('original_item')
    _, default = select(args, value)
    _, paths = select(args, value, include_private_paths=True)
    _, payload = select(args, value, private_payload_mode='original_action')
    assert len({default[locator.PIN], paths[locator.PIN], payload[locator.PIN]}) == 3
    assert all(not row['external_distribution_authorized'] for row in (default, paths, payload))


def test_page_row_number_and_matching_ordinal_distinct(verified):
    args, rows = verified
    value = projection.query('original_item', max_rows=1)
    first = query.read(*args, value, confirmed=True)
    _, result = select(args, value, cursor=first['next_cursor'])
    assert result['page_row_number'] == 1
    assert result['matching_row_number'] == 2
    assert result['item_number'] == 2


@pytest.mark.parametrize('bad', [0, -1, True, 999, 1.5])
def test_bad_row_ordinal(verified, bad):
    args, rows = verified
    value = projection.query('original_item')
    page = query.read(*args, value, confirmed=True)
    with pytest.raises(ValueError):
        locator.locate(*args, value, None, page[projection.PIN], bad, confirmed=True)


def test_wrong_query_digest_and_confirmation_rejected(verified):
    args, rows = verified
    value = projection.query('original_item')
    page = query.read(*args, value, confirmed=True)
    with pytest.raises(ValueError):
        locator.locate(*args, value, None, '0' * 64, 1, confirmed=True)
    with pytest.raises(ValueError):
        locator.locate(*args, projection.query('round_item'), None,
                        page[projection.PIN], 1, confirmed=True)
    with pytest.raises(ValueError):
        locator.locate(*args, value, None, page[projection.PIN], 1)
    with pytest.raises(ValueError):
        locator.locate(*args, value, None, page[projection.PIN], 1,
                        confirmed=True, private_payload_mode='automatic')
    with pytest.raises(ValueError):
        locator.locate(*args, value, None, page[projection.PIN], 1,
                        confirmed=True, include_private_paths=1)


def test_original_source_tamper_after_page_refused(verified):
    args, rows = verified
    value = projection.query('original_item')
    page = query.read(*args, value, confirmed=True)
    path = Path(args[0][0][2]) / 'continuity.json'
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        locator.locate(*args, value, None, page[projection.PIN], 1, confirmed=True)


def test_cli_requires_explicit_private_display(verified, capsys):
    args, rows = verified
    common, index, index_pin, bundle, bundle_pin = args
    plan_args, batch, batch_pin, desk, desk_pin = common
    descriptors, pins, source, source_pin, plan, plan_pin = plan_args
    value = projection.query('original_item')
    page = query.read(*args, value, confirmed=True)
    flags = ['--source', str(source), '--source-sha256', source_pin,
             '--plan', str(plan), '--plan-sha256', plan_pin,
             '--batch', str(batch), '--batch-sha256', batch_pin,
             '--workbench', str(desk), '--workbench-sha256', desk_pin,
             '--timeline-index', str(index), '--timeline-index-sha256', index_pin,
             '--timeline-bundle', str(bundle), '--timeline-bundle-sha256', bundle_pin,
             '--kind', 'original_item', '--page-sha256', page[projection.PIN],
             '--row-number', '1', '--confirm-local']
    for descriptor, digest in zip(descriptors, pins):
        flags.extend(['--descriptor', str(descriptor), '--descriptor-sha256', digest])
    assert locator.main(flags) == 0
    digest = capsys.readouterr().out.strip()
    assert locator.main([*flags, '--show-private-json']) == 0
    result = json.loads(capsys.readouterr().out)
    assert result[locator.PIN] == digest
    for extra in (['--include-private-paths'],
                  ['--private-payload-mode', 'original_action']):
        with pytest.raises(SystemExit) as exc:
            locator.main([*flags, *extra])
        assert exc.value.code == 2
        capsys.readouterr()
    assert locator.main([*flags, '--show-private-json', '--include-private-paths',
                         '--private-payload-mode', 'original_action']) == 0
    result = json.loads(capsys.readouterr().out)
    assert result['private_source_payload_mode'] == 'original_action'
    assert result['private_local_paths_included']
    assert result[locator.PIN] != digest
