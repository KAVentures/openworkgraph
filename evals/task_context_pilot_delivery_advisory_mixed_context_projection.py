"""Pack packet, item and compact item evidence into one bounded context.

The input corpus is independently verified by the filesystem-facing
caller. Each emitted page retains its original format and digest.
Group units and underlying categorical occurrences are counted
separately. No authority to distribute or execute is derived.
"""
from copy import deepcopy
from hashlib import sha256

from . import task_context_pilot_delivery_advisory_evidence_bundle_projection as limits
from . import task_context_pilot_delivery_advisory_evidence_projection as evidence
from . import task_context_pilot_delivery_advisory_item_projection as items
from . import task_context_pilot_delivery_advisory_item_compact_projection as compact
from . import task_context_pilot_replay as replay

PLAN = 'openworkgraph.delivery-advisory-mixed-context-plan.v1'
FORMAT = 'openworkgraph.delivery-advisory-mixed-context-bundle.v1'
PIN = 'advisory_mixed_context_bundle_sha256'
RECEIPT = 'mixed-context-receipt.json'
PLAN_KEYS = ('format', 'queries', 'max_pages', 'max_total_bytes')
ENTRY_KEYS = ('query', 'start_cursor')
require = evidence._require
ADAPTERS = {
    evidence.QUERY: (evidence._query, evidence.FORMAT, evidence.CURSOR, evidence.PIN, 'row'),
    items.QUERY: (items.validate, items.FORMAT, items.CURSOR, items.PIN, 'item_row'),
    compact.QUERY: (compact.validate, compact.FORMAT, compact.CURSOR, compact.PIN, 'item_group'),
}


def _adapter(query):
    require(isinstance(query, dict) and query.get('format') in ADAPTERS,
            'Explicit supported mixed context query format required')
    spec = ADAPTERS[query['format']]
    spec[0](query)
    return spec


def entry(query, start_cursor=None):
    spec = _adapter(query)
    if start_cursor is not None:
        evidence._exact(start_cursor, evidence.CURSOR_KEYS, 'Unexpected mixed start cursor fields')
        require(start_cursor['format'] == spec[2]
                and start_cursor['query_sha256'] == evidence.digest(query)
                and evidence._pin(start_cursor['timeline_sha256'])
                and type(start_cursor['offset']) is int and start_cursor['offset'] >= 1,
                'Start cursor does not bind this exact mixed query')
    return {'query': deepcopy(query), 'start_cursor': deepcopy(start_cursor)}


def plan(queries, *, max_pages=12, max_total_bytes=128 * 1024):
    require(isinstance(queries, (list, tuple)), 'Explicit mixed query population required')
    result = {'format': PLAN, 'queries': deepcopy(list(queries)),
              'max_pages': max_pages, 'max_total_bytes': max_total_bytes}
    validate(result)
    return result


def validate(value):
    evidence._exact(value, PLAN_KEYS, 'Unexpected mixed context plan fields')
    require(value['format'] == PLAN
            and isinstance(value['queries'], list)
            and 1 <= len(value['queries']) <= limits.MAX_QUERIES,
            'Explicit bounded mixed context population required')
    require(evidence._integer(value['max_pages'], 1, limits.MAX_PAGES)
            and evidence._integer(value['max_total_bytes'], limits.MIN_TOTAL_BYTES,
                                  limits.MAX_TOTAL_BYTES),
            'Mixed context budget outside supported limits')
    seen = set()
    for row in value['queries']:
        evidence._exact(row, ENTRY_KEYS, 'Unexpected mixed context entry fields')
        entry(row['query'], row['start_cursor'])
        digest = evidence.digest(row['query'])
        require(digest not in seen, 'Duplicate exact mixed context query')
        seen.add(digest)
    require(len(evidence.canonical(value)) <= limits.MAX_PLAN_BYTES,
            'Mixed context plan exceeds private byte budget')
    return value


