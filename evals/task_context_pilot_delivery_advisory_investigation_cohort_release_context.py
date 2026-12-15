"""Pack exact retained release history pages under explicit aggregate budgets.

Each query has its own population and coverage. Different query populations
can overlap; no aggregate count is interpreted as distinct cases. The
filesystem caller independently reproduces original release history custody.
"""
from copy import deepcopy
from hashlib import sha256

from . import task_context_pilot_delivery_advisory_investigation_cohort as cohort
from . import task_context_pilot_delivery_advisory_investigation_cohort_release_query as query
from . import task_context_pilot_delivery_advisory_investigation_pair_delta as pair

PLAN = 'openworkgraph.delivery-advisory-release-context-plan.v1'
FORMAT = 'openworkgraph.delivery-advisory-release-context-bundle.v1'
PIN = 'advisory_release_context_bundle_sha256'
RECEIPT = 'release-context-receipt.json'
MAX_QUERIES = 8
MAX_PAGES = 48
MIN_TOTAL_BYTES = 8192
MAX_TOTAL_BYTES = 512 * 1024
MAX_PLAN_BYTES = 64 * 1024
PLAN_KEYS = ('format', 'queries', 'max_pages', 'max_total_bytes')
ENTRY_KEYS = ('query', 'start_cursor')
CURSOR_KEYS = ('format', 'release_history_sha256', 'query_sha256', 'offset')
DISPOSITIONS = ('not_emitted', 'partial_budget_limited',
                'complete_from_declared_cursor', 'complete_matching_population')
require = cohort.require
digest = cohort.digest
canonical = cohort.canonical
exact = cohort.exact


def entry(value, cursor=None):
    query.validate(value)
    if cursor is not None:
        exact(cursor, CURSOR_KEYS)
        require(cursor['format'] == query.CURSOR and pair.pin(cursor['release_history_sha256'])
                and cursor['query_sha256'] == digest(value),
                'Start cursor does not bind exact release history query')
        pair.integer(cursor['offset'], 1, cohort.MAX_CASES * query.history.MAX_RELEASES)
    return {'query': deepcopy(value), 'start_cursor': deepcopy(cursor)}


def plan(entries, *, max_pages=12, max_total_bytes=128 * 1024):
    require(isinstance(entries, (list, tuple)), 'Explicit release context query population required')
    result = {'format': PLAN, 'queries': deepcopy(list(entries)),
              'max_pages': max_pages, 'max_total_bytes': max_total_bytes}
    validate(result)
    return result


def validate(value):
    exact(value, PLAN_KEYS)
    require(value['format'] == PLAN and isinstance(value['queries'], list)
            and 1 <= len(value['queries']) <= MAX_QUERIES,
            'Explicit bounded release context query population required')
    pair.integer(value['max_pages'], 1, MAX_PAGES)
    pair.integer(value['max_total_bytes'], MIN_TOTAL_BYTES, MAX_TOTAL_BYTES)
    seen = set()
    for row in value['queries']:
        exact(row, ENTRY_KEYS)
        entry(row['query'], row['start_cursor'])
        key = digest(row['query'])
        require(key not in seen, 'Duplicate exact release context query')
        seen.add(key)
    require(len(canonical(value)) <= MAX_PLAN_BYTES, 'Release context plan exceeds byte budget')
    return value


def _initial(report, source_pin, scope, entry):
    value, cursor = entry['query'], entry['start_cursor']
    prepared = query._prepare(report, scope, value)
    _, first, last, total, matches = prepared
    matching = len(matches)
    query_pin = digest(value)
    offset = 0
    if cursor is not None:
        offset = pair.integer(cursor['offset'], 1, matching - 1)
        require(cursor == query._cursor(source_pin, query_pin, offset),
                'Start cursor does not bind exact retained release history and query')
    return prepared, {
        'query': deepcopy(value), 'query_sha256': query_pin,
        'effective_release_range': [first, last],
        'total_rows_before_filters': total, 'matching_rows': matching,
        'excluded_by_filters': total - matching, 'rows_before_start': offset,
        'emitted_rows': 0, 'start_cursor': deepcopy(cursor),
        'resume_cursor': deepcopy(cursor), 'page_files': [], 'done': False,
    }


