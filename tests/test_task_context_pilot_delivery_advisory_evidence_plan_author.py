"""Context plans authored without editing JSON can be consumed unchanged."""
import json

import pytest

from evals import task_context_pilot_delivery_advisory_evidence_bundle as bundle
from evals import task_context_pilot_delivery_advisory_evidence_bundle_projection as packing
from evals import task_context_pilot_delivery_advisory_evidence_plan_author as author
from evals import task_context_pilot_delivery_advisory_evidence_projection as evidence
from test_task_context_pilot_delivery_advisory_evidence_query import verified
from test_task_context_pilot_delivery_advisory_status_continuity import snapshots
from test_task_context_pilot_delivery_advisory_workbench_status import declared, rounds
from test_task_context_pilot_delivery_advisory_workbench import kit
from test_task_context_pilot_delivery_advisory_batch import exported
from test_task_context_pilot_delivery_advisory_packet_plan import original, plan
from test_task_context_pilot_delivery_registered_continuity import registered_pair


def test_explicit_kind_order_and_transition_filter():
    value = author.selection(['round', 'transition', 'packet'], packet_numbers=[1],
                             transition_change='changed', max_rows=1, max_pages=3)
    queries = [row['query'] for row in value['queries']]
    assert [row['kind'] for row in queries] == ['round', 'transition', 'packet']
    assert [row['change'] for row in queries] == ['all', 'changed', 'all']
    assert all(row['packet_numbers'] == [1] and row['max_rows'] == 1 for row in queries)
    assert all(row['start_cursor'] is None for row in value['queries'])
    assert value['max_pages'] == 3


@pytest.mark.parametrize('kinds,kwargs', [
    ([], {}), (['packet', 'packet'], {}), (['invented'], {}),
    (['round'], {'transition_change': 'changed'}),
    (['packet'], {'packet_numbers': [0]}),
    (['packet'], {'max_pages': 0}), (['packet'], {'max_total_bytes': 1}),
])
def test_bad_plan_authoring_scope(kinds, kwargs):
    with pytest.raises(ValueError):
        author.selection(kinds, **kwargs)


def test_preview_matches_consuming_bundle_and_preserves_partial_coverage(verified, tmp_path):
    args, rows = verified
    value = author.selection(['packet', 'round', 'transition'],
                             transition_change='changed', max_rows=1, max_pages=2)
    result = author.preview(*args, value, confirmed=True)
    assert result['projected_bundle']['page_count'] == 2
    assert result['projected_bundle']['queries'][2]['disposition'] == 'not_emitted'
    assert not result['projected_bundle']['all_query_populations_included']
    assert not result['projected_bundle']['execution_authorized']
    target = tmp_path / 'authored-plan.json'
    digest = result['plan_bytes_sha256']
    assert author.export(*args, value, target, digest, confirmed=True) == digest
    assert author.verify(*args, value, target, digest, confirmed=True) == digest
    assert target.read_bytes() == evidence.canonical(value)
    assert bundle.preview(*args, target, digest, confirmed=True) == result['projected_bundle']


def test_invalid_original_scope_refused(verified):
    args, rows = verified
    value = author.selection(['packet'], packet_numbers=[12])
    with pytest.raises(ValueError):
        author.preview(*args, value, confirmed=True)


def test_cursor_authoring_requires_resume_tool(verified):
    args, rows = verified
    query = evidence.query('packet', max_rows=1)
    cursor = {'format': evidence.CURSOR, 'timeline_sha256': args[-1],
              'query_sha256': evidence.digest(query), 'offset': 1}
    value = packing.plan([packing.entry(query, cursor)])
    with pytest.raises(ValueError):
        author.preview(*args, value, confirmed=True)


def test_pin_and_output_boundaries(verified, tmp_path):
    args, rows = verified
    value = author.selection(['packet'])
    result = author.preview(*args, value, confirmed=True)
    digest = result['plan_bytes_sha256']
    target = tmp_path / 'wrong.json'
    with pytest.raises(ValueError):
        author.export(*args, value, target, '0' * 64, confirmed=True)
    assert not target.exists()
    for target in (args[1], args[3] / 'nested.json',
                   args[0][1] / 'nested.json', args[0][3] / 'nested.json'):
        with pytest.raises(ValueError):
            author.export(*args, value, target, digest, confirmed=True)


def test_saved_plan_tamper(verified, tmp_path):
    args, rows = verified
    value = author.selection(['packet'])
    result = author.preview(*args, value, confirmed=True)
    target = tmp_path / 'authored.json'
    author.export(*args, value, target, result['plan_bytes_sha256'], confirmed=True)
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(ValueError):
        author.verify(*args, value, target, result['plan_bytes_sha256'], confirmed=True)


def test_cli_round_trip(verified, tmp_path, capsys):
    args, rows = verified
    common, index, index_pin, source_bundle, source_pin = args
    plan_args, batch, batch_pin, desk, desk_pin = common
    descriptors, pins, source, source_digest, plan, plan_pin = plan_args
    flags = ['--source', str(source), '--source-sha256', source_digest,
             '--plan', str(plan), '--plan-sha256', plan_pin,
             '--batch', str(batch), '--batch-sha256', batch_pin,
             '--workbench', str(desk), '--workbench-sha256', desk_pin,
             '--timeline-index', str(index), '--timeline-index-sha256', index_pin,
             '--timeline-bundle', str(source_bundle), '--timeline-bundle-sha256', source_pin,
             '--kind', 'packet', '--kind', 'transition', '--transition-change', 'changed',
             '--max-pages', '2', '--confirm-local']
    for descriptor, digest in zip(descriptors, pins):
        flags.extend(['--descriptor', str(descriptor), '--descriptor-sha256', digest])
    assert author.main(['preview', *flags]) == 0
    digest = capsys.readouterr().out.strip()
    assert author.main(['preview', *flags, '--show-private-json']) == 0
    result = json.loads(capsys.readouterr().out)
    assert result['plan_bytes_sha256'] == digest
    target = tmp_path / 'cli-plan.json'
    output = ['--output', str(target), '--context-plan-sha256', digest]
    assert author.main(['export', *flags, *output]) == 0
    assert capsys.readouterr().out.strip() == digest
    assert author.main(['verify', *flags, *output]) == 0
    assert capsys.readouterr().out.strip() == digest
    assert bundle.preview(*args, target, digest, confirmed=True) == result['projected_bundle']
