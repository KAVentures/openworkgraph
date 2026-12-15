"""Cumulative mixed context coverage tests on deterministic normalized source material."""
from copy import deepcopy
import json

import pytest

from evals import task_context_pilot_delivery_advisory_evidence_projection as evidence
from evals import task_context_pilot_delivery_advisory_item_compact_projection as compact
from evals import task_context_pilot_delivery_advisory_item_projection as items
from evals import task_context_pilot_delivery_advisory_mixed_context_projection as mixed
from evals import task_context_pilot_delivery_advisory_mixed_chain_projection as chain
from test_task_context_pilot_delivery_advisory_item_projection import corpus, SOURCE_PIN, REPORT_PIN
from test_task_context_pilot_delivery_advisory_mixed_context_projection import full, queries

SIZES = [2000, 3000, 4000]


def build(full, value):
    files, receipt = mixed.build(full, SOURCE_PIN, REPORT_PIN, value)
    return value, files, receipt


@pytest.fixture
def stages(full):
    first = build(full, mixed.plan(queries(), max_pages=3))
    second = build(full, mixed.resume(first[0], first[2], max_pages=4, max_total_bytes=131072))
    third = build(full, mixed.resume(second[0], second[2], max_pages=48, max_total_bytes=131072))
    return [first, second, third]


def project(stages):
    return chain.project(stages, SOURCE_PIN, REPORT_PIN, SIZES)


def resign(stage):
    _, files, receipt = stage
    receipt[mixed.PIN] = evidence.digest({k: v for k, v in receipt.items() if k != mixed.PIN})
    files[mixed.RECEIPT] = evidence.canonical(receipt)


def test_complete_mixed_chain(stages):
    report = project(stages)
    assert report['stage_count'] == 3
    assert report['all_query_populations_included']
    assert report['all_queries_complete_from_original_starts']
    assert [q['unit_kind'] for q in report['queries']] == ['row', 'item_row', 'item_group']
    assert [q['emitted_units'] for q in report['queries']] == [9, 2, 6]
    assert [q['emitted_rows'] for q in report['queries']] == [9, 2, 9]
    assert [q['remaining_rows'] for q in report['queries']] == [0, 0, 0]
    assert report['page_count'] == 17
    assert report['serialization_measurement']['emitted_total_context_bytes'] == sum(
        len(raw) for _, files, _ in stages for raw in files.values())
    assert report['serialization_measurement']['verified_source_status_report_bytes'] == 9000
    assert not report['serialization_measurement']['token_usage_measured']
    assert not report['prior_context_consumption_verified']
    assert not report['external_distribution_authorized']
    assert not report['execution_authorized']
    assert report['resolved_original_action_count'] == 0
    assert project(stages) == report


def test_partial_chain_retains_both_offsets(stages):
    report = project(stages[:1])
    assert not report['all_query_populations_included']
    assert not report['all_queries_complete_from_original_starts']
    for row in report['queries']:
        assert row['emitted_units'] == 1
        assert row['resume_cursor']['offset'] == 1
        assert row['remaining_units'] == row['matching_units'] - 1
        assert row['remaining_rows'] == row['matching_rows'] - row['emitted_rows']
    assert report['queries'][2]['emitted_rows'] == 1


def test_omitted_compact_prefix_never_becomes_coverage(full):
    query = compact.query(items.query('round_item', max_rows=1))
    first = build(full, mixed.plan([mixed.entry(query)], max_pages=2))
    start = first[2]['queries'][0]['resume_cursor']
    resumed = build(full, mixed.plan([mixed.entry(query, start)], max_pages=48))
    report = project([resumed])
    row = report['queries'][0]
    assert row['initial_units_not_included'] == 2
    assert row['initial_rows_not_included'] == first[2]['queries'][0]['emitted_rows']
    assert row['initial_rows_not_included'] > row['initial_units_not_included']
    assert row['disposition'] == 'complete_from_original_cursor'
    assert report['all_queries_complete_from_original_starts']
    assert not report['all_query_populations_included']


@pytest.mark.parametrize('which', ['skip_stage', 'reverse', 'repeat'])
def test_noncontiguous_stages_refused(stages, which):
    invalid = ([stages[0], stages[2]] if which == 'skip_stage'
               else list(reversed(stages)) if which == 'reverse'
               else [stages[0], stages[0]])
    with pytest.raises(ValueError):
        project(invalid)