def _meta(page, source_pin, state):
    require(page['format'] == query.FORMAT
            and page['release_history_sha256'] == source_pin
            and page['query'] == state['query']
            and page['query_sha256'] == state['query_sha256']
            and page['effective_release_range'] == state['effective_release_range']
            and pair.pin(page[query.PIN])
            and digest({key: value for key, value in page.items() if key != query.PIN}) == page[query.PIN]
            and all(page.get(key) is False for key in
                    (*cohort.FALSE_FIELDS, 'case_independence_verified', 'chronological_order_verified'))
            and type(page.get('resolved_original_action_count')) is int
            and page['resolved_original_action_count'] == 0,
            'Original page identity or safety boundary differs')
    coverage = page['coverage']
    keys = ('total_rows_before_filters', 'matching_rows', 'excluded_by_filters',
            'rows_before_page', 'returned_rows', 'remaining_matching_rows')
    require(all(type(coverage[key]) is int and coverage[key] >= 0 for key in keys)
            and all(coverage[key] == state[key] for key in keys[:3])
            and coverage['rows_before_page'] == state['rows_before_start'] + state['emitted_rows']
            and coverage['returned_rows'] == len(page['rows'])
            and coverage['returned_rows'] <= state['query']['max_rows']
            and coverage['matching_rows'] == coverage['rows_before_page']
                + coverage['returned_rows'] + coverage['remaining_matching_rows']
            and coverage['all_matching_rows_on_this_page'] is (
                coverage['rows_before_page'] == 0 and coverage['remaining_matching_rows'] == 0),
            'Original page coverage does not reconcile with query continuation')
    remaining = coverage['remaining_matching_rows']
    expected_cursor = query._cursor(source_pin, state['query_sha256'],
                                    coverage['rows_before_page'] + coverage['returned_rows']) if remaining else None
    require(page['next_cursor'] == expected_cursor
            and (not remaining or coverage['returned_rows'] > 0),
            'Original page continuation does not advance exactly')
    raw = canonical(page)
    require(len(raw) <= state['query']['max_bytes'], 'Original page exceeds its declared byte budget')
    return raw, coverage['rows_before_page'], coverage['returned_rows']


def _advance(state, page, name, source_pin):
    require(not state['done'], 'Completed query cannot emit another page')
    raw, offset, count = _meta(page, source_pin, state)
    advanced = deepcopy(state)
    advanced['emitted_rows'] += count
    advanced['resume_cursor'] = deepcopy(page['next_cursor'])
    advanced['done'] = page['next_cursor'] is None
    advanced['page_files'].append(name)
    return advanced, {
        'file': name, 'page_sha256': page[query.PIN],
        'file_bytes_sha256': sha256(raw).hexdigest(), 'file_bytes': len(raw),
        'row_offset': offset, 'emitted_rows': count,
    }, raw


def _coverage(state, ordinal):
    remaining = state['matching_rows'] - state['rows_before_start'] - state['emitted_rows']
    require(remaining >= 0 and (not state['done'] or remaining == 0),
            'Original query continuation population differs')
    disposition = ('not_emitted' if not state['page_files'] else
                   'partial_budget_limited' if not state['done'] else
                   'complete_from_declared_cursor' if state['rows_before_start'] else
                   'complete_matching_population')
    return {
        'query_number': ordinal, **{key: deepcopy(state[key]) for key in state if key != 'done'},
        'disposition': disposition, 'remaining_rows': remaining,
        'page_count': len(state['page_files']),
    }


