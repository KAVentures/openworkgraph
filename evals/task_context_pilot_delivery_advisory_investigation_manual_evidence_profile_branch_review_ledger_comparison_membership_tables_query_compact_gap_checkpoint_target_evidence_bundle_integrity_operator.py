"""Check a private target evidence bundle without opening its checkpoint.

An independently recorded bundle receipt digest authenticates exact
canonical bytes and the complete fixed roster. The reader reconciles
page ranges, target ordinals, numeric denominator arithmetic, packet
identity references and optional structural predicate definitions.

The underlying checkpoint and packets are absent. A consistent
fabrication is not evidence that the asserted observations or lineage
are true. Use full checkpoint replay to establish that correspondence.
"""
from pathlib import Path
import re

from . import checkpoint_evidence_partial_lineage as partial_lineage

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_target_evidence_bundle_operator as bundle
from . import task_context_pilot_replay as replay

evidence = bundle.evidence
structural = bundle.structural
checkpoint = bundle.checkpoint
single = bundle.single
matrix = bundle.matrix
canonical = bundle.canonical
digest = bundle.digest
require = bundle.require
verifier = bundle.verifier
handoff = bundle.handoff
ranges = bundle.ranges
query = checkpoint.batch.query
membership = query.membership
tabular = query.tabular

FORMAT = bundle.FORMAT + '-offline-integrity.v1'
PIN = 'checkpoint_target_evidence_bundle_offline_integrity_sha256'
MAX_RECEIPT_BYTES = 128 * 1024
IDENTITIES = (
    'checkpoint_sha256', 'checkpoint_structural_verification_sha256',
    'full_query_sha256', 'final_coverage_sha256', 'final_gap_requests_sha256',
)
DENOMINATORS = (
    'target_population_count', 'target_query_count', 'target_measurement_scope_count',
    'target_supplied_measurement_scope_count', 'target_unavailable_measurement_scope_count',
    'remaining_packet_capacity', 'availability_filter', 'filtered_row_count',
)
BUNDLE_TRUE = (
    'exact_checkpoint_independently_structurally_verified',
    'pages_use_one_reconciled_target_availability_index',
    'all_requested_rows_preserved_without_truncation',
    'page_order_is_original_target_order_not_chronology',
    'private_metadata_visible_in_bundle', 'authoritative_original_source_replay_still_required',
)
BUNDLE_FIELDS = (
    'format', *IDENTITIES, *DENOMINATORS, 'final_packet_sha256s', 'target',
    'offset', 'requested_row_count', 'returned_row_count', 'omitted_filtered_rows_before',
    'omitted_filtered_rows_after', 'omitted_by_availability_filter_count', 'next_offset',
    'complete_filtered_target_included', 'complete_unfiltered_target_included',
    'page_size', 'page_count', 'pages', 'predicate_catalog_included', 'predicate_catalog_sha256',
    'maximum_page_bytes', 'maximum_package_bytes', 'payload_byte_count_excluding_receipt', 'files',
    *BUNDLE_TRUE, *bundle.FALSE_FIELDS, bundle.PIN,
)
PAGE_TRUE = (
    'exact_checkpoint_independently_structurally_verified',
    'all_supplier_packet_identities_reconciled',
    'measurement_rows_in_original_target_order_not_priority_order',
    'numeric_projection_limited_to_requested_page',
    'first_supplied_refers_to_retained_packet_order_not_chronology',
    'missing_measurements_are_null_not_zero',
    'joint_measurements_require_an_actual_jointly_supplied_packet',
    'private_metadata_visible_in_page',
    'original_full_query_replay_not_independently_performed_by_this_operator',
    'authoritative_original_source_replay_still_required',
)
PAGE_FIELDS = (
    'format', *IDENTITIES, *DENOMINATORS, 'measurement_mode', 'offset', 'limit',
    'returned_row_count', 'remaining_filtered_row_count', 'next_offset',
    'maximum_page_bytes', 'rows', *PAGE_TRUE, *evidence.FALSE_FIELDS, evidence.PIN,
)
PAGE_ENTRY_FIELDS = (
    'page_ordinal', 'name', 'page_sha256', 'offset', 'limit', 'returned_row_count',
    'first_target_scope_ordinal', 'last_target_scope_ordinal', 'byte_count',
)
ROW_FIELDS = (
    'target_scope_ordinal', 'population_id', 'population_scope', 'population_kind',
    'query_ordinals', 'measurement_mode', 'status', 'measurement',
    'population_retained_distinct_byte_count', 'population_original_coordinate_space_bytes',
    'population_original_membership_group_count', 'supplying_packet_count',
    'supplying_packets', 'first_supplied_in_retained_order', 'remaining_request_ordinal',
)
PROVENANCE_FIELDS = (
    'packet_ordinal', 'compact_packet_sha256', 'origin', 'stage_ordinal', 'stage_request_ordinal',
)
CATALOG_TRUE = (
    'predicate_definitions_are_structural_membership_constraints',
    'missing_predicate_definitions_are_null', 'private_metadata_visible_in_catalog',
    'authoritative_original_source_replay_still_required',
)
CATALOG_FIELDS = (
    'format', *IDENTITIES[:-1], 'target_query_ordinals', 'original_query_count',
    'supplied_selection_snapshot_ordinals', 'missing_selection_snapshot_ordinals',
    'target_predicate_definition_count', 'supplied_target_predicate_definition_count',
    'unavailable_target_predicate_definition_count', 'rows',
    *CATALOG_TRUE, *bundle.FALSE_FIELDS, bundle.CATALOG_PIN,
)
CATALOG_ROW_FIELDS = (
    'query_ordinal', 'status', 'predicate', 'supplying_packet_count', 'supplying_packets',
)
FALSE_FIELDS = tuple(dict.fromkeys((*bundle.FALSE_FIELDS,
    'underlying_checkpoint_opened_or_replayed',
    'actual_supplying_packet_bytes_opened_or_replayed',
    'actual_query_predicates_reproduced_from_original_query',
    'measurement_values_verified_against_underlying_packets',
    'original_source_truth_verified',
    'bundle_creator_identity_verified',
    'bundle_freshness_verified',
)))