@pytest.mark.parametrize('fault', ['skip', 'repeat', 'drop', 'reorder', 'change_query'])
def test_valid_wrong_continuation_plan_refused(full, stages, fault):
    first = stages[0]
    value = mixed.resume(first[0], first[2], max_pages=48, max_total_bytes=131072)
    rows = value['queries']
    if fault == 'skip':
        rows[0]['start_cursor']['offset'] += 1
    elif fault == 'repeat':
        rows[0]['start_cursor'] = None
    elif fault == 'drop':
        rows.pop()
    elif fault == 'reorder':
        rows.reverse()
    else:
        rows[0] = mixed.entry(evidence.query('packet', max_rows=2))
    second = build(full, value)
    with pytest.raises(ValueError):
        project([first, second])


@pytest.mark.parametrize('fault', ['receipt_bytes', 'page_bytes', 'extra_file', 'receipt_pin',
                                  'plan_pin', 'source_pin', 'file_order', 'budget'])
def test_stage_exact_custody(stages, fault):
    invalid = deepcopy(stages)
    plan, files, receipt = invalid[0]
    if fault == 'receipt_bytes':
        files[mixed.RECEIPT] += b' '
    elif fault == 'page_bytes':
        files['page-001.json'] += b' '
    elif fault == 'extra_file':
        files['extra.json'] = b'{}'
    elif fault == 'receipt_pin':
        receipt[mixed.PIN] = '0' * 64
    elif fault == 'plan_pin':
        plan['max_pages'] += 1
    elif fault == 'source_pin':
        receipt['timeline_bundle_sha256'] = '0' * 64
    elif fault == 'file_order':
        receipt['pages'].reverse()
    else:
        receipt['max_total_bytes'] = 1
    with pytest.raises(ValueError):
        project(invalid)


@pytest.mark.parametrize('field', ['row_offset', 'unit_offset', 'emitted_rows', 'emitted_units'])
def test_resigned_page_reference_cannot_hide_overlap(stages, field):
    invalid = deepcopy(stages)
    invalid[1][2]['pages'][0][field] += 1
    resign(invalid[1])
    with pytest.raises(ValueError):
        project(invalid)


@pytest.mark.parametrize('field', ['rows_before_start', 'units_before_start', 'emitted_rows',
                                  'matching_rows', 'remaining_units'])
def test_resigned_summary_cannot_hide_population_gap(stages, field):
    invalid = deepcopy(stages)
    invalid[1][2]['queries'][0][field] += 1
    resign(invalid[1])
    with pytest.raises(ValueError):
        project(invalid)


def test_resigned_false_authority_rejected(stages):
    invalid = deepcopy(stages)
    invalid[0][2]['execution_authorized'] = True
    resign(invalid[0])
    with pytest.raises(ValueError):
        project(invalid)


def test_zero_match_query_explicitly_emits_empty_page(full):
    value = mixed.plan([mixed.entry(compact.query(items.query(
        'round_item', first_snapshot=1, last_snapshot=1)))])
    report = project([build(full, value)])
    row = report['queries'][0]
    assert row['matching_units'] == row['matching_rows'] == 0
    assert row['page_count'] == 1
    assert row['disposition'] == 'complete_matching_population'


def test_unemitted_queries_keep_original_order(full):
    value = mixed.plan(queries(), max_pages=1)
    first = build(full, value)
    second = build(full, mixed.resume(value, first[2], max_pages=48, max_total_bytes=131072))
    report = project([first, second])
    assert report['all_query_populations_included']
    for row in report['queries'][1:]:
        assert row['stages'][0]['disposition'] == 'not_emitted'
        assert row['stages'][0]['emitted_rows'] == 0


def test_no_stage_after_completion(full):
    first = build(full, mixed.plan(queries(), max_pages=48))
    second = build(full, mixed.plan([mixed.entry(items.query('original_item'))]))
    with pytest.raises(ValueError):
        project([first, second])


def test_duplicate_json_keys_not_accepted():
    with pytest.raises(ValueError):
        chain._decode(b'{"x":1,"x":2}')
    with pytest.raises(ValueError):
        chain._decode(b'{"x": 1}')
    assert chain._decode(b'{"x":1}') == {'x': 1}


def test_projection_does_not_mutate_stages(stages):
    saved = deepcopy(stages)
    project(stages)
    assert stages == saved
