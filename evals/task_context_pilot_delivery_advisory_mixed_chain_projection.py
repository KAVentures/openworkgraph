"""Reconcile an ordered population of independently verified mixed bundles.

Each stage must be reproduced against the same source by the caller.
This layer independently checks canonical file material, page digests,
query identity, both kinds of offsets and cumulative coverage. It does
not establish recipient consumption, historical completeness or authority.
"""
from copy import deepcopy
from hashlib import sha256
import json

from . import task_context_pilot_delivery_advisory_evidence_projection as evidence
from . import task_context_pilot_delivery_advisory_mixed_context_projection as mixed

FORMAT = 'openworkgraph.delivery-advisory-mixed-context-chain.v1'
PIN = 'advisory_mixed_context_chain_sha256'
MAX_STAGES = 12
COMPLETE = ('complete_matching_population', 'complete_from_declared_cursor')
INCOMPLETE = ('not_emitted', 'partial_budget_limited')
POPULATION = ('total_units', 'matching_units', 'excluded_units',
              'total_rows', 'matching_rows', 'excluded_rows')
FALSE_FIELDS = ('historical_completeness_verified', 'provider_delivery_verified',
                'semantic_advice_verified', 'prior_context_consumption_verified',
                'external_distribution_authorized', 'execution_authorized')
require = evidence._require


def _count(value):
    return type(value) is int and value >= 0


def _decode(raw):
    require(type(raw) is bytes, 'Exact retained page bytes required')
    def pairs(values):
        result = {}
        for key, value in values:
            require(key not in result, 'Duplicate original page key')
            result[key] = value
        return result
    value = json.loads(raw, object_pairs_hook=pairs)
    require(evidence.canonical(value) == raw, 'Original page is not canonical')
    return value


def _false(value, names):
    require(all(value.get(key) is False for key in names)
            and type(value.get('resolved_original_action_count')) is int
            and value['resolved_original_action_count'] == 0,
            'Mixed context cannot establish execution or resolution')


def _stage_material(plan, files, receipt, source_pin, report_pin):
    mixed.validate(plan)
    require(isinstance(files, dict) and isinstance(receipt, dict)
            and receipt['format'] == mixed.FORMAT
            and receipt['timeline_bundle_sha256'] == source_pin
            and receipt['timeline_report_sha256'] == report_pin
            and receipt['plan_sha256'] == evidence.digest(plan),
            'Mixed stage source or plan correspondence differs')
    _false(receipt, FALSE_FIELDS)
    require(evidence._pin(receipt[mixed.PIN])
            and evidence.digest({k: v for k, v in receipt.items() if k != mixed.PIN})
            == receipt[mixed.PIN]
            and files.get(mixed.RECEIPT) == evidence.canonical(receipt),
            'Original mixed stage receipt bytes differ')
    require(receipt['max_pages'] == plan['max_pages']
            and receipt['max_total_bytes'] == plan['max_total_bytes']
            and receipt['query_count'] == len(plan['queries']) == len(receipt['queries'])
            and receipt['page_count'] == len(receipt['pages']) <= plan['max_pages'],
            'Mixed stage population or budget differs')
    expected_names = ['page-' + str(n).zfill(3) + '.json'
                      for n in range(1, receipt['page_count'] + 1)]
    require([ref['file'] for ref in receipt['pages']] == expected_names
            and set(files) == {mixed.RECEIPT, *expected_names}
            and all(type(raw) is bytes for raw in files.values()),
            'Mixed stage file inventory differs')
    page_bytes = sum(len(files[name]) for name in expected_names)
    total_bytes = page_bytes + len(files[mixed.RECEIPT])
    require(receipt['page_file_bytes'] == page_bytes
            and total_bytes <= plan['max_total_bytes'],
            'Mixed stage exact byte budget differs')
    grouped = [[] for _ in plan['queries']]
    for ref in receipt['pages']:
        n = ref['query_number']
        require(type(n) is int and 1 <= n <= len(grouped),
                'Mixed stage query ordinal differs')
        query = plan['queries'][n - 1]['query']
        raw = files[ref['file']]
        require(ref['file_bytes'] == len(raw)
                and ref['file_bytes_sha256'] == sha256(raw).hexdigest(),
                'Mixed stage page byte reference differs')
        page = _decode(raw)
        require(page['timeline_bundle_sha256'] == source_pin
                and page['timeline_report_sha256'] == report_pin,
                'Mixed page source differs')
        _false(page, tuple(key for key in FALSE_FIELDS
                          if key != 'prior_context_consumption_verified'))
        meta = mixed._meta(page, query)
        require(ref['page_format'] == page['format']
                and ref['page_sha256'] == meta['page_sha256']
                and ref['unit_kind'] == meta['unit_kind']
                and ref['unit_offset'] == meta['unit_offset']
                and ref['row_offset'] == meta['row_offset']
                and ref['emitted_units'] == meta['units']
                and ref['emitted_rows'] == meta['rows'],
                'Mixed stage page reference differs from actual canonical page')
        grouped[n - 1].append((ref, page, meta))
    return grouped, page_bytes, total_bytes