def _pinned(raw, expected, key, format_name, maximum, fields, yes, no):
    value = verifier._json(raw, maximum)
    matrix.exact(value, fields)
    require(matrix.pin(expected) and value[key] == expected
            and digest({k: v for k, v in value.items() if k != key}) == expected
            and value['format'] == format_name
            and all(value[field] is True for field in yes)
            and all(value[field] is False for field in no),
            'Exact independently pinned nonauthorizing private object required')
    return value


def _population(identity):
    require(type(identity) is str, 'Exact bounded population alias required')
    if identity in tuple('global-'+kind for kind in membership.KINDS):
        return 'global', identity[len('global-'):]
    match = re.fullmatch(r'source-([0-9]{3})', identity)
    if match:
        matrix.integer(int(match.group(1)), 1, membership.MAX_SOURCE_ROWS)
        return 'artifact', 'source'
    match = re.fullmatch(r'candidate-([0-9]{3})-([a-z_]+)', identity)
    require(match is not None and match.group(2) in membership.KINDS[1:],
            'Exact bounded population alias required')
    matrix.integer(int(match.group(1)), 1, membership.MAX_CANDIDATE_ROWS)
    return 'candidate', match.group(2)


def _target(value):
    target = value['target']
    matrix.exact(target, checkpoint.selected_verification.TARGET_FIELDS)
    populations = target['target_population_ids']
    ordinals = target['target_query_ordinals']
    require(type(populations) is list and 1 <= len(populations) <= bundle.gap.MAX_TARGET_POPULATIONS
            and all(type(identity) is str for identity in populations)
            and len(populations) == len(set(populations)),
            'Exact distinct target population aliases required')
    order = []
    for identity in populations:
        scope, kind = _population(identity)
        if scope == 'global':
            order.append((0, 0, membership.KINDS.index(kind)))
        elif scope == 'artifact':
            order.append((1, int(identity.split('-')[1]), 0))
        else:
            order.append((2, int(identity.split('-')[1]), membership.KINDS.index(kind)))
    require(order == sorted(order), 'Target population aliases must preserve original order')
    require(type(ordinals) is list and 1 <= len(ordinals) <= query.MAX_QUERIES
            and all(type(n) is int and 1 <= n <= query.MAX_QUERIES for n in ordinals)
            and ordinals == sorted(set(ordinals)), 'Exact increasing target query ordinals required')
    mode = target['target_mode']
    require(mode in bundle.gap.MODES and (mode != 'pairs' or len(ordinals) >= 2),
            'Exact bounded target measurement mode required')
    matrix.integer(target['max_populations_per_request'], 1, evidence.compact.MAX_POPULATIONS)
    matrix.integer(target['maximum_request_count'], 1, bundle.gap.MAX_REQUESTS)
    matrix.integer(target['maximum_compact_packet_bytes'], 1, evidence.compact.MAX_BYTES)
    scopes = evidence._scopes(mode, ordinals)
    count = len(populations)*len(scopes)
    matrix.integer(target['target_measurement_scope_count'], count, count)
    matrix.integer(value['target_population_count'], len(populations), len(populations))
    matrix.integer(value['target_query_count'], len(ordinals), len(ordinals))
    matrix.integer(value['target_measurement_scope_count'], count, count)
    return populations, scopes