def _page(corpus, timeline_pin, report_pin, query, cursor):
    timeline, reports, originals, rounds = corpus
    if query['format'] == evidence.QUERY:
        return evidence.page(timeline, reports, timeline_pin, report_pin, query, cursor)
    projection = items if query['format'] == items.QUERY else compact
    return projection.page(timeline, reports, originals, rounds,
                           timeline_pin, report_pin, query, cursor)


def _meta(page, query):
    _, format_name, cursor_format, pin_field, unit = _adapter(query)
    require(page['format'] == format_name
            and page['query'] == query and page['query_sha256'] == evidence.digest(query)
            and evidence._pin(page[pin_field])
            and evidence.digest({k: v for k, v in page.items() if k != pin_field}) == page[pin_field],
            'Original page query or digest correspondence differs')
    coverage = page['coverage']
    if unit == 'item_group':
        values = {
            'total_units': coverage['total_groups_before_filters'],
            'matching_units': coverage['matching_groups'],
            'excluded_units': coverage['excluded_groups'],
            'unit_offset': coverage['groups_before_page'],
            'units': coverage['returned_groups'],
            'remaining_units': coverage['remaining_matching_groups'],
            'total_rows': coverage['total_occurrences_before_filters'],
            'matching_rows': coverage['matching_occurrences'],
            'excluded_rows': coverage['excluded_occurrences'],
            'row_offset': coverage['occurrences_before_page'],
            'rows': coverage['returned_occurrences'],
            'remaining_rows': coverage['remaining_matching_occurrences'],
        }
        require(values['rows'] == sum(len(row['occurrences']) for row in page['rows']),
                'Compact page occurrence population differs')
    else:
        values = {
            'total_units': coverage['total_rows_before_filters'],
            'matching_units': coverage['matching_rows'],
            'excluded_units': coverage['excluded_by_filters'],
            'unit_offset': coverage['rows_before_page'],
            'units': coverage['returned_rows'],
            'remaining_units': coverage['remaining_matching_rows'],
        }
        values.update(total_rows=values['total_units'], matching_rows=values['matching_units'],
                      excluded_rows=values['excluded_units'], row_offset=values['unit_offset'],
                      rows=values['units'], remaining_rows=values['remaining_units'])
    require(all(type(v) is int and v >= 0 for v in values.values())
            and values['units'] == len(page['rows']),
            'Original page coverage population differs')
    for plural, singular in (('units', 'unit'), ('rows', 'row')):
        require(values['total_' + plural] == values['matching_' + plural] + values['excluded_' + plural]
                and values['matching_' + plural] == values[singular + '_offset']
                + values[plural] + values['remaining_' + plural],
                'Original page coverage does not reconcile')
    cursor = page['next_cursor']
    if cursor is None:
        require(values['remaining_units'] == values['remaining_rows'] == 0,
                'Page omitted a required continuation')
    else:
        evidence._exact(cursor, evidence.CURSOR_KEYS, 'Unexpected mixed continuation fields')
        require(cursor['format'] == cursor_format
                and cursor['query_sha256'] == page['query_sha256']
                and cursor['timeline_sha256'] == page['timeline_bundle_sha256']
                and cursor['offset'] == values['unit_offset'] + values['units']
                and values['units'] > 0 and values['remaining_units'] > 0,
                'Page continuation does not advance exactly')
    return {**values, 'unit_kind': unit, 'page_sha256': page[pin_field]}


def _initial(row, page):
    meta = _meta(page, row['query'])
    cursor = row['start_cursor']
    require(meta['unit_offset'] == (cursor['offset'] if cursor else 0),
            'Original query start cursor differs')
    return {
        'query': row['query'], 'query_sha256': page['query_sha256'],
        'unit_kind': meta['unit_kind'], 'start_cursor': cursor, 'next_cursor': cursor,
        **{key: meta[key] for key in ('total_units', 'matching_units', 'excluded_units',
                                     'total_rows', 'matching_rows', 'excluded_rows')},
        'units_before_start': meta['unit_offset'], 'rows_before_start': meta['row_offset'],
        'emitted_units': 0, 'emitted_rows': 0, 'pages': [], 'done': False,
    }


