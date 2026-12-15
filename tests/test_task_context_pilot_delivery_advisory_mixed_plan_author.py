"""Operator mixed plan creation, filter scope and exact consuming artifact checks."""
import json

import pytest

from evals import task_context_pilot_delivery_advisory_evidence_projection as evidence
from evals import task_context_pilot_delivery_advisory_item_projection as items
from evals import task_context_pilot_delivery_advisory_item_compact_projection as compact
from evals import task_context_pilot_delivery_advisory_mixed_context as context
from evals import task_context_pilot_delivery_advisory_mixed_context_projection as mixed
from evals import task_context_pilot_delivery_advisory_mixed_plan_author as author
from test_task_context_pilot_delivery_advisory_evidence_query import verified
from test_task_context_pilot_delivery_advisory_status_continuity import snapshots
from test_task_context_pilot_delivery_advisory_workbench_status import declared, rounds
from test_task_context_pilot_delivery_advisory_workbench import kit
from test_task_context_pilot_delivery_advisory_batch import exported
from test_task_context_pilot_delivery_advisory_packet_plan import original, plan
from test_task_context_pilot_delivery_registered_continuity import registered_pair


def test_exact_operator_kind_order_and_scoped_filters():
    flag = items.FLAGS[2]
    value = author.selection(['transition', 'original_item', 'compact_round_item'],
                             packet_numbers=[1], item_selectors=[(1, 2)],
                             required_flags=[flag], transition_change='changed',
                             comparison_state=items.STATES[2], first_snapshot=2,
                             max_rows=1, max_pages=3)
    packet, original, grouped = [row['query'] for row in value['queries']]
    assert packet['format'] == evidence.QUERY and packet['change'] == 'changed'
    assert packet['first_snapshot'] == 2
    assert original['format'] == items.QUERY and original['first_snapshot'] is None
    assert original['comparison_state'] == 'all'
    assert original['required_flags'] == [flag]
    assert original['item_selectors'] == [[1, 2]]
    assert grouped['format'] == compact.QUERY
    assert grouped['item_query']['first_snapshot'] == 2
    assert grouped['item_query']['comparison_state'] == items.STATES[2]
    assert all(row['start_cursor'] is None for row in value['queries'])
    assert value['max_pages'] == 3


def test_all_supported_views_have_distinct_queries():
    value = author.selection(list(author.KINDS))
    assert len(value['queries']) == 8
    assert len({evidence.digest(row['query']) for row in value['queries']}) == 8
    mixed.validate(value)


@pytest.mark.parametrize('kinds,kwargs', [
    ([], {}), (['packet', 'packet'], {}), (['invented'], {}),
    (['packet'], {'item_selectors': [(1, 1)]}),
    (['packet'], {'required_flags': [items.FLAGS[0]]}),
    (['packet'], {'flag_match': 'any'}),
    (['original_item'], {'selection': 'selected'}),
    (['packet'], {'transition_change': 'changed'}),
    (['original_item'], {'comparison_state': items.STATES[0]}),
    (['original_item'], {'first_snapshot': 1}),
    (['packet', 'original_item'], {'selection': 'outside_selection'}),
    (['round_item'], {'comparison_state': 'not_declared'}),
    (['compact_round_item'], {'comparison_state': 'not_declared'}),
    (['packet'], {'packet_numbers': [0]}),
    (['packet'], {'max_pages': 0}), (['packet'], {'max_total_bytes': 1}),
])
def test_irrelevant_or_invalid_scope_is_refused(kinds, kwargs):
    with pytest.raises(ValueError):
        author.selection(kinds, **kwargs)


def test_missing_round_filter_is_preserved_in_snapshot_view():
    value = author.selection(['snapshot_item', 'compact_snapshot_item'],
                             comparison_state='not_declared')
    a, b = [row['query'] for row in value['queries']]
    assert a['comparison_state'] == b['item_query']['comparison_state'] == 'not_declared'


