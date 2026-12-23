"""Plan several bounded evidence queries against one verified timeline.

Pure deterministic packing, without filesystem access or provider invocation.
A bundle is a private context artifact, not a deployment or export approval.
"""
from copy import deepcopy

from . import task_context_pilot_delivery_advisory_evidence_projection as evidence
from . import task_context_pilot_replay as replay

PLAN = 'openworkgraph.delivery-advisory-evidence-bundle-plan.v1'
FORMAT = 'openworkgraph.delivery-advisory-evidence-bundle.v1'
PIN = 'advisory_evidence_bundle_sha256'
RECEIPT = 'context-receipt.json'
MAX_QUERIES = 8
MAX_PAGES = 48
MIN_TOTAL_BYTES = 8192
MAX_TOTAL_BYTES = 512 * 1024
MAX_PLAN_BYTES = 64 * 1024
PLAN_KEYS = ('format', 'queries', 'max_pages', 'max_total_bytes')
QUERY_KEYS = ('query', 'start_cursor')
require = evidence._require


def plan(queries, *, max_pages=12, max_total_bytes=128 * 1024):
    """Build an explicit plan; a missing start cursor means the first page."""
    require(isinstance(queries, (list, tuple)), 'Explicit query population required')
    result = {
        'format': PLAN, 'queries': deepcopy(list(queries)),
        'max_pages': max_pages, 'max_total_bytes': max_total_bytes,
    }
    validate(result)
    return result


def entry(query, start_cursor=None):
    evidence._query(query)
    if start_cursor is not None:
        evidence._exact(start_cursor, evidence.CURSOR_KEYS, 'Unexpected start cursor fields')
    return {'query': deepcopy(query), 'start_cursor': deepcopy(start_cursor)}


def validate(value):
    evidence._exact(value, PLAN_KEYS, 'Unexpected context bundle plan fields')
    require(value['format'] == PLAN, 'Unsupported context bundle plan format')
    queries = value['queries']
    require(isinstance(queries, list) and 1 <= len(queries) <= MAX_QUERIES,
            'Explicit bounded nonempty query population required')
    require(evidence._integer(value['max_pages'], 1, MAX_PAGES)
            and evidence._integer(value['max_total_bytes'], MIN_TOTAL_BYTES, MAX_TOTAL_BYTES),
            'Context bundle budget outside supported limits')
    seen = set()
    for row in queries:
        evidence._exact(row, QUERY_KEYS, 'Unexpected context query declaration fields')
        query = evidence._query(row['query'])
        pin = evidence.digest(query)
        require(pin not in seen, 'Duplicate exact context query')
        seen.add(pin)
        cursor = row['start_cursor']
        if cursor is not None:
            evidence._exact(cursor, evidence.CURSOR_KEYS, 'Unexpected start cursor fields')
            require(cursor['format'] == evidence.CURSOR
                    and cursor['query_sha256'] == pin
                    and evidence._pin(cursor['timeline_sha256'])
                    and type(cursor['offset']) is int and cursor['offset'] >= 1,
                    'Start cursor does not bind this exact query')
    require(len(evidence.canonical(value)) <= MAX_PLAN_BYTES,
            'Context bundle plan exceeds private byte budget')
    return value


def _initial(query, page):
    coverage = page['coverage']
    return {
        'query': query['query'],
        'query_sha256': page['query_sha256'],
        'start_cursor': query['start_cursor'],
        'next_cursor': query['start_cursor'],
        'total_rows_before_filters': coverage['total_rows_before_filters'],
        'matching_rows': coverage['matching_rows'],
        'excluded_by_filters': coverage['excluded_by_filters'],
        'rows_before_start': coverage['rows_before_page'],
        'returned_rows': 0,
        'pages': [],
        'done': False,
    }


def _advance(state, page, name):
    """Advance exactly one page, refusing gaps or changed query population."""
    coverage = page['coverage']
    require(not state['done'] and page['query_sha256'] == state['query_sha256']
            and page['query'] == state['query'],
            'Context page query correspondence differs')
    for key in ('total_rows_before_filters', 'matching_rows', 'excluded_by_filters'):
        require(coverage[key] == state[key], 'Context page population changed')
    offset = state['rows_before_start'] + state['returned_rows']
    count = coverage['returned_rows']
    require(coverage['rows_before_page'] == offset and count == len(page['rows'])
            and coverage['remaining_matching_rows'] == state['matching_rows'] - offset - count,
            'Context page coverage is not contiguous')
    cursor = page['next_cursor']
    if cursor is not None:
        require(count > 0 and cursor['offset'] == offset + count,
                'Context continuation failed to advance')
    else:
        require(coverage['remaining_matching_rows'] == 0,
                'Context page omitted its required continuation')
    result = deepcopy(state)
    result['next_cursor'] = cursor
    result['returned_rows'] += count
    result['pages'].append(name)
    result['done'] = cursor is None
    return result


