"""Reconcile an explicitly ordered chain of verified context bundles.

All stage material must already have been recomputed from one verified
source timeline. This projection proves categorical range accounting,
not the receipt, reading or use of any context by an external model.
"""
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_evidence_bundle_projection as packing
from . import task_context_pilot_delivery_advisory_evidence_projection as evidence

FORMAT = 'openworkgraph.delivery-advisory-evidence-chain.v1'
PIN = 'advisory_evidence_chain_sha256'
MAX_STAGES = 12
COMPLETE = ('complete_matching_population', 'complete_from_declared_cursor')
INCOMPLETE = ('not_emitted', 'partial_budget_limited')
require = evidence._require


def _initial(plan, receipt):
    states = []
    for ordinal, (entry, coverage) in enumerate(zip(plan['queries'], receipt['queries']), 1):
        cursor = entry['start_cursor']
        start = 0 if cursor is None else cursor['offset']
        require(coverage['query_number'] == ordinal
                and coverage['query_sha256'] == evidence.digest(entry['query'])
                and coverage['query'] == entry['query']
                and coverage['start_cursor'] == cursor
                and coverage['rows_before_start_not_included'] == start,
                'Initial context query population differs')
        states.append({
            'original_query_number': ordinal,
            'query': deepcopy(entry['query']),
            'query_sha256': coverage['query_sha256'],
            'initial_start_cursor': deepcopy(cursor),
            'initial_rows_not_included': start,
            'matching_rows': coverage['matching_rows'],
            'excluded_by_filters': coverage['excluded_by_filters'],
            'total_rows_before_filters': coverage['total_rows_before_filters'],
            'next_cursor': deepcopy(cursor),
            'returned_rows': 0,
            'page_count': 0,
            'page_file_bytes': 0,
            'stages': [],
            'done': False,
        })
    return states


def _expected_active(states):
    return [state for state in states if not state['done']]


def _validate_stage(plan, files, receipt, bundle_pin, report_pin):
    """Check exact canonical bytes and file references before projecting ranges."""
    packing.validate(plan)
    require(receipt['format'] == packing.FORMAT
            and receipt['timeline_bundle_sha256'] == bundle_pin
            and receipt['timeline_report_sha256'] == report_pin
            and receipt['plan_sha256'] == evidence.digest(plan),
            'Context stage source or plan differs')
    require(receipt['max_pages'] == plan['max_pages']
            and receipt['max_total_bytes'] == plan['max_total_bytes']
            and receipt['query_count'] == len(plan['queries']) == len(receipt['queries'])
            and receipt['page_count'] == len(receipt['pages']) <= plan['max_pages'],
            'Context stage population or budget differs')
    require(evidence.digest({k: v for k, v in receipt.items() if k != packing.PIN})
            == receipt[packing.PIN], 'Context stage receipt digest differs')
    require(files.get(packing.RECEIPT) == evidence.canonical(receipt),
            'Context stage receipt bytes differ')
    names = [row['file'] for row in receipt['pages']]
    require(names == ['page-' + str(n).zfill(3) + '.json' for n in range(1, len(names) + 1)]
            and set(files) == {packing.RECEIPT, *names},
            'Context stage file population differs')
    total = sum(len(raw) for raw in files.values())
    require(total <= plan['max_total_bytes']
            and receipt['page_file_bytes'] == sum(len(files[name]) for name in names),
            'Context stage byte accounting differs')
    for row in receipt['pages']:
        raw = files[row['file']]
        require(len(raw) == row['file_bytes']
                and evidence.hashlib.sha256(raw).hexdigest() == row['file_bytes_sha256'],
                'Context stage page byte reference differs')
        require(type(row['query_number']) is int
                and 1 <= row['query_number'] <= len(plan['queries']),
                'Context stage page query ordinal differs')
    return total