def _receipt(raw, expected):
    value = _pinned(raw, expected, bundle.PIN, bundle.FORMAT, bundle.MAX_RECEIPT_BYTES,
                    BUNDLE_FIELDS, BUNDLE_TRUE, bundle.FALSE_FIELDS)
    require(all(matrix.pin(value[key]) for key in IDENTITIES),
            'Exact asserted source identities required')
    _target(value)
    pins = value['final_packet_sha256s']
    require(type(pins) is list and 4 <= len(pins) <= evidence.coverage.MAX_PACKETS
            and all(matrix.pin(pin) for pin in pins) and len(pins) == len(set(pins)),
            'Exact distinct asserted final packet identities required')
    matrix.integer(value['remaining_packet_capacity'],
                   evidence.coverage.MAX_PACKETS-len(pins), evidence.coverage.MAX_PACKETS-len(pins))
    count = value['target_measurement_scope_count']
    supplied = matrix.integer(value['target_supplied_measurement_scope_count'], 0, count)
    unavailable = matrix.integer(value['target_unavailable_measurement_scope_count'], count-supplied, count-supplied)
    total = ranges.filtered_total(value['availability_filter'], supplied, unavailable)
    matrix.integer(value['filtered_row_count'], total, total)
    planned = ranges.plan(total, value['offset'], value['requested_row_count'],
                          value['page_size'], bundle.MAX_PAGES)
    matrix.integer(value['page_count'], len(planned), len(planned))
    require(type(value['pages']) is list and len(value['pages']) == len(planned),
            'Exact bundle page entry population required')
    start, returned = value['offset'], value['requested_row_count']
    end = start+returned
    matrix.integer(value['returned_row_count'], returned, returned)
    matrix.integer(value['omitted_filtered_rows_before'], start, start)
    matrix.integer(value['omitted_filtered_rows_after'], total-end, total-end)
    matrix.integer(value['omitted_by_availability_filter_count'], count-total, count-total)
    next_offset = end if end < total else None
    require(value['next_offset'] == next_offset
            and (next_offset is None or type(value['next_offset']) is int)
            and value['complete_filtered_target_included'] is (start == 0 and end == total)
            and value['complete_unfiltered_target_included'] is (
                value['availability_filter'] == 'all' and start == 0 and end == total),
            'Exact page range omission and continuation metadata required')
    include = value['predicate_catalog_included']
    require(type(include) is bool and (
        matrix.pin(value['predicate_catalog_sha256']) if include else value['predicate_catalog_sha256'] is None),
        'Exact optional predicate catalog identity required')
    matrix.integer(value['maximum_page_bytes'], 1, evidence.MAX_PAGE_BYTES)
    maximum = matrix.integer(value['maximum_package_bytes'], 1, bundle.MAX_PACKAGE_BYTES)
    matrix.integer(value['payload_byte_count_excluding_receipt'], 1, maximum)
    return value, planned


def _provenance(rows, count, value, seen):
    require(type(rows) is list, 'Exact supplying packet population required')
    matrix.integer(count, len(rows), len(rows))
    pins = value['final_packet_sha256s']
    previous = 0
    for row in rows:
        matrix.exact(row, PROVENANCE_FIELDS)
        ordinal = matrix.integer(row['packet_ordinal'], previous+1, len(pins))
        require(row['compact_packet_sha256'] == pins[ordinal-1],
                'Supplying packet identity differs from asserted final packet population')
        origin = row['origin']
        if origin == 'original':
            require(row['stage_ordinal'] is None and row['stage_request_ordinal'] is None,
                    'Original packet cannot carry invented stage lineage')
        else:
            require(origin in ('selected_stage', 'appended_stage'),
                    'Exact packet origin required')
            matrix.integer(row['stage_ordinal'], 1, evidence.coverage.MAX_PACKETS-2)
            matrix.integer(row['stage_request_ordinal'], 1, bundle.gap.MAX_REQUESTS)
        require(ordinal not in seen or canonical(seen[ordinal]) == canonical(row),
                'Conflicting asserted packet provenance across retained rows')
        seen[ordinal] = row
        previous = ordinal