def _coverage(state, ordinal):
    if not state['pages']:
        disposition = 'not_emitted'
    elif state['done']:
        disposition = ('complete_matching_population' if state['rows_before_start'] == 0
                       else 'complete_from_declared_cursor')
    else:
        disposition = 'partial_budget_limited'
    remaining = state['matching_rows'] - state['rows_before_start'] - state['returned_rows']
    require(remaining >= 0, 'Context query row accounting differs')
    return {
        'query_number': ordinal,
        'query_sha256': state['query_sha256'],
        'query': state['query'],
        'start_cursor': state['start_cursor'],
        'resume_cursor': state['next_cursor'],
        'disposition': disposition,
        'total_rows_before_filters': state['total_rows_before_filters'],
        'matching_rows': state['matching_rows'],
        'excluded_by_filters': state['excluded_by_filters'],
        'rows_before_start_not_included': state['rows_before_start'],
        'returned_rows': state['returned_rows'],
        'remaining_matching_rows': remaining,
        'page_count': len(state['pages']),
        'page_files': state['pages'],
    }


def _receipt(source, report_pin, bundle_pin, value, states, pages):
    coverage = [_coverage(state, number) for number, state in enumerate(states, 1)]
    refs = []
    for query_number, name, page, raw in pages:
        refs.append({
            'query_number': query_number,
            'file': name,
            'page_sha256': page[evidence.PIN],
            'file_bytes_sha256': evidence.hashlib.sha256(raw).hexdigest(),
            'file_bytes': len(raw),
            'rows_before_page': page['coverage']['rows_before_page'],
            'returned_rows': page['coverage']['returned_rows'],
        })
    result = {
        'format': FORMAT,
        'timeline_bundle_sha256': bundle_pin,
        'timeline_report_sha256': report_pin,
        'plan_sha256': evidence.digest(value),
        'max_pages': value['max_pages'],
        'max_total_bytes': value['max_total_bytes'],
        'source_snapshot_count': source['snapshot_count'],
        'source_packet_count': source['packet_count'],
        'query_count': len(states),
        'page_count': len(refs),
        'page_file_bytes': sum(row['file_bytes'] for row in refs),
        'all_query_populations_included': all(
            row['disposition'] == 'complete_matching_population' for row in coverage),
        'all_queries_complete_from_declared_start': all(state['done'] for state in states),
        'queries': coverage,
        'pages': refs,
        'historical_completeness_verified': False,
        'provider_delivery_verified': False,
        'semantic_advice_verified': False,
        'external_distribution_authorized': False,
        'execution_authorized': False,
        'resolved_original_action_count': 0,
        'interpretation': (
            'Private categorical context only. Query populations may overlap; '
            'counts must not be added as distinct provider attempts. A resume '
            'cursor does not prove receipt of any omitted earlier rows.'),
    }
    result[PIN] = evidence.digest(result)
    return result


@replay.unchanged_sources
def _material(source, report_pin, bundle_pin, value, states, pages):
    receipt = _receipt(source, report_pin, bundle_pin, value, states, pages)
    files = {name: raw for _, name, _, raw in pages}
    files[RECEIPT] = evidence.canonical(receipt)
    return files, receipt


def _size(files):
    return sum(map(len, files.values()))


def build(source, reports, bundle_pin, report_pin, value):
    """Round-robin whole-page packing under exact aggregate byte/file budgets.

    Every query's initial population is computed even if no page fits.
    Unemitted queries and resume cursors are retained in the receipt.
    """
    validate(value)
    states, candidates = [], []
    for row in value['queries']:
        candidate = evidence.page(source, reports, bundle_pin, report_pin,
                                  row['query'], row['start_cursor'])
        states.append(_initial(row, candidate))
        candidates.append(candidate)
    pages = []
    files, receipt = _material(source, report_pin, bundle_pin, value, states, pages)
    require(_size(files) <= value['max_total_bytes'],
            'Context budget cannot contain the complete coverage receipt')
    while len(pages) < value['max_pages']:
        advanced = False
        for position, state in enumerate(states):
            if state['done'] or len(pages) >= value['max_pages']:
                continue
            candidate = candidates[position]
            name = 'page-' + str(len(pages) + 1).zfill(3) + '.json'
            next_state = _advance(state, candidate, name)
            next_states = list(states)
            next_states[position] = next_state
            raw = evidence.canonical(candidate)
            next_pages = [*pages, (position + 1, name, candidate, raw)]
            proposed, next_receipt = _material(
                source, report_pin, bundle_pin, value, next_states, next_pages)
            if _size(proposed) > value['max_total_bytes']:
                continue
            states, pages = next_states, next_pages
            files, receipt = proposed, next_receipt
            advanced = True
            if not next_state['done']:
                candidates[position] = evidence.page(
                    source, reports, bundle_pin, report_pin, next_state['query'],
                    next_state['next_cursor'])
        if not advanced:
            break
    require(len(files) == receipt['page_count'] + 1
            and receipt['page_count'] <= value['max_pages']
            and _size(files) <= value['max_total_bytes'],
            'Context bundle budget accounting differs')
    return files, receipt