def _consume(state, entry, coverage, refs, stage_number, query_number):
    require(not state['done']
            and entry['query'] == state['query']
            and entry['start_cursor'] == state['next_cursor']
            and coverage['query_number'] == query_number
            and coverage['query'] == state['query']
            and coverage['query_sha256'] == state['query_sha256']
            and coverage['start_cursor'] == state['next_cursor'],
            'Continuation query or start cursor differs')
    for field in ('matching_rows', 'excluded_by_filters', 'total_rows_before_filters'):
        require(coverage[field] == state[field], 'Continuation query population changed')
    offset = state['initial_rows_not_included'] + state['returned_rows']
    count = coverage['returned_rows']
    remaining = coverage['remaining_matching_rows']
    require(type(count) is int and count >= 0
            and type(remaining) is int and remaining >= 0
            and coverage['rows_before_start_not_included'] == offset
            and offset + count + remaining == state['matching_rows'],
            'Continuation query row accounting differs')
    require(coverage['page_count'] == len(refs)
            and coverage['page_files'] == [ref['file'] for ref in refs],
            'Continuation query page population differs')
    next_offset = offset
    for ref in refs:
        require(ref['rows_before_page'] == next_offset
                and type(ref['returned_rows']) is int and ref['returned_rows'] >= 0,
                'Continuation page ranges overlap or omit rows')
        next_offset += ref['returned_rows']
    require(next_offset == offset + count, 'Continuation page range total differs')
    disposition = coverage['disposition']
    cursor = coverage['resume_cursor']
    require(disposition in (*COMPLETE, *INCOMPLETE), 'Unknown continuation disposition')
    if disposition == 'not_emitted':
        require(not refs and count == 0 and cursor == entry['start_cursor'],
                'Unemitted continuation changed its start position')
    elif disposition == 'partial_budget_limited':
        require(bool(refs) and count > 0 and remaining > 0
                and isinstance(cursor, dict)
                and cursor['offset'] == next_offset
                and cursor['query_sha256'] == state['query_sha256'],
                'Partial continuation cursor differs')
    else:
        require(bool(refs) and remaining == 0 and cursor is None
                and disposition == ('complete_matching_population' if offset == 0
                                    else 'complete_from_declared_cursor'),
                'Completed continuation coverage differs')
    state['next_cursor'] = deepcopy(cursor)
    state['returned_rows'] += count
    state['page_count'] += len(refs)
    state['page_file_bytes'] += sum(ref['file_bytes'] for ref in refs)
    state['done'] = disposition in COMPLETE
    state['stages'].append({
        'stage_number': stage_number,
        'stage_query_number': query_number,
        'rows_before_stage': offset,
        'returned_rows': count,
        'remaining_matching_rows': remaining,
        'page_count': len(refs),
        'disposition': disposition,
    })


def _summary(state):
    remaining = state['matching_rows'] - state['initial_rows_not_included'] - state['returned_rows']
    require(remaining >= 0, 'Cumulative query row accounting differs')
    if state['done']:
        disposition = ('complete_matching_population' if state['initial_rows_not_included'] == 0
                       else 'complete_from_original_cursor')
    elif state['page_count']:
        disposition = 'partial_chain'
    else:
        disposition = 'not_emitted'
    return {
        'original_query_number': state['original_query_number'],
        'query': state['query'],
        'query_sha256': state['query_sha256'],
        'initial_start_cursor': state['initial_start_cursor'],
        'resume_cursor': state['next_cursor'],
        'disposition': disposition,
        'total_rows_before_filters': state['total_rows_before_filters'],
        'matching_rows': state['matching_rows'],
        'excluded_by_filters': state['excluded_by_filters'],
        'initial_rows_not_included': state['initial_rows_not_included'],
        'returned_rows': state['returned_rows'],
        'remaining_matching_rows': remaining,
        'page_count': state['page_count'],
        'page_file_bytes': state['page_file_bytes'],
        'stages': state['stages'],
    }