def _numeric(row, retained, groups):
    measurement = row['measurement']
    mode = row['measurement_mode']
    if mode == 'counts':
        matrix.exact(measurement, evidence.COUNT_FIELDS)
        a, b = [matrix.integer(measurement[key], 0, retained) for key in evidence.COUNT_FIELDS[:2]]
        c = matrix.integer(measurement[evidence.COUNT_FIELDS[2]], int(a > 0), min(a, groups))
        d = matrix.integer(measurement[evidence.COUNT_FIELDS[3]], int(b > 0), min(b, groups))
        require(a+b == retained and c+d == groups, 'Exact query measurement denominators differ')
        return {row['query_ordinals'][0]: a}
    elif mode == 'pairs':
        matrix.exact(measurement, evidence.PAIR_FIELDS)
        both, left, right, either, neither = [
            matrix.integer(measurement[key], 0, retained) for key in evidence.PAIR_FIELDS[:-1]]
        require(both+left+right == either and either+neither == retained
                and sum(n > 0 for n in (both, left, right, neither)) <= groups
                and measurement[evidence.PAIR_FIELDS[-1]] is (left == right == 0),
                'Exact pair measurement denominators differ')
        a, b = row['query_ordinals']
        return {a: both+left, b: both+right}
    else:
        matrix.exact(measurement, ('disjoint_membership_groups',
                                   'matched_at_least_one_distinct_byte_count',
                                   'matched_none_distinct_byte_count',
                                   'matched_every_distinct_byte_count'))
        scope = tuple(row['query_ordinals'])
        supplied = measurement['disjoint_membership_groups']
        require(type(supplied) is list and len(supplied) <= min(2**len(scope), groups),
                'Exact bounded joint membership groups required')
        counts = {}
        for group in supplied:
            matrix.exact(group, ('matched_query_ordinals', 'distinct_byte_count'))
            ids = group['matched_query_ordinals']
            require(type(ids) is list and all(type(n) is int for n in ids)
                    and ids == sorted(set(ids)) and set(ids) <= set(scope)
                    and tuple(ids) not in counts, 'Exact distinct joint membership subset required')
            counts[tuple(ids)] = matrix.integer(group['distinct_byte_count'], 1, retained)
        require(list(counts) == sorted(counts, key=lambda ids: (len(ids), ids))
                and sum(counts.values()) == retained, 'Exact joint membership denominator differs')
        matrix.integer(measurement['matched_at_least_one_distinct_byte_count'],
                       retained-counts.get((), 0), retained-counts.get((), 0))
        matrix.integer(measurement['matched_none_distinct_byte_count'], counts.get((), 0), counts.get((), 0))
        matrix.integer(measurement['matched_every_distinct_byte_count'],
                       counts.get(scope, 0), counts.get(scope, 0))
        return {n: sum(size for ids, size in counts.items() if n in ids) for n in scope}