def _advance(state, page, name):
    meta = _meta(page, state['query'])
    require(not state['done'] and meta['unit_kind'] == state['unit_kind']
            and page['query_sha256'] == state['query_sha256']
            and all(meta[key] == state[key] for key in
                    ('total_units', 'matching_units', 'excluded_units',
                     'total_rows', 'matching_rows', 'excluded_rows'))
            and meta['unit_offset'] == state['units_before_start'] + state['emitted_units']
            and meta['row_offset'] == state['rows_before_start'] + state['emitted_rows'],
            'Mixed context continuation changed query population or skipped units')
    result = deepcopy(state)
    result['next_cursor'] = page['next_cursor']
    result['emitted_units'] += meta['units']
    result['emitted_rows'] += meta['rows']
    result['pages'].append(name)
    result['done'] = page['next_cursor'] is None
    return result, meta


def _coverage(state, ordinal):
    disposition = ('not_emitted' if not state['pages'] else
                   'partial_budget_limited' if not state['done'] else
                   'complete_from_declared_cursor' if state['units_before_start'] else
                   'complete_matching_population')
    remaining_units = state['matching_units'] - state['units_before_start'] - state['emitted_units']
    remaining_rows = state['matching_rows'] - state['rows_before_start'] - state['emitted_rows']
    require(remaining_units >= 0 and remaining_rows >= 0,
            'Mixed query cumulative coverage differs')
    return {
        'query_number': ordinal, 'query': state['query'],
        'query_sha256': state['query_sha256'], 'unit_kind': state['unit_kind'],
        'start_cursor': state['start_cursor'], 'resume_cursor': state['next_cursor'],
        'disposition': disposition,
        **{key: state[key] for key in ('total_units', 'matching_units', 'excluded_units',
                                      'total_rows', 'matching_rows', 'excluded_rows',
                                      'units_before_start', 'rows_before_start',
                                      'emitted_units', 'emitted_rows')},
        'remaining_units': remaining_units, 'remaining_rows': remaining_rows,
        'page_count': len(state['pages']), 'page_files': state['pages'],
    }


@replay.unchanged_sources
def _material(timeline_pin, report_pin, value, states, pages):
    coverage = [_coverage(state, number) for number, state in enumerate(states, 1)]
    refs = []
    files = {}
    for number, name, page, meta, raw in pages:
        files[name] = raw
        refs.append({
            'query_number': number, 'file': name, 'page_format': page['format'],
            'page_sha256': meta['page_sha256'], 'file_bytes_sha256': sha256(raw).hexdigest(),
            'file_bytes': len(raw), 'unit_kind': meta['unit_kind'],
            'unit_offset': meta['unit_offset'], 'row_offset': meta['row_offset'],
            'emitted_units': meta['units'], 'emitted_rows': meta['rows'],
        })
    receipt = {
        'format': FORMAT, 'timeline_bundle_sha256': timeline_pin,
        'timeline_report_sha256': report_pin, 'plan_sha256': evidence.digest(value),
        'max_pages': value['max_pages'], 'max_total_bytes': value['max_total_bytes'],
        'query_count': len(states), 'page_count': len(refs),
        'page_file_bytes': sum(ref['file_bytes'] for ref in refs),
        'all_query_populations_included': all(
            row['disposition'] == 'complete_matching_population' for row in coverage),
        'all_queries_complete_from_declared_start': all(state['done'] for state in states),
        'queries': coverage, 'pages': refs,
        'historical_completeness_verified': False,
        'provider_delivery_verified': False, 'semantic_advice_verified': False,
        'prior_context_consumption_verified': False,
        'external_distribution_authorized': False, 'execution_authorized': False,
        'resolved_original_action_count': 0,
        'interpretation': ('Mixed query units have different meanings. Item groups expand to '
                           'categorical observations; populations may overlap across queries. '
                           'Do not sum counts as distinct actions or provider attempts.'),
    }
    receipt[PIN] = evidence.digest(receipt)
    files[RECEIPT] = evidence.canonical(receipt)
    return files, receipt