def _receipt(report, source_pin, value, states, refs):
    queries = [_coverage(state, n) for n, state in enumerate(states, 1)]
    body = {
        'format': FORMAT, 'release_history_sha256': source_pin,
        'cohort_specification_sha256': report['cohort_specification_sha256'],
        'plan_sha256': digest(value), 'max_pages': value['max_pages'],
        'max_total_bytes': value['max_total_bytes'], 'query_count': len(queries),
        'page_count': len(refs), 'page_file_bytes': sum(row['file_bytes'] for row in refs),
        'all_query_populations_included': all(
            row['disposition'] == 'complete_matching_population' for row in queries),
        'all_queries_complete_from_declared_start': all(state['done'] for state in states),
        'any_page_emitted': bool(refs), 'queries': queries, 'pages': deepcopy(refs),
        **dict.fromkeys(cohort.FALSE_FIELDS, False),
        'case_independence_verified': False, 'chronological_order_verified': False,
        'prior_context_consumption_verified': False, 'resolved_original_action_count': 0,
        'interpretation': ('Query populations may overlap. Do not sum returned rows as distinct '
                           'cases, releases or successful implementations. A not-emitted query '
                           'retains its starting cursor. No distribution or execution is authorized.'),
    }
    body[PIN] = digest(body)
    return body


def _size(receipt):
    return receipt['page_file_bytes'] + len(canonical(receipt))


def build(report, source_pin, value):
    """Pack whole canonical query pages in deterministic round-robin order.

    The history is checked once and each query inventory is prepared once.
    A page that does not fit the aggregate budget is skipped without changing
    its query or cursor. Other smaller pages may still fit. A zero-page
    bundle is explicit, never represented as a complete retrieval.
    """
    validate(value)
    scope = query._source(report, source_pin)
    material = [_initial(report, source_pin, scope, row) for row in value['queries']]
    prepared = [row[0] for row in material]
    states = [row[1] for row in material]
    files, refs = {}, []
    receipt = _receipt(report, source_pin, value, states, refs)
    require(_size(receipt) <= value['max_total_bytes'], 'Release context receipt exceeds aggregate byte budget')
    while len(refs) < value['max_pages']:
        advanced = False
        for index, state in enumerate(states):
            if state['done'] or len(refs) >= value['max_pages']:
                continue
            page = query._prepared_page(report, source_pin, state['query'],
                                        prepared[index], state['resume_cursor'])
            name = 'page-' + str(len(refs) + 1).zfill(3) + '.json'
            next_state, ref, raw = _advance(state, page, name, source_pin)
            ref['query_number'] = index + 1
            candidate_states = list(states)
            candidate_states[index] = next_state
            candidate_refs = [*refs, ref]
            candidate = _receipt(report, source_pin, value, candidate_states, candidate_refs)
            if _size(candidate) > value['max_total_bytes']:
                continue
            states, refs, receipt = candidate_states, candidate_refs, candidate
            files[name] = raw
            advanced = True
        if not advanced:
            break
    files[RECEIPT] = canonical(receipt)
    require(sum(map(len, files.values())) == _size(receipt) <= value['max_total_bytes']
            and len(files) == receipt['page_count'] + 1,
            'Release context exact byte inventory differs')
    return files, receipt


def resume(report, source_pin, prior_plan, prior_receipt, prior_pin, *,
           max_pages=12, max_total_bytes=128 * 1024):
    """Derive continuation only from an independently recomputed prior receipt."""
    _, recomputed = build(report, source_pin, prior_plan)
    require(pair.pin(prior_pin) and recomputed[PIN] == prior_pin and recomputed == prior_receipt,
            'Original release context receipt differs from exact recomputation')
    entries = [entry(row['query'], row['resume_cursor']) for row in recomputed['queries']
               if row['disposition'] in DISPOSITIONS[:2]]
    require(bool(entries), 'No incomplete release context queries remain')
    return plan(entries, max_pages=max_pages, max_total_bytes=max_total_bytes)