def _row(row, value, populations, scopes, seen, known_denominators, known_marginals):
    matrix.exact(row, ROW_FIELDS)
    ordinal = matrix.integer(row['target_scope_ordinal'], 1, value['target_measurement_scope_count'])
    i, j = divmod(ordinal-1, len(scopes))
    identity, scope = populations[i], scopes[j]
    kind = _population(identity)
    require(row['population_id'] == identity and tuple(row['query_ordinals']) == scope
            and all(type(n) is int for n in row['query_ordinals'])
            and (row['population_scope'], row['population_kind']) == kind
            and row['measurement_mode'] == value['target']['target_mode'],
            'Exact row target identity differs from declared target ordinal')
    retained = row['population_retained_distinct_byte_count']
    coordinates = row['population_original_coordinate_space_bytes']
    groups = row['population_original_membership_group_count']
    status = row['status']
    if status == 'population_not_supplied':
        require(retained is None and coordinates is None and groups is None,
                'Unavailable population denominator must remain null')
    else:
        matrix.integer(retained, 0, tabular.MAX_COUNT)
        matrix.integer(groups, int(retained > 0), min(retained, 2**membership.MAX_SNAPSHOTS))
        if kind[0] == 'global':
            require(coordinates is None, 'Global coordinate size must remain unavailable')
        else:
            matrix.integer(coordinates, retained, tabular.MAX_COUNT)
    denominators = (retained, coordinates, groups)
    require(identity not in known_denominators or known_denominators[identity] == denominators,
            'Conflicting population denominators across rows')
    known_denominators[identity] = denominators
    suppliers = row['supplying_packets']
    _provenance(suppliers, row['supplying_packet_count'], value, seen)
    if status == 'supplied':
        require(bool(suppliers) and canonical(row['first_supplied_in_retained_order']) == canonical(suppliers[0])
                and row['remaining_request_ordinal'] is None, 'Exact supplied row provenance required')
        for query_ordinal, matched in _numeric(row, retained, groups).items():
            key = identity, query_ordinal
            require(key not in known_marginals or known_marginals[key] == matched,
                    'Common asserted query marginals conflict across retained rows')
            known_marginals[key] = matched
    else:
        require(not suppliers and row['first_supplied_in_retained_order'] is None
                and row['measurement'] is None, 'Unavailable measurement may not carry supplying packets')
        matrix.integer(row['remaining_request_ordinal'], 1, value['target']['maximum_request_count'])
        require(row['measurement_mode'] != 'counts' or status != 'queries_not_jointly_supplied_for_population',
                'Individual count cannot be missing only due to joint scope')


def _pages(files, value, planned, seen):
    populations, scopes = _target(value)
    supplied = value['target_supplied_measurement_scope_count']
    unavailable = value['target_unavailable_measurement_scope_count']
    total = value['filtered_row_count']
    known_denominators = {}
    known_marginals = {}
    last = 0
    supplied_rows = 0
    measurement_suppliers = {}
    retained_missing = []
    for ordinal, (entry, interval) in enumerate(zip(value['pages'], planned), 1):
        matrix.exact(entry, PAGE_ENTRY_FIELDS)
        matrix.integer(entry['page_ordinal'], ordinal, ordinal)
        name = bundle.page_name(ordinal)
        require(entry['name'] == name, 'Fixed page filename required')
        raw = files[name]
        matrix.integer(entry['byte_count'], len(raw), len(raw))
        page = _pinned(raw, entry['page_sha256'], evidence.PIN, evidence.FORMAT,
                       value['maximum_page_bytes'], PAGE_FIELDS, PAGE_TRUE, evidence.FALSE_FIELDS)
        require(all(canonical(page[key]) == canonical(value[key]) for key in (*IDENTITIES, *DENOMINATORS))
                and page['measurement_mode'] == value['target']['target_mode']
                and page['maximum_page_bytes'] == value['maximum_page_bytes'],
                'Exact page lineage and denominator metadata differs from bundle')
        last = ranges.check_page(page, interval, total, value['availability_filter'],
                                 supplied, unavailable, last)
        start, limit, returned = interval
        expected_entry = {
            'page_ordinal': ordinal, 'name': name, 'page_sha256': page[evidence.PIN],
            'offset': start, 'limit': limit, 'returned_row_count': returned,
            'first_target_scope_ordinal': page['rows'][0]['target_scope_ordinal'] if returned else None,
            'last_target_scope_ordinal': last if returned else None, 'byte_count': len(raw),
        }
        require(canonical(entry) == canonical(expected_entry), 'Exact page entry does not reproduce')
        for row in page['rows']:
            _row(row, value, populations, scopes, seen, known_denominators, known_marginals)
            supplied_rows += row['status'] == 'supplied'
            if row['status'] == 'supplied':
                ordinals = {item['packet_ordinal'] for item in row['supplying_packets']}
                for query_ordinal in row['query_ordinals']:
                    measurement_suppliers.setdefault(query_ordinal, set()).update(ordinals)
            else:
                retained_missing.append(row)
    partial_lineage.check_missing_requests(
        retained_missing, populations, scopes, value['target']['max_populations_per_request'],
        value['target']['maximum_request_count'], complete=len(retained_missing) == unavailable)
    missing_rows = value['returned_row_count']-supplied_rows
    require(supplied_rows <= supplied and missing_rows <= unavailable,
            'Page availability counts exceed complete target denominator')
    if value['complete_unfiltered_target_included']:
        require(supplied_rows == supplied and missing_rows == unavailable,
                'Complete unfiltered bundle must reproduce exact supplied and unavailable counts')
    return supplied_rows, missing_rows, measurement_suppliers