def _initial(plan, receipt):
    result = []
    for ordinal, (entry, summary) in enumerate(zip(plan['queries'], receipt['queries']), 1):
        cursor = entry['start_cursor']
        start = cursor['offset'] if cursor else 0
        row_start = summary['rows_before_start']
        unit_kind = mixed._adapter(entry['query'])[4]
        require(summary['query_number'] == ordinal
                and summary['query'] == entry['query']
                and summary['query_sha256'] == evidence.digest(entry['query'])
                and summary['start_cursor'] == cursor
                and summary['unit_kind'] == unit_kind
                and summary['units_before_start'] == start
                and _count(row_start)
                and (row_start >= start if unit_kind == 'item_group' else row_start == start)
                and (start != 0 or row_start == 0)
                and all(_count(summary[key]) for key in POPULATION),
                'Initial mixed query population differs')
        result.append({
            'original_query_number': ordinal, 'query': deepcopy(entry['query']),
            'query_sha256': summary['query_sha256'], 'unit_kind': unit_kind,
            **{key: summary[key] for key in POPULATION},
            'initial_start_cursor': deepcopy(cursor),
            'initial_units_not_included': start, 'initial_rows_not_included': row_start,
            'next_cursor': deepcopy(cursor), 'emitted_units': 0, 'emitted_rows': 0,
            'page_count': 0, 'page_file_bytes': 0, 'done': False, 'stages': [],
        })
    return result


def _consume(state, entry, summary, pages, stage_number, query_number):
    require(not state['done'] and entry['query'] == state['query']
            and entry['start_cursor'] == state['next_cursor']
            and summary['query_number'] == query_number
            and summary['query'] == state['query']
            and summary['query_sha256'] == state['query_sha256']
            and summary['unit_kind'] == state['unit_kind']
            and summary['start_cursor'] == state['next_cursor']
            and all(summary[key] == state[key] for key in POPULATION),
            'Mixed continuation query or population changed')
    unit_offset = state['initial_units_not_included'] + state['emitted_units']
    row_offset = state['initial_rows_not_included'] + state['emitted_rows']
    units, rows = summary['emitted_units'], summary['emitted_rows']
    require(summary['units_before_start'] == unit_offset
            and summary['rows_before_start'] == row_offset
            and all(_count(summary[key]) for key in
                    ('emitted_units', 'emitted_rows', 'remaining_units', 'remaining_rows'))
            and state['matching_units'] == unit_offset + units + summary['remaining_units']
            and state['matching_rows'] == row_offset + rows + summary['remaining_rows']
            and state['total_units'] == state['matching_units'] + state['excluded_units']
            and state['total_rows'] == state['matching_rows'] + state['excluded_rows'],
            'Mixed continuation dual coverage does not reconcile')
    require(summary['page_count'] == len(pages)
            and summary['page_files'] == [ref['file'] for ref, _, _ in pages],
            'Mixed continuation page inventory differs')
    expected_cursor = deepcopy(state['next_cursor'])
    next_unit, next_row = unit_offset, row_offset
    for ref, page, meta in pages:
        require(all(meta[key] == state[key] for key in POPULATION)
                and meta['unit_offset'] == next_unit
                and meta['row_offset'] == next_row
                and (expected_cursor is None and next_unit == 0
                     or expected_cursor is not None
                     and expected_cursor['offset'] == next_unit),
                'Mixed continuation page overlaps or skips original observations')
        next_unit += meta['units']
        next_row += meta['rows']
        expected_cursor = page['next_cursor']
        if page is not pages[-1][1]:
            require(expected_cursor is not None, 'Page emitted after query completion')
    require(next_unit == unit_offset + units and next_row == row_offset + rows
            and summary['resume_cursor'] == expected_cursor,
            'Mixed continuation terminal cursor or totals differ')
    disposition = summary['disposition']
    require(disposition in (*COMPLETE, *INCOMPLETE), 'Unknown mixed query disposition')
    if disposition == 'not_emitted':
        require(not pages and units == rows == 0
                and expected_cursor == state['next_cursor'],
                'Unemitted mixed query changed its starting position')
    elif disposition == 'partial_budget_limited':
        require(bool(pages) and units > 0 and rows > 0
                and summary['remaining_units'] > 0 and summary['remaining_rows'] > 0
                and expected_cursor is not None,
                'Partial mixed continuation did not advance')
    else:
        require(bool(pages) and expected_cursor is None
                and summary['remaining_units'] == summary['remaining_rows'] == 0
                and disposition == ('complete_matching_population' if unit_offset == 0
                                    else 'complete_from_declared_cursor'),
                'Completed mixed continuation has inconsistent coverage')
    state['next_cursor'] = deepcopy(expected_cursor)
    state['emitted_units'] += units
    state['emitted_rows'] += rows
    state['page_count'] += len(pages)
    state['page_file_bytes'] += sum(ref['file_bytes'] for ref, _, _ in pages)
    state['done'] = disposition in COMPLETE
    state['stages'].append({
        'stage_number': stage_number, 'stage_query_number': query_number,
        'units_before_stage': unit_offset, 'rows_before_stage': row_offset,
        'emitted_units': units, 'emitted_rows': rows,
        'remaining_units': summary['remaining_units'], 'remaining_rows': summary['remaining_rows'],
        'page_count': len(pages), 'disposition': disposition,
    })


