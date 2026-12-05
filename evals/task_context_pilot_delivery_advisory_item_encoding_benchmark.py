"""Compare exact categorical item encodings under matched explicit budgets.

This is a deterministic serialization experiment, not an external AI
quality, latency or token benchmark. A complete equality claim requires
both encodings to emit the entire same matching categorical population.
"""
from hashlib import sha256

from . import task_context_pilot_delivery_advisory_evidence_projection as evidence
from . import task_context_pilot_delivery_advisory_item_projection as items
from . import task_context_pilot_delivery_advisory_item_compact_projection as compact

FORMAT = 'openworkgraph.delivery-advisory-item-encoding-benchmark.v1'
PIN = 'advisory_item_encoding_benchmark_sha256'
MAX_PAGES = 128
MAX_EMITTED_ROWS = 120000
require = evidence._require


def _identity(row):
    """Use exact occurrence identity, not category or semantic similarity."""
    return (row['snapshot_number'], row['packet_number'], row['round_number'] or 0,
            row['item_number'])


def _digest_inventory(values):
    digest = sha256()
    for identity, row_pin in sorted(values.items()):
        digest.update(evidence.canonical([list(identity), row_pin]))
        digest.update(b'\n')
    return digest.hexdigest()


def _accumulate(rows, inventory):
    for row in rows:
        identity = _identity(row)
        require(identity not in inventory, 'Duplicate original categorical occurrence')
        require(len(inventory) < MAX_EMITTED_ROWS, 'Encoding benchmark row budget exceeded')
        inventory[identity] = evidence.digest(row)


def _metadata(page, grouped):
    coverage = page['coverage']
    if grouped:
        return {
            'total_rows': coverage['total_occurrences_before_filters'],
            'matching_rows': coverage['matching_occurrences'],
            'excluded_rows': coverage['excluded_occurrences'],
            'row_offset': coverage['occurrences_before_page'],
            'emitted_rows': coverage['returned_occurrences'],
            'remaining_rows': coverage['remaining_matching_occurrences'],
            'matching_units': coverage['matching_groups'],
            'unit_offset': coverage['groups_before_page'],
            'emitted_units': coverage['returned_groups'],
            'remaining_units': coverage['remaining_matching_groups'],
        }
    return {
        'total_rows': coverage['total_rows_before_filters'],
        'matching_rows': coverage['matching_rows'],
        'excluded_rows': coverage['excluded_by_filters'],
        'row_offset': coverage['rows_before_page'],
        'emitted_rows': coverage['returned_rows'],
        'remaining_rows': coverage['remaining_matching_rows'],
        'matching_units': coverage['matching_rows'],
        'unit_offset': coverage['rows_before_page'],
        'emitted_units': coverage['returned_rows'],
        'remaining_units': coverage['remaining_matching_rows'],
    }


def _scan(corpus, timeline_pin, report_pin, base, grouped, max_pages, max_total_bytes):
    projection = compact if grouped else items
    value = compact.query(base) if grouped else base
    cursor = None
    population = None
    inventory = {}
    pages = []
    units = rows = total_bytes = array_bytes = expanded_bytes = 0
    complete = False
    stop = None
    for _ in range(max_pages):
        page = projection.page(*corpus, timeline_pin, report_pin, value, cursor)
        meta = _metadata(page, grouped)
        current_population = {key: meta[key] for key in
                              ('total_rows', 'matching_rows', 'excluded_rows', 'matching_units')}
        if population is None:
            population = current_population
        require(current_population == population
                and meta['row_offset'] == rows and meta['unit_offset'] == units,
                'Encoding scan population or continuation offset differs')
        raw = evidence.canonical(page)
        if total_bytes + len(raw) > max_total_bytes:
            stop = 'aggregate_byte_budget'
            break
        observations = ([r for group in page['rows'] for r in compact.expand(group)]
                        if grouped else page['rows'])
        require(meta['emitted_rows'] == len(observations)
                and meta['emitted_units'] == len(page['rows']),
                'Encoding scan emitted population differs')
        _accumulate(observations, inventory)
        rows += len(observations)
        units += meta['emitted_units']
        total_bytes += len(raw)
        array_bytes += len(evidence.canonical(page['rows']))
        expanded_bytes += len(evidence.canonical(observations))
        pages.append({
            'page_number': len(pages) + 1,
            'page_sha256': page[projection.PIN],
            'page_bytes_sha256': sha256(raw).hexdigest(),
            'page_bytes': len(raw),
            'unit_offset': meta['unit_offset'], 'row_offset': meta['row_offset'],
            'emitted_units': meta['emitted_units'], 'emitted_rows': meta['emitted_rows'],
        })
        require(meta['remaining_rows'] == population['matching_rows'] - rows
                and meta['remaining_units'] == population['matching_units'] - units,
                'Encoding scan remaining population differs')
        cursor = page['next_cursor']
        if cursor is None:
            require(meta['remaining_rows'] == meta['remaining_units'] == 0,
                    'Encoding omitted required continuation')
            complete = True
            stop = 'complete'
            break
        require(cursor['offset'] == units and meta['emitted_units'] > 0,
                'Encoding cursor did not advance')
    if stop is None:
        stop = 'page_budget'
    require(population is not None, 'Encoding scan must inspect original matching population')
    require(rows == len(inventory) and total_bytes <= max_total_bytes,
            'Encoding scan exact row or byte accounting differs')
    return {
        'encoding': 'compact' if grouped else 'flat',
        'query_sha256': evidence.digest(value),
        **population, 'emitted_units': units, 'emitted_rows': rows,
        'remaining_units': population['matching_units'] - units,
        'remaining_rows': population['matching_rows'] - rows,
        'page_count': len(pages), 'page_bytes': total_bytes,
        'sum_serialized_page_row_array_bytes': array_bytes,
        'sum_serialized_expanded_page_row_array_bytes': expanded_bytes,
        'emitted_occurrence_inventory_sha256': _digest_inventory(inventory),
        'all_matching_rows_emitted': complete, 'stop_reason': stop,
        'next_cursor': cursor, 'pages': pages,
    }, inventory