def _catalog(raw, value, seen, measurement_suppliers):
    catalog = _pinned(raw, value['predicate_catalog_sha256'], bundle.CATALOG_PIN, bundle.CATALOG_FORMAT,
                      bundle.MAX_CATALOG_BYTES, CATALOG_FIELDS, CATALOG_TRUE, bundle.FALSE_FIELDS)
    require(all(canonical(catalog[key]) == canonical(value[key]) for key in IDENTITIES[:-1])
            and canonical(catalog['target_query_ordinals']) == canonical(value['target']['target_query_ordinals']),
            'Exact predicate catalog lineage and target scope required')
    return _catalog_rows(catalog, value, seen, measurement_suppliers)


def _catalog_rows(catalog, value, seen, measurement_suppliers):
    """Check catalog contents after the caller validates the enclosing object."""
    supplied = catalog['supplied_selection_snapshot_ordinals']
    missing = catalog['missing_selection_snapshot_ordinals']
    require(type(supplied) is list and type(missing) is list and bool(supplied)
            and all(type(n) is int for n in supplied+missing)
            and supplied == sorted(set(supplied)) and missing == sorted(set(missing))
            and not (set(supplied) & set(missing))
            and sorted(supplied+missing) == list(range(1, len(supplied)+len(missing)+1))
            and len(supplied)+len(missing) <= membership.MAX_SNAPSHOTS,
            'Exact asserted available and missing selection snapshot population required')
    ordinals = value['target']['target_query_ordinals']
    matrix.integer(catalog['original_query_count'], max(ordinals), query.MAX_QUERIES)
    rows = catalog['rows']
    require(type(rows) is list and len(rows) == len(ordinals),
            'Exact target predicate definition population required')
    count = 0
    for ordinal, row in zip(ordinals, rows):
        matrix.exact(row, CATALOG_ROW_FIELDS)
        matrix.integer(row['query_ordinal'], ordinal, ordinal)
        suppliers = row['supplying_packets']
        _provenance(suppliers, row['supplying_packet_count'], value, seen)
        require(measurement_suppliers.get(ordinal, set()) <=
                {item['packet_ordinal'] for item in suppliers},
                'Every asserted measurement supplier must supply its predicate in the catalog')
        if suppliers:
            predicate = row['predicate']
            matrix.exact(predicate, query.SPEC_FIELDS)
            expected = query._predicate(ordinal, *(predicate[key] for key in query.SPEC_FIELDS[1:]), supplied)
            require(row['status'] == 'supplied' and canonical(predicate) == canonical(expected),
                    'Exact asserted structural predicate definition required')
            count += 1
        else:
            require(row['status'] == 'unavailable' and row['predicate'] is None,
                    'Unavailable predicate definition must remain null')
    matrix.integer(catalog['target_predicate_definition_count'], len(rows), len(rows))
    matrix.integer(catalog['supplied_target_predicate_definition_count'], count, count)
    matrix.integer(catalog['unavailable_target_predicate_definition_count'], len(rows)-count, len(rows)-count)
    return count