def _summary(state):
    result = {key: deepcopy(state[key]) for key in (
        'original_query_number', 'query', 'query_sha256', 'unit_kind', *POPULATION,
        'initial_start_cursor', 'initial_units_not_included', 'initial_rows_not_included',
        'emitted_units', 'emitted_rows', 'page_count', 'page_file_bytes', 'stages')}
    result['resume_cursor'] = deepcopy(state['next_cursor'])
    for plural in ('units', 'rows'):
        result['remaining_' + plural] = (state['matching_' + plural]
                                          - state['initial_' + plural + '_not_included']
                                          - state['emitted_' + plural])
        require(result['remaining_' + plural] >= 0, 'Cumulative mixed coverage differs')
    result['disposition'] = (
        'complete_from_original_cursor' if state['done'] and state['initial_units_not_included']
        else 'complete_matching_population' if state['done']
        else 'partial_chain' if state['page_count'] else 'not_emitted')
    return result


def project(stages, source_pin, report_pin, source_report_bytes):
    """Project exact mixed coverage across one to twelve verified stages."""
    require(isinstance(stages, list) and 1 <= len(stages) <= MAX_STAGES
            and evidence._pin(source_pin) and evidence._pin(report_pin)
            and isinstance(source_report_bytes, list)
            and 2 <= len(source_report_bytes) <= evidence.MAX_SNAPSHOTS
            and all(type(n) is int and n > 0 for n in source_report_bytes),
            'Explicit bounded mixed stage and source measurement required')
    states = None
    seen = set()
    stage_rows = []
    for number, (plan, files, receipt) in enumerate(stages, 1):
        grouped, page_bytes, total = _stage_material(plan, files, receipt, source_pin, report_pin)
        pin = receipt[mixed.PIN]
        require(pin not in seen, 'Duplicate exact mixed context stage')
        seen.add(pin)
        if states is None:
            states = _initial(plan, receipt)
        active = [state for state in states if not state['done']]
        require(bool(active) and len(active) == len(plan['queries']),
                'Mixed continuation must retain exactly the incomplete original queries')
        for q, (state, entry, summary, pages) in enumerate(
                zip(active, plan['queries'], receipt['queries'], grouped), 1):
            _consume(state, entry, summary, pages, number, q)
        remaining = sum(not state['done'] for state in states)
        require(receipt['all_queries_complete_from_declared_start'] is (remaining == 0)
                and receipt['all_query_populations_included'] is all(
                    row['disposition'] == 'complete_matching_population' for row in receipt['queries']),
                'Mixed stage completion claims differ from observed coverage')
        stage_rows.append({
            'stage_number': number, 'context_plan_sha256': receipt['plan_sha256'],
            'context_bundle_sha256': pin, 'query_count': receipt['query_count'],
            'page_count': receipt['page_count'], 'page_file_bytes': page_bytes,
            'receipt_file_bytes': len(files[mixed.RECEIPT]), 'total_serialized_bytes': total,
            'queries_remaining_after_stage': remaining,
        })
    queries = [_summary(state) for state in states]
    pages = sum(row['page_count'] for row in stage_rows)
    page_bytes = sum(row['page_file_bytes'] for row in stage_rows)
    receipt_bytes = sum(row['receipt_file_bytes'] for row in stage_rows)
    require(pages == sum(row['page_count'] for row in queries)
            and page_bytes == sum(row['page_file_bytes'] for row in queries),
            'Cumulative mixed page or byte accounting differs')
    result = {
        'format': FORMAT, 'timeline_bundle_sha256': source_pin,
        'timeline_report_sha256': report_pin,
        'stage_count': len(stage_rows), 'original_query_count': len(queries),
        'page_count': pages,
        'all_query_populations_included': all(
            row['disposition'] == 'complete_matching_population' for row in queries),
        'all_queries_complete_from_original_starts': all(state['done'] for state in states),
        'stages': stage_rows, 'queries': queries,
        'serialization_measurement': {
            'verified_source_status_report_count': len(source_report_bytes),
            'verified_source_status_report_bytes': sum(source_report_bytes),
            'emitted_context_page_bytes': page_bytes,
            'emitted_context_receipt_bytes': receipt_bytes,
            'emitted_total_context_bytes': page_bytes + receipt_bytes,
            'token_usage_measured': False, 'semantic_equivalence_established': False,
        },
        'chronology_independently_verified': False,
        **dict.fromkeys(FALSE_FIELDS, False), 'resolved_original_action_count': 0,
        'interpretation': ('Exact ordered retained mixed query coverage only. Units and underlying '
                           'rows are distinct. Populations across queries may overlap. Byte counts '
                           'are not measured provider tokens, costs or equivalent raw evidence.'),
    }
    result[PIN] = evidence.digest(result)
    return result