def compare(corpus, timeline_pin, report_pin, base, *, max_pages=32,
            max_total_bytes=1024 * 1024):
    """Scan both representations from their starts under identical per-arm limits.

    The compact and flat encodings can paginate in different orders.
    Compare exact occurrence keys and canonical row digests rather than
    assuming that a partial prefix of one equals a partial prefix of the
    other. Report byte differences only as a complete-population result
    when both inventories are complete and equal.
    """
    items.validate(base)
    require(base['kind'] in compact.KINDS, 'Encoding comparison requires snapshot or round item query')
    require(evidence._pin(timeline_pin) and evidence._pin(report_pin)
            and evidence._integer(max_pages, 1, MAX_PAGES)
            and evidence._integer(max_total_bytes, 4096, 16 * 1024 * 1024),
            'Explicit bounded matched encoding experiment required')
    left, flat = _scan(corpus, timeline_pin, report_pin, base, False,
                       max_pages, max_total_bytes)
    right, grouped = _scan(corpus, timeline_pin, report_pin, base, True,
                           max_pages, max_total_bytes)
    require(all(left[key] == right[key] for key in
                ('total_rows', 'matching_rows', 'excluded_rows')),
            'Matched encoding populations differ')
    intersection = set(flat) & set(grouped)
    disagreements = sum(flat[key] != grouped[key] for key in intersection)
    flat_only = len(set(flat) - set(grouped))
    compact_only = len(set(grouped) - set(flat))
    complete = left['all_matching_rows_emitted'] and right['all_matching_rows_emitted']
    equal = complete and not (disagreements or flat_only or compact_only)
    if complete:
        require(equal, 'Complete compact encoding does not reproduce original categorical rows')
    difference = left['page_bytes'] - right['page_bytes'] if equal else None
    result = {
        'format': FORMAT, 'timeline_bundle_sha256': timeline_pin,
        'timeline_report_sha256': report_pin, 'original_item_query': base,
        'original_item_query_sha256': evidence.digest(base),
        'max_pages_per_arm': max_pages, 'max_total_bytes_per_arm': max_total_bytes,
        'flat': left, 'compact': right,
        'matching_population_comparison': {
            'matching_categorical_rows': left['matching_rows'],
            'overlapping_emitted_occurrences': len(intersection),
            'overlap_row_digest_mismatches': disagreements,
            'flat_only_emitted_occurrences': flat_only,
            'compact_only_emitted_occurrences': compact_only,
            'both_matching_populations_complete': complete,
            'complete_categorical_row_equality_verified': equal,
        },
        'serialization_measurement': {
            'flat_emitted_page_bytes': left['page_bytes'],
            'compact_emitted_page_bytes': right['page_bytes'],
            'flat_minus_compact_complete_population_bytes': difference,
            'compact_smaller_for_complete_population': difference > 0 if difference is not None else None,
            'token_usage_measured': False,
            'provider_cost_measured': False,
            'latency_measured': False,
            'raw_evidence_semantic_equivalence_established': False,
        },
        'historical_completeness_verified': False,
        'representative_selection_verified': False,
        'provider_delivery_verified': False, 'semantic_advice_verified': False,
        'external_distribution_authorized': False, 'execution_authorized': False,
        'resolved_original_action_count': 0,
        'interpretation': ('Matched categorical serialization experiment only. Complete equality '
                           'means identical normalized retained observation rows, not equivalent '
                           'raw evidence or external AI quality. Partial runs cannot establish '
                           'complete-population byte savings.'),
    }
    result[PIN] = evidence.digest(result)
    return result