def test_exact_preview_matches_consumer(verified, tmp_path):
    args, _ = verified
    value = author.selection(['packet', 'original_item', 'compact_snapshot_item'],
                             max_rows=1, max_pages=2)
    result = author.preview(*args, value, confirmed=True)
    receipt = result['projected_bundle']
    assert receipt['page_count'] == 2
    assert receipt['queries'][2]['disposition'] == 'not_emitted'
    assert not result['provider_token_usage_measured']
    assert not result['execution_authorized']
    assert not result['external_distribution_authorized']
    target = tmp_path / 'mixed-authored.json'
    digest = result['plan_bytes_sha256']
    assert author.export(*args, value, target, digest, confirmed=True) == digest
    assert author.verify(*args, value, target, digest, confirmed=True) == digest
    assert target.read_bytes() == evidence.canonical(value)
    assert context.preview(*args, target, digest, confirmed=True) == receipt
    output = tmp_path / 'mixed-output'
    context.export(*args, target, digest, output, receipt[mixed.PIN], confirmed=True)
    assert sum(p.stat().st_size for p in output.iterdir()) == result['projected_total_serialized_bytes']


def test_outside_original_scope_refused(verified):
    args, _ = verified
    value = author.selection(['original_item'], packet_numbers=[12])
    with pytest.raises(ValueError):
        author.preview(*args, value, confirmed=True)


def test_cursor_authoring_requires_resume_tool(verified):
    args, _ = verified
    query = items.query('original_item', max_rows=1)
    cursor = {'format': items.CURSOR, 'timeline_sha256': args[-1],
              'query_sha256': evidence.digest(query), 'offset': 1}
    value = mixed.plan([mixed.entry(query, cursor)])
    with pytest.raises(ValueError):
        author.preview(*args, value, confirmed=True)


def test_wrong_pin_and_output_boundaries(verified, tmp_path):
    args, _ = verified
    value = author.selection(['original_item'])
    result = author.preview(*args, value, confirmed=True)
    digest = result['plan_bytes_sha256']
    wrong = tmp_path / 'wrong.json'
    with pytest.raises(ValueError):
        author.export(*args, value, wrong, '0' * 64, confirmed=True)
    assert not wrong.exists()
    for target in (args[1], args[3] / 'nested.json',
                   args[0][1] / 'nested.json', args[0][3] / 'nested.json'):
        with pytest.raises(ValueError):
            author.export(*args, value, target, digest, confirmed=True)


def test_saved_plan_tamper(verified, tmp_path):
    args, _ = verified
    value = author.selection(['packet'])
    result = author.preview(*args, value, confirmed=True)
    target = tmp_path / 'mixed-plan.json'
    author.export(*args, value, target, result['plan_bytes_sha256'], confirmed=True)
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        author.verify(*args, value, target, result['plan_bytes_sha256'], confirmed=True)


def test_cli_round_trip(verified, tmp_path, capsys):
    args, _ = verified
    common, index, index_pin, source, source_pin = args
    plan_args, batch, batch_pin, desk, desk_pin = common
    descriptors, pins, registered, registered_pin, plan, plan_pin = plan_args
    flags = ['--source', str(registered), '--source-sha256', registered_pin,
             '--plan', str(plan), '--plan-sha256', plan_pin,
             '--batch', str(batch), '--batch-sha256', batch_pin,
             '--workbench', str(desk), '--workbench-sha256', desk_pin,
             '--timeline-index', str(index), '--timeline-index-sha256', index_pin,
             '--timeline-bundle', str(source), '--timeline-bundle-sha256', source_pin,
             '--kind', 'packet', '--kind', 'compact_snapshot_item', '--max-pages', '2',
             '--confirm-local']
    for descriptor, digest in zip(descriptors, pins):
        flags.extend(['--descriptor', str(descriptor), '--descriptor-sha256', digest])
    assert author.main(['preview', *flags]) == 0
    digest = capsys.readouterr().out.strip()
    assert author.main(['preview', *flags, '--show-private-json']) == 0
    result = json.loads(capsys.readouterr().out)
    assert result['plan_bytes_sha256'] == digest
    target = tmp_path / 'cli-plan.json'
    extra = ['--output', str(target), '--context-plan-sha256', digest]
    assert author.main(['export', *flags, *extra]) == 0
    assert capsys.readouterr().out.strip() == digest
    assert author.main(['verify', *flags, *extra]) == 0
    assert capsys.readouterr().out.strip() == digest
    assert context.preview(*args, target, digest, confirmed=True) == result['projected_bundle']