def _size(files):
    return sum(len(raw) for raw in files.values())


def build(corpus, timeline_pin, report_pin, value):
    """Round-robin whole original pages, counting receipt bytes in the budget."""
    validate(value)
    require(evidence._pin(timeline_pin) and evidence._pin(report_pin),
            'Independent verified source pins required')
    states, candidates = [], []
    for row in value['queries']:
        page = _page(corpus, timeline_pin, report_pin, row['query'], row['start_cursor'])
        states.append(_initial(row, page))
        candidates.append(page)
    pages = []
    files, receipt = _material(timeline_pin, report_pin, value, states, pages)
    require(_size(files) <= value['max_total_bytes'],
            'Mixed context budget cannot contain full query coverage receipt')
    while len(pages) < value['max_pages']:
        advanced = False
        for position, state in enumerate(states):
            if state['done'] or len(pages) >= value['max_pages']:
                continue
            page = candidates[position]
            name = 'page-' + str(len(pages) + 1).zfill(3) + '.json'
            next_state, meta = _advance(state, page, name)
            next_states = list(states)
            next_states[position] = next_state
            proposed = [*pages, (position + 1, name, page, meta, evidence.canonical(page))]
            next_files, next_receipt = _material(timeline_pin, report_pin, value, next_states, proposed)
            if _size(next_files) > value['max_total_bytes']:
                continue
            states, pages = next_states, proposed
            files, receipt = next_files, next_receipt
            advanced = True
            if not next_state['done']:
                candidates[position] = _page(corpus, timeline_pin, report_pin,
                                             next_state['query'], next_state['next_cursor'])
        if not advanced:
            break
    require(len(files) == receipt['page_count'] + 1
            and receipt['page_count'] <= value['max_pages']
            and _size(files) <= value['max_total_bytes'],
            'Mixed context budget accounting differs')
    return files, receipt


def resume(value, receipt, *, max_pages, max_total_bytes):
    """Derive continuation only from a receipt already independently verified."""
    validate(value)
    require(receipt['format'] == FORMAT and receipt['plan_sha256'] == evidence.digest(value)
            and len(receipt['queries']) == len(value['queries'])
            and evidence.digest({k: v for k, v in receipt.items() if k != PIN}) == receipt[PIN],
            'Original mixed context receipt differs')
    rows = []
    for number, (old, summary) in enumerate(zip(value['queries'], receipt['queries']), 1):
        require(summary['query_number'] == number and summary['query'] == old['query']
                and summary['query_sha256'] == evidence.digest(old['query'])
                and summary['start_cursor'] == old['start_cursor'],
                'Original mixed query correspondence differs')
        disposition = summary['disposition']
        cursor = summary['resume_cursor']
        if disposition in ('complete_matching_population', 'complete_from_declared_cursor'):
            require(cursor is None and summary['remaining_units'] == summary['remaining_rows'] == 0,
                    'Completed mixed query retains inconsistent continuation')
            continue
        if disposition == 'not_emitted':
            require(cursor == old['start_cursor'] and summary['emitted_units'] == summary['emitted_rows'] == 0,
                    'Unemitted mixed query changed start position')
        else:
            require(disposition == 'partial_budget_limited' and isinstance(cursor, dict)
                    and cursor['offset'] == summary['units_before_start'] + summary['emitted_units']
                    and summary['emitted_units'] > 0 and summary['remaining_units'] > 0,
                    'Partial mixed continuation differs')
        rows.append(entry(old['query'], cursor))
    require(bool(rows), 'All mixed queries already complete from their starts')
    return plan(rows, max_pages=max_pages, max_total_bytes=max_total_bytes)
