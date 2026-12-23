"""Incremental retrieval over actual independently retained timeline extensions."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_evidence_projection as evidence
from evals import task_context_pilot_delivery_advisory_item_incremental_projection as delta
from evals import task_context_pilot_delivery_advisory_item_incremental_query as query
from evals import task_context_pilot_delivery_advisory_status_timeline as timeline
from evals import task_context_pilot_delivery_advisory_status_timeline_extend as extend
from evals import task_context_pilot_delivery_advisory_workbench_status as status
from test_task_context_pilot_delivery_advisory_status_timeline_extend import extendable, retain_timeline
from test_task_context_pilot_delivery_advisory_status_continuity import snapshots, make_snapshot, pin
from test_task_context_pilot_delivery_advisory_workbench_status import declared, rounds
from test_task_context_pilot_delivery_advisory_workbench import kit
from test_task_context_pilot_delivery_advisory_batch import exported
from test_task_context_pilot_delivery_advisory_packet_plan import original, plan
from test_task_context_pilot_delivery_registered_continuity import registered_pair
from evals import task_context_pilot_workspace as ws


@pytest.fixture
def extended_source(extendable, tmp_path):
    common, before, additions, entries = extendable
    result = extend.preview(common, before, additions, 'require_round_prefix', confirmed=True)
    index = tmp_path / 'extended-index.json'
    extend.export(common, before, additions, 'require_round_prefix', index,
                  result[extend.PIN], confirmed=True)
    index_pin = result['extended_timeline_index_bytes_sha256']
    bundle = tmp_path / 'extended-timeline'
    receipt = timeline.preview(common, index, index_pin, confirmed=True)
    timeline.export(common, index, index_pin, bundle, receipt[timeline.PIN], confirmed=True)
    return common, before, (index, index_pin, bundle, receipt[timeline.PIN])


def test_incremental_retrieval_only_new_adjacent_transition(extended_source, tmp_path):
    common, before, after = extended_source
    page = query.read(common, before, after, delta.query(), confirmed=True)
    assert page['coverage']['original_snapshot_count'] == 2
    assert page['coverage']['extended_snapshot_count'] == 3
    assert page['coverage']['matching_rows'] == 3
    assert all(row['before_snapshot']['snapshot_number'] == 2
               and row['after_snapshot']['snapshot_number'] == 3 for row in page['rows'])
    first, second, third = page['rows']
    assert [r['change'] for r in first['round_changes']] == ['retained', 'first_observed']
    assert first['round_changes'][0]['before']['returned_count'] == 1
    assert first['round_changes'][1]['after']['returned_count'] == 2
    assert second['round_change_counts']['first_observed'] == 1
    assert third['missing_round_both_snapshots']
    assert third['before_latest_comparison'] is None
    assert third['after_latest_comparison'] is None
    assert not page['external_distribution_authorized']
    assert not page['execution_authorized']
    assert not page['provider_delivery_verified']
    raw = evidence.canonical(page)
    assert str(tmp_path).encode() not in raw
    assert b'member-a' not in raw
    assert b'untrusted_advice' not in raw


def test_reordered_rounds_remain_explicit(snapshots, tmp_path):
    common, first, second = snapshots
    before = retain_timeline(common, [timeline.snapshot_entry('first', *first),
                                     timeline.snapshot_entry('second', *second)],
                             tmp_path, 'retained-before')
    value = ws.load_json(second[2])
    value['packets'][0]['rounds'].reverse()
    index = tmp_path / 'reordered-status-index.json'
    digest = pin(index, value)
    third = make_snapshot((*common, second[0], second[1], index, digest),
                          tmp_path / 'reordered-status')
    _, entries = timeline._index(before[0], before[1], common[-1])
    after = retain_timeline(common, [*entries, timeline.snapshot_entry('reordered', *third)],
                            tmp_path, 'retained-after')
    page = query.read(common, before, after, delta.query(change='moved'), confirmed=True)
    assert len(page['rows']) == 2
    for row in page['rows']:
        assert row['round_change_counts']['moved'] == 2
        assert row['round_change_counts']['first_observed'] == 0
        assert row['round_change_counts']['removed'] == 0
        assert row['latest_intake_changed']


def test_export_verify_pagination_and_saved_tamper(extended_source, tmp_path):
    common, before, after = extended_source
    value = delta.query(max_rows=1)
    first = query.read(common, before, after, value, confirmed=True)
    target = tmp_path / 'incremental-page.json'
    args = (common, before, after, value, None, target, first[delta.PIN])
    assert query.export(*args, confirmed=True) == first
    assert query.verify(*args, confirmed=True) == first
    second = query.read(common, before, after, value, first['next_cursor'], confirmed=True)
    assert second['coverage']['rows_before_page'] == 1
    assert second['rows'][0]['item_number'] == 2
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        query.verify(*args, confirmed=True)


@pytest.mark.parametrize('which', ['original_index', 'original_bundle', 'extended_index', 'extended_bundle'])
def test_independent_pins_required(extended_source, which):
    common, before, after = extended_source
    before, after = list(before), list(after)
    selected = before if which.startswith('original') else after
    selected[1 if which.endswith('index') else 3] = '0' * 64
    with pytest.raises(ValueError):
        query.read(common, before, after, delta.query(), confirmed=True)


@pytest.mark.parametrize('side', [1, 2])
def test_original_timeline_tamper_refused(extended_source, side):
    common, before, after = extended_source
    path = extended_source[side][2] / timeline.FILES[0]
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError):
        query.read(common, before, after, delta.query(), confirmed=True)


def test_not_an_extension_is_refused(extended_source):
    common, before, after = extended_source
    with pytest.raises(ValueError):
        query.read(common, after, before, delta.query(), confirmed=True)
    with pytest.raises(ValueError):
        query.read(common, before, before, delta.query(), confirmed=True)


def test_protected_output_and_wrong_pin(extended_source, tmp_path):
    common, before, after = extended_source
    value = delta.query()
    first = query.read(common, before, after, value, confirmed=True)
    for target in (before[0], before[2] / 'nested.json',
                   after[0], after[2] / 'nested.json', common[1] / 'nested.json'):
        with pytest.raises(ValueError):
            query.export(common, before, after, value, None, target,
                         first[delta.PIN], confirmed=True)
    wrong = tmp_path / 'wrong.json'
    with pytest.raises(ValueError):
        query.export(common, before, after, value, None, wrong, '0' * 64, confirmed=True)
    assert not wrong.exists()


def test_explicit_confirmation_required(extended_source):
    common, before, after = extended_source
    with pytest.raises(ValueError):
        query.read(common, before, after, delta.query())


def test_cli_round_trip(extended_source, tmp_path, capsys):
    common, before, after = extended_source
    plan_args, batch, batch_pin, desk, desk_pin = common
    descriptors, pins, source, source_pin, plan, plan_pin = plan_args
    flags = ['--source', str(source), '--source-sha256', source_pin,
             '--plan', str(plan), '--plan-sha256', plan_pin,
             '--batch', str(batch), '--batch-sha256', batch_pin,
             '--workbench', str(desk), '--workbench-sha256', desk_pin,
             '--max-rows', '1', '--confirm-local']
    for label, args in (('original', before), ('extended', after)):
        index, index_pin, bundle, bundle_pin = args
        flags.extend(['--' + label + '-index', str(index),
                      '--' + label + '-index-sha256', index_pin,
                      '--' + label + '-bundle', str(bundle),
                      '--' + label + '-bundle-sha256', bundle_pin])
    for descriptor, digest in zip(descriptors, pins):
        flags.extend(['--descriptor', str(descriptor), '--descriptor-sha256', digest])
    assert query.main(['preview', *flags]) == 0
    expected = capsys.readouterr().out.strip()
    assert query.main(['preview', *flags, '--show-private-json']) == 0
    page = json.loads(capsys.readouterr().out)
    assert page[delta.PIN] == expected
    target = tmp_path / 'cli-incremental.json'
    output = ['--output', str(target), '--page-sha256', expected]
    assert query.main(['export', *flags, *output]) == 0
    assert capsys.readouterr().out.strip() == expected
    assert query.main(['verify', *flags, *output]) == 0
    assert capsys.readouterr().out.strip() == expected
    assert query.main(['preview', *flags, '--cursor-json',
                       json.dumps(page['next_cursor']), '--show-private-json']) == 0
    assert json.loads(capsys.readouterr().out)['coverage']['rows_before_page'] == 1
