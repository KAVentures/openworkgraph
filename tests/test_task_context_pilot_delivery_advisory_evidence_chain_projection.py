"""Independent cumulative coverage accounting over pure verified-stage material."""
from copy import deepcopy

import pytest

from evals import task_context_pilot_delivery_advisory_evidence_bundle_projection as packing
from evals import task_context_pilot_delivery_advisory_evidence_chain_projection as chain
from evals import task_context_pilot_delivery_advisory_evidence_projection as evidence
from test_task_context_pilot_delivery_advisory_evidence_projection import source, PIN, REPORT

SIZES = [2000, 3000, 4000]


def stage(source, entries, pages):
    plan = packing.plan(entries, max_pages=pages)
    files, receipt = packing.build(*source, PIN, REPORT, plan)
    return plan, files, receipt


def next_entries(receipt):
    return [packing.entry(row['query'], row['resume_cursor'])
            for row in receipt['queries']
            if row['disposition'] not in chain.COMPLETE]


@pytest.fixture
def stages(source):
    first = stage(source, [
        packing.entry(evidence.query('packet', max_rows=1)),
        packing.entry(evidence.query('round', max_rows=1)),
        packing.entry(evidence.query('transition', max_rows=1)),
    ], 3)
    second = stage(source, next_entries(first[2]), 5)
    third = stage(source, next_entries(second[2]), 48)
    return [first, second, third]


def test_complete_contiguous_chain(stages):
    report = chain.project(stages, PIN, REPORT, SIZES)
    assert report['stage_count'] == 3
    assert report['all_query_populations_included']
    assert report['all_queries_complete_from_original_starts']
    assert [row['returned_rows'] for row in report['queries']] == [6, 4, 4]
    assert [row['remaining_matching_rows'] for row in report['queries']] == [0, 0, 0]
    assert report['page_count'] == 14
    assert report['serialization_measurement']['verified_source_status_report_bytes'] == 9000
    assert report['serialization_measurement']['emitted_total_context_bytes'] == sum(
        len(raw) for _, files, _ in stages for raw in files.values())
    assert report['serialization_measurement']['emitted_context_page_bytes'] == sum(
        receipt['page_file_bytes'] for _, _, receipt in stages)
    assert not report['serialization_measurement']['token_usage_measured']
    assert not report['serialization_measurement']['semantic_equivalence_established']
    assert not report['prior_context_consumption_verified']
    assert not report['external_distribution_authorized']
    assert not report['execution_authorized']
    assert report['resolved_original_action_count'] == 0
    assert chain.project(stages, PIN, REPORT, SIZES) == report


def test_partial_chain_retains_remaining_query_offsets(stages):
    report = chain.project(stages[:1], PIN, REPORT, SIZES)
    assert report['stage_count'] == 1
    assert not report['all_query_populations_included']
    assert not report['all_queries_complete_from_original_starts']
    for row, expected in zip(report['queries'], [5, 3, 3]):
        assert row['remaining_matching_rows'] == expected
        assert row['resume_cursor']['offset'] == 1
        assert row['disposition'] == 'partial_chain'


def test_initial_cursor_omission_never_disappears(source):
    query = evidence.query('packet', max_rows=1)
    first = evidence.page(*source, PIN, REPORT, query)
    initial = stage(source, [packing.entry(query, first['next_cursor'])], 2)
    last = stage(source, next_entries(initial[2]), 48)
    report = chain.project([initial, last], PIN, REPORT, SIZES)
    row = report['queries'][0]
    assert row['initial_rows_not_included'] == 1
    assert row['returned_rows'] == 5
    assert row['remaining_matching_rows'] == 0
    assert row['disposition'] == 'complete_from_original_cursor'
    assert report['all_queries_complete_from_original_starts']
    assert not report['all_query_populations_included']