def project(stages, bundle_pin, report_pin, source_report_bytes):
    """Reconcile verified (plan, files, receipt) stages in explicit order."""
    require(isinstance(stages, list) and 1 <= len(stages) <= MAX_STAGES,
            'Explicit bounded context stage population required')
    require(evidence._pin(bundle_pin) and evidence._pin(report_pin)
            and isinstance(source_report_bytes, list) and bool(source_report_bytes)
            and all(type(n) is int and n > 0 for n in source_report_bytes),
            'Exact verified source report sizes required')
    stage_rows = []
    states = None
    seen = set()
    for stage_number, (plan, files, receipt) in enumerate(stages, 1):
        total = _validate_stage(plan, files, receipt, bundle_pin, report_pin)
        # Repeated identical zero-progress stages are not independent coverage.
        pin = receipt[packing.PIN]
        require(pin not in seen, 'Duplicate exact context stage')
        seen.add(pin)
        require(receipt['source_snapshot_count'] == len(source_report_bytes),
                'Context source snapshot population differs')
        if states is None:
            states = _initial(plan, receipt)
        active = _expected_active(states)
        require(bool(active) and len(active) == len(plan['queries']),
                'Continuation must contain exactly the incomplete original queries')
        for query_number, (state, entry, coverage) in enumerate(
                zip(active, plan['queries'], receipt['queries']), 1):
            refs = [row for row in receipt['pages'] if row['query_number'] == query_number]
            _consume(state, entry, coverage, refs, stage_number, query_number)
        stage_rows.append({
            'stage_number': stage_number,
            'context_plan_sha256': receipt['plan_sha256'],
            'context_bundle_sha256': pin,
            'query_count': receipt['query_count'],
            'page_count': receipt['page_count'],
            'page_file_bytes': receipt['page_file_bytes'],
            'receipt_file_bytes': len(files[packing.RECEIPT]),
            'total_serialized_bytes': total,
            'queries_remaining_after_stage': len(_expected_active(states)),
        })
    queries = [_summary(state) for state in states]
    page_count = sum(row['page_count'] for row in stage_rows)
    page_bytes = sum(row['page_file_bytes'] for row in stage_rows)
    receipt_bytes = sum(row['receipt_file_bytes'] for row in stage_rows)
    total_bytes = sum(row['total_serialized_bytes'] for row in stage_rows)
    require(page_count == sum(row['page_count'] for row in queries)
            and page_bytes == sum(row['page_file_bytes'] for row in queries)
            and total_bytes == page_bytes + receipt_bytes,
            'Cumulative context byte or page accounting differs')
    result = {
        'format': FORMAT,
        'timeline_bundle_sha256': bundle_pin,
        'timeline_report_sha256': report_pin,
        'stage_count': len(stage_rows),
        'original_query_count': len(queries),
        'page_count': page_count,
        'all_query_populations_included': all(
            row['disposition'] == 'complete_matching_population' for row in queries),
        'all_queries_complete_from_original_starts': all(state['done'] for state in states),
        'stages': stage_rows,
        'queries': queries,
        'serialization_measurement': {
            'verified_source_status_report_count': len(source_report_bytes),
            'verified_source_status_report_bytes': sum(source_report_bytes),
            'emitted_context_page_bytes': page_bytes,
            'emitted_context_receipt_bytes': receipt_bytes,
            'emitted_total_context_bytes': total_bytes,
            'token_usage_measured': False,
            'semantic_equivalence_established': False,
        },
        'chronology_independently_verified': False,
        'historical_completeness_verified': False,
        'prior_context_consumption_verified': False,
        'provider_delivery_verified': False,
        'semantic_advice_verified': False,
        'external_distribution_authorized': False,
        'execution_authorized': False,
        'resolved_original_action_count': 0,
        'interpretation': (
            'Coverage applies only to original declared categorical query populations. '
            'Serialized byte measurements compare different representations, not '
            'equivalent raw evidence, measured model tokens, costs or outcome quality. '
            'Query populations can overlap; context creation does not prove receipt or use.'),
    }
    result[PIN] = evidence.digest(result)
    return result