def verify_files(files, expected):
    require(type(files) is dict and bundle.RECEIPT in files
            and all(type(raw) is bytes for raw in files.values()),
            'Exact private evidence bundle bytes required')
    value, planned = _receipt(files[bundle.RECEIPT], expected)
    limits = bundle.limits(value['page_count'], value['predicate_catalog_included'], value['maximum_page_bytes'])
    handoff._bounded(files, limits, value['maximum_package_bytes'])
    payload = {name: raw for name, raw in files.items() if name != bundle.RECEIPT}
    require(canonical(value['files']) == canonical(handoff._manifest(payload)),
            'Exact retained evidence bundle manifest differs')
    size = sum(map(len, payload.values()))
    matrix.integer(value['payload_byte_count_excluding_receipt'], size, size)
    seen = {}
    supplied_rows, missing_rows, measurement_suppliers = _pages(files, value, planned, seen)
    catalog_supplied = (_catalog(files[bundle.CATALOG], value, seen, measurement_suppliers)
                        if value['predicate_catalog_included'] else None)
    partial_lineage.check_packet_lineage(
        len(value['final_packet_sha256s']), seen, value['target']['maximum_request_count'])
    result = {
        'format': FORMAT,
        'bundle_sha256': expected,
        'bundle_receipt_bytes_sha256': digest(value),
        'asserted_checkpoint_sha256': value['checkpoint_sha256'],
        'asserted_checkpoint_structural_verification_sha256': value['checkpoint_structural_verification_sha256'],
        'asserted_full_query_sha256': value['full_query_sha256'],
        'asserted_final_packet_sha256s': value['final_packet_sha256s'],
        'availability_filter': value['availability_filter'],
        'offset': value['offset'],
        'returned_row_count': value['returned_row_count'],
        'returned_supplied_row_count': supplied_rows,
        'returned_unavailable_row_count': missing_rows,
        'filtered_row_count': value['filtered_row_count'],
        'target_measurement_scope_count': value['target_measurement_scope_count'],
        'complete_unfiltered_target_included': value['complete_unfiltered_target_included'],
        'page_sha256s': [row['page_sha256'] for row in value['pages']],
        'predicate_catalog_sha256': value['predicate_catalog_sha256'],
        'supplied_predicate_definition_count': catalog_supplied,
        'package_file_count': len(files), 'package_byte_count': sum(map(len, files.values())),
        'files': handoff._manifest(files),
        'exact_independently_pinned_bundle_bytes_checked': True,
        'page_ranges_and_target_ordinals_reconciled': True,
        'numeric_measurement_denominator_arithmetic_checked': True,
        'asserted_packet_provenance_consistent_across_retained_rows': True,
        'checkpoint_measurements_and_source_identities_remain_assertions': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_RECEIPT_BYTES,
            'Private offline bundle integrity receipt exceeds byte budget')
    return result


@replay.unchanged_sources
def _material(root, expected, *, confirmed=False, extras=()):
    """Read verified exact bundle bytes and provide a final custody check."""
    require(confirmed is True, 'Explicit local offline evidence bundle verification required')
    root = single.clientop._root(Path(root), verify=True)
    single.operator._separate([root, *map(single.review._path, extras)])
    raw = single.storage._private_bytes(root/bundle.RECEIPT, bundle.MAX_RECEIPT_BYTES)
    value, _ = _receipt(raw, expected)
    limits = bundle.limits(value['page_count'], value['predicate_catalog_included'], value['maximum_page_bytes'])
    single.clientop.ws.exact_names(root, tuple(limits))
    files = {bundle.RECEIPT: raw}
    total = len(raw)
    for name, limit in limits.items():
        if name == bundle.RECEIPT:
            continue
        allowance = min(limit, value['maximum_package_bytes']-total)
        require(allowance > 0, 'Retained evidence bundle exceeds original byte budget')
        files[name] = single.storage._private_bytes(root/name, allowance)
        total += len(files[name])
    result = verify_files(files, expected)

    def recheck():
        single.clientop.ws.exact_names(root, tuple(limits))
        for name, content in files.items():
            single.reviewop._repeat(root/name, content, limits[name])
        single.clientop.ws.exact_names(root, tuple(limits))

    recheck()
    return files, value, result, recheck


def preview(root, expected, *, confirmed=False, extras=()):
    return _material(root, expected, confirmed=confirmed, extras=extras)[2]


def retain(root, expected, *, target, verification_pin, confirmed=False, verify_existing=False):
    require(confirmed is True and matrix.pin(verification_pin),
            'Explicit offline integrity receipt retention and independent preview digest required')
    target = single.review._path(target)
    result = preview(root, expected, confirmed=True, extras=[target])
    require(result[PIN] == verification_pin, 'Original exact offline bundle verification changed')
    raw = canonical(result)
    if not verify_existing:
        single.operator._save(target, raw, MAX_RECEIPT_BYTES)
    single.reviewop._repeat(target, raw, MAX_RECEIPT_BYTES)
    return result


def main(argv=None):
    parser = single.profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=single.profile._Parser)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--retained-target-evidence-bundle', type=Path, required=True)
        p.add_argument('--target-evidence-bundle-sha256', required=True)
        p.add_argument('--confirm-local-gap-checkpoint-evidence-bundle-integrity', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.retained_target_evidence_bundle, a.target_evidence_bundle_sha256)
        result = (preview(*args, confirmed=True) if a.operation == 'preview' else retain(
            *args, target=a.output, verification_pin=a.expected_sha256, confirmed=True,
            verify_existing=a.operation == 'verify'))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private offline bundle integrity refused; inspect exact receipt, files and ranges.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