def test_unemitted_query_remains_in_original_order(source):
    first = stage(source, [
        packing.entry(evidence.query('transition', first_snapshot=1, last_snapshot=1)),
        packing.entry(evidence.query('packet', max_rows=1)),
    ], 1)
    second = stage(source, next_entries(first[2]), 48)
    report = chain.project([first, second], PIN, REPORT, SIZES)
    empty, packet = report['queries']
    assert empty['matching_rows'] == empty['returned_rows'] == 0
    assert empty['page_count'] == 1
    assert packet['stages'][0]['disposition'] == 'not_emitted'
    assert packet['stages'][1]['stage_query_number'] == 1
    assert packet['original_query_number'] == 2
    assert packet['returned_rows'] == 6
    assert report['all_query_populations_included']


@pytest.mark.parametrize('fault', ['skip_stage', 'reverse_stages', 'repeat_stage'])
def test_noncontiguous_or_duplicate_stages_refused(stages, fault):
    if fault == 'skip_stage':
        invalid = [stages[0], stages[2]]
    elif fault == 'reverse_stages':
        invalid = list(reversed(stages))
    else:
        invalid = [stages[0], stages[0]]
    with pytest.raises(ValueError):
        chain.project(invalid, PIN, REPORT, SIZES)


@pytest.mark.parametrize('fault', ['skip_row', 'repeat_row', 'drop_query', 'reorder_queries', 'change_query'])
def test_valid_but_incorrect_continuation_plan_refused(source, stages, fault):
    entries = next_entries(stages[0][2])
    if fault == 'skip_row':
        entries[0]['start_cursor']['offset'] += 1
    elif fault == 'repeat_row':
        entries[0]['start_cursor'] = None
    elif fault == 'drop_query':
        entries.pop()
    elif fault == 'reorder_queries':
        entries.reverse()
    else:
        entries[0] = packing.entry(evidence.query('packet', max_rows=2))
    wrong = stage(source, entries, 48)
    with pytest.raises(ValueError):
        chain.project([stages[0], wrong], PIN, REPORT, SIZES)


@pytest.mark.parametrize('fault', ['receipt_bytes', 'page_bytes', 'extra_file', 'receipt_pin',
                                  'plan_pin', 'source_pin', 'page_order', 'budget'])
def test_stage_custody_and_accounting_checks(stages, fault):
    invalid = deepcopy(stages)
    plan, files, receipt = invalid[0]
    if fault == 'receipt_bytes':
        files[packing.RECEIPT] += b' '
    elif fault == 'page_bytes':
        files['page-001.json'] += b' '
    elif fault == 'extra_file':
        files['extra.json'] = b'{}'
    elif fault == 'receipt_pin':
        receipt[packing.PIN] = '0' * 64
    elif fault == 'plan_pin':
        plan['max_pages'] += 1
    elif fault == 'source_pin':
        receipt['timeline_bundle_sha256'] = '0' * 64
    elif fault == 'page_order':
        receipt['pages'].reverse()
    else:
        receipt['max_total_bytes'] = 1
    with pytest.raises(ValueError):
        chain.project(invalid, PIN, REPORT, SIZES)


def test_no_stage_after_completion(source):
    query = evidence.query('packet')
    first = stage(source, [packing.entry(query)], 48)
    second = stage(source, [packing.entry(evidence.query('round'))], 48)
    with pytest.raises(ValueError):
        chain.project([first, second], PIN, REPORT, SIZES)


@pytest.mark.parametrize('sizes', [[], [0, 2, 3], [True, 2, 3], [1, 2]])
def test_source_measurement_population_required(stages, sizes):
    with pytest.raises(ValueError):
        chain.project(stages, PIN, REPORT, sizes)


def test_projection_does_not_mutate_stages(stages):
    before = deepcopy(stages)
    chain.project(stages, PIN, REPORT, SIZES)
    assert stages == before


def test_recomputed_receipt_pin_cannot_hide_overlap(stages):
    invalid = deepcopy(stages)
    plan, files, receipt = invalid[1]
    ref = receipt['pages'][0]
    ref['rows_before_page'] -= 1
    receipt[packing.PIN] = evidence.digest(
        {key: value for key, value in receipt.items() if key != packing.PIN})
    files[packing.RECEIPT] = evidence.canonical(receipt)
    with pytest.raises(ValueError):
        chain.project(invalid, PIN, REPORT, SIZES)
