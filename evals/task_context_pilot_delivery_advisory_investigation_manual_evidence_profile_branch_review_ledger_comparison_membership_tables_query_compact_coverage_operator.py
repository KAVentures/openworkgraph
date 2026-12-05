"""Reconcile explicitly supplied compact packets with a common original query.

Compact evidence may be delivered in separate chunks to reduce context
cost. Reconcile only the measurements supplied by those chunks. Shared
metadata and counts must agree; compare the exact batch projection on
every common query subset for every common population. Never infer a
joint membership distribution merely from separate marginal counts or
pairwise overlaps.

The report preserves the original population and query denominators,
explicit missing scopes and the packet ordinals supplying each
measurement. It opens only the separately named, independently pinned
compact packets and does not reopen original source evidence.
"""
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_verification_operator as verify
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_partition_checks as partitions
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_operator as compact
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_operator as query
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_verification_operator as verifier
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

PREFIX = compact.PREFIX + '-coverage'
FORMAT = PREFIX + '.v1'
PIN = 'branch_analysis_review_selection_membership_tables_query_compact_coverage_sha256'
PAGE = PREFIX + '-page.v1'
PAGE_PIN = 'branch_analysis_review_selection_membership_tables_query_compact_coverage_page_sha256'
MAX_PACKETS = 8
MAX_BYTES = 8 * 1024 * 1024
MAX_PAGE_BYTES = 512 * 1024
MAX_PAGE_ROWS = 30
FAMILIES = ('packets', 'predicates', 'populations', 'packet_pairs')
COMMON_FIELDS = (
    *verify.PINS, 'global_denominators', 'supplied_selection_snapshot_ordinals',
    'missing_selection_snapshot_ordinals', 'original_query_count',
    'original_query_pair_count', 'original_population_count',
)
ROW_COMMON_FIELDS = (
    *compact.IDENTITY_FIELDS, 'retained_distinct_byte_count', 'original_membership_group_count',
)
FALSE_FIELDS = tuple(dict.fromkeys((*verify.FALSE_FIELDS,
    'packet_order_is_chronology', 'packet_identity_is_independent_reviewer_identity',
    'omitted_query_measurement_inferred', 'omitted_population_measurement_inferred',
    'non_joint_pair_overlap_inferred', 'non_joint_batch_distribution_inferred',
    'marginal_counts_summed_as_distinct_union',
    'compact_coverage_is_authoritative_original_report',
)))
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _seal(value, key, maximum):
    value[key] = digest(value)
    require(0 < len(canonical(value)) <= maximum, 'Private compact coverage exceeds byte budget')
    return value


def _equal(left, right, message):
    require(canonical(left) == canonical(right), message)


def _project_batch(row, ordinals):
    """Project exact observed disjoint batch groups onto a specified subset."""
    chosen = set(ordinals)
    counts = Counter()
    for ids, size in row['batch_membership']:
        counts[tuple(n for n in ids if n in chosen)] += size
    require(sum(counts.values()) == row['retained_distinct_byte_count'],
            'Exact projected batch must conserve original retained bytes')
    return [[list(ids), counts[ids]] for ids in sorted(counts, key=lambda ids: (len(ids), ids))]


def _check_common(left, right, fields, message):
    _equal([left[key] for key in fields], [right[key] for key in fields], message)


def _packets(items):
    require(isinstance(items, (list, tuple)) and 2 <= len(items) <= MAX_PACKETS,
            'Explicit bounded ordered compact packet population required')
    packets, seen = [], set()
    for ordinal, item in enumerate(items, 1):
        require(isinstance(item, (list, tuple)) and len(item) == 2,
                'Exact compact packet and independent digest required')
        packet, expected = item
        receipt = verify.project(packet, expected)
        require(expected not in seen, 'Repeated compact packet identity refused')
        seen.add(expected)
        if packets:
            _check_common(packets[0]['packet'], packet, COMMON_FIELDS,
                          'All compact packets must bind the same original query and denominators')
        packets.append({
            'ordinal': ordinal, 'packet': packet, 'pin': expected, 'verification': receipt,
            'rows': {row['population_id']: row for row in packet['populations']},
            'predicates': {row['query_ordinal']: row for row in packet['selected_predicates']},
        })
    return packets


def _pair_check(left, right):
    left_packet, right_packet = left['packet'], right['packet']
    ids = [identity for identity in left['rows'] if identity in right['rows']]
    ordinals = sorted(set(left['predicates']).intersection(right['predicates']))
    for ordinal in ordinals:
        _equal(left['predicates'][ordinal], right['predicates'][ordinal],
               'Common original predicate definitions differ')
    for identity in ids:
        a, b = left['rows'][identity], right['rows'][identity]
        _check_common(a, b, ROW_COMMON_FIELDS, 'Common original population metadata differs')
        a_counts = {row[0]: row for row in a['queries']}
        b_counts = {row[0]: row for row in b['queries']}
        for n in ordinals:
            _equal(a_counts[n], b_counts[n], 'Common original query measurements differ')
        a_pairs = {tuple(row[:2]): row for row in a['pairs']}
        b_pairs = {tuple(row[:2]): row for row in b['pairs']}
        for pair in combinations(ordinals, 2):
            _equal(a_pairs[pair], b_pairs[pair], 'Common original query pair measurements differ')
        if ordinals:
            _equal(_project_batch(a, ordinals), _project_batch(b, ordinals),
                   'Common exact projected batch membership differs')
    return {
        'left_packet_ordinal': left['ordinal'], 'right_packet_ordinal': right['ordinal'],
        'common_population_ids': ids, 'common_query_ordinals': ordinals,
        'common_population_count': len(ids), 'common_query_count': len(ordinals),
        'common_query_measurement_count': len(ids)*len(ordinals),
        'common_pair_measurement_count': len(ids)*len(ordinals)*(len(ordinals)-1)//2,
        'common_population_batch_projection_count': len(ids) if ordinals else 0,
        'all_jointly_supplied_measurements_reconciled': True,
        'no_joint_measurements_is_not_independent_confirmation': True,
    }


def _predicate_rows(packets, count):
    results = []
    for n in range(1, count+1):
        present = [packet for packet in packets if n in packet['predicates']]
        first = present[0]['predicates'][n] if present else None
        for packet in present:
            _equal(first, packet['predicates'][n], 'Common original predicate definition differs')
        results.append({
            'query_ordinal': n, 'predicate_supplied': bool(present),
            'supplying_packet_ordinals': [packet['ordinal'] for packet in present],
            'predicate': first,
        })
    return results


def _population(identity, packets, query_count):
    name, scope, kind, artifact, portable = identity
    present = [packet for packet in packets if name in packet['rows']]
    supplied = sorted({n for packet in present for n in packet['predicates']})
    original = list(range(1, query_count+1))
    row = {
        'population_id': name, 'scope': scope, 'population_kind': kind,
        'artifact_ordinal': artifact, 'portable_reference': portable,
        'population_supplied': bool(present),
        'supplying_packet_ordinals': [packet['ordinal'] for packet in present],
        'original_coordinate_space_bytes': None,
        'retained_distinct_byte_count': None,
        'original_membership_group_count': None,
        'supplied_query_ordinals': supplied,
        'unavailable_query_ordinals': [n for n in original if n not in supplied],
        'supplied_query_measurement_count': len(supplied),
        'unavailable_query_measurement_count': query_count-len(supplied),
        'query_measurements': [],
        'pair_measurements': [],
        'unavailable_pair_measurements': [],
        'joint_batch_for_supplied_queries': None,
    }
    if present:
        first = present[0]['rows'][name]
        for field in ('original_coordinate_space_bytes', 'retained_distinct_byte_count',
                      'original_membership_group_count'):
            row[field] = first[field]
        for packet in present:
            _check_common(first, packet['rows'][name], ROW_COMMON_FIELDS,
                          'Common original coordinate population differs')
    # Preserve missing query rows explicitly through the unavailable
    # ordinal list. Do not assign zero to an omitted measurement.
    for n in supplied:
        candidates = [(packet['ordinal'], entry)
                      for packet in present for entry in packet['rows'][name]['queries'] if entry[0] == n]
        require(bool(candidates), 'Exact supplied query measurement missing')
        first = candidates[0][1]
        for _, entry in candidates:
            _equal(first, entry, 'Common original query measurement differs')
        row['query_measurements'].append({
            'query_ordinal': n, 'supplying_packet_ordinals': [ordinal for ordinal, _ in candidates],
            'measurement': first,
        })
    # Never infer a pair from separately observed marginals.
    for a, b in combinations(original, 2):
        candidates = [(packet['ordinal'], entry) for packet in present
                      for entry in packet['rows'][name]['pairs'] if entry[:2] == [a, b]]
        if candidates:
            first = candidates[0][1]
            for _, entry in candidates:
                _equal(first, entry, 'Common original pair measurement differs')
            row['pair_measurements'].append({
                'left_query_ordinal': a, 'right_query_ordinal': b,
                'supplying_packet_ordinals': [ordinal for ordinal, _ in candidates],
                'measurement': first,
            })
        else:
            status = ('population_not_supplied' if not present else
                      'query_not_supplied_for_population' if a not in supplied or b not in supplied
                      else 'queries_not_jointly_supplied_for_population')
            row['unavailable_pair_measurements'].append({
                'left_query_ordinal': a, 'right_query_ordinal': b, 'status': status,
            })
    row['supplied_pair_measurement_count'] = len(row['pair_measurements'])
    row['unavailable_pair_measurement_count'] = len(row['unavailable_pair_measurements'])
    require(row['supplied_pair_measurement_count'] + row['unavailable_pair_measurement_count']
            == query_count*(query_count-1)//2, 'Exact original pair measurement denominator required')
    # Even all known pair intersections may fail to identify a joint
    # distribution. Only a packet containing the entire requested query
    # union provides that observed joint distribution.
    joint = [packet for packet in present if set(supplied) <= set(packet['predicates'])]
    if joint:
        groups = _project_batch(joint[0]['rows'][name], supplied)
        for packet in joint:
            _equal(groups, _project_batch(packet['rows'][name], supplied),
                   'Common exact joint batch membership differs')
        counts = Counter({tuple(ids): size for ids, size in groups})
        retained = row['retained_distinct_byte_count']
        row['joint_batch_for_supplied_queries'] = {
            'query_ordinals': supplied,
            'supplying_packet_ordinals': [packet['ordinal'] for packet in joint],
            'groups': groups,
            'matched_at_least_one_supplied_query_distinct_byte_count': retained-counts[()],
            'matched_no_supplied_query_distinct_byte_count': counts[()],
            'matched_every_supplied_query_distinct_byte_count': counts[tuple(supplied)],
        }
    row['joint_batch_for_all_original_queries_supplied'] = bool(joint) and supplied == original
    return row


def _coverage_counts(rows, query_count):
    pair_count = query_count*(query_count-1)//2
    result = {
        'original_population_count': len(rows),
        'supplied_population_count': sum(row['population_supplied'] for row in rows),
        'unavailable_population_count': sum(not row['population_supplied'] for row in rows),
        'original_query_measurement_count': len(rows)*query_count,
        'supplied_query_measurement_count': sum(row['supplied_query_measurement_count'] for row in rows),
        'unavailable_query_measurement_count': sum(row['unavailable_query_measurement_count'] for row in rows),
        'original_pair_measurement_count': len(rows)*pair_count,
        'supplied_pair_measurement_count': sum(row['supplied_pair_measurement_count'] for row in rows),
        'unavailable_pair_measurement_count': sum(row['unavailable_pair_measurement_count'] for row in rows),
        'populations_with_joint_batch_for_supplied_queries': sum(
            row['joint_batch_for_supplied_queries'] is not None for row in rows),
        'populations_with_joint_batch_for_all_original_queries': sum(
            row['joint_batch_for_all_original_queries_supplied'] for row in rows),
    }
    for kind in ('population', 'query_measurement', 'pair_measurement'):
        require(result['original_'+kind+'_count'] == result['supplied_'+kind+'_count'] +
                result['unavailable_'+kind+'_count'], 'Exact original coverage denominator required')
    return result


def project(items):
    packets = _packets(items)
    first = packets[0]['packet']
    count = first['original_query_count']
    identities = verifier._identities(first['global_denominators'])
    predicates = _predicate_rows(packets, count)
    pairs = [_pair_check(a, b) for a, b in combinations(packets, 2)]
    rows = [_population(identity, packets, count) for identity in identities]
    partition_checks = partitions.check(packets, identities, first['global_denominators'])
    return _seal({
        'format': FORMAT, **{key: first[key] for key in COMMON_FIELDS},
        'packet_count': len(packets), 'packet_pair_count': len(pairs),
        'packets': [{
            'packet_ordinal': packet['ordinal'],
            'compact_packet_sha256': packet['pin'],
            'standalone_verification_sha256': packet['verification'][verify.PIN],
            'selected_population_ids': packet['packet']['selected_population_ids'],
            'selected_query_ordinals': packet['packet']['selected_query_ordinals'],
        } for packet in packets],
        'packet_pairs': pairs, 'predicates': predicates, 'populations': rows,
        'supplied_predicate_definition_count': sum(row['predicate_supplied'] for row in predicates),
        'unavailable_predicate_definition_count': sum(not row['predicate_supplied'] for row in predicates),
        'coverage_counts': _coverage_counts(rows, count),
        'coverage_counts_by_scope': [
            {'scope': scope, **_coverage_counts([row for row in rows if row['scope'] == scope], count)}
            for scope in ('global', 'artifact', 'candidate')],
        'each_packet_independently_pinned_and_structurally_verified': True,
        'common_packet_measurements_reconciled': True,
        'cross_packet_partition_checks': partition_checks,
        'missing_measurements_are_unavailable_not_zero': True,
        'joint_batch_requires_single_jointly_supplied_packet': True,
        'measurement_counts_are_not_distinct_source_byte_counts': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PIN, MAX_BYTES)


def preview(bindings, *, confirmed=False, extras=()):
    require(confirmed is True and isinstance(bindings, (list, tuple))
            and 2 <= len(bindings) <= MAX_PACKETS,
            'Explicit local bounded compact packet coverage confirmation required')
    normalized = []
    for binding in bindings:
        require(isinstance(binding, (list, tuple)) and len(binding) == 2 and matrix.pin(binding[1]),
                'Exact compact packet path and independent digest required')
        normalized.append((review._path(binding[0]), binding[1]))
    paths = [path for path, _ in normalized]
    operator._separate([*paths, *map(review._path, extras)])
    items = []
    for path, expected in normalized:
        value, _ = verify._read(path, expected)
        items.append((value, expected))
    result = project(items)
    # Recheck the retained exact bytes after reading the full population.
    for (path, _), (value, _) in zip(normalized, items):
        reviewop._repeat(path, canonical(value), compact.MAX_BYTES)
    return result


def retain(bindings, *, target, expected, confirmed=False, verify_existing=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit local compact coverage retention and independent preview digest required')
    target = review._path(target)
    result = preview(bindings, confirmed=True, extras=[target])
    require(result[PIN] == expected, 'Original exact compact coverage preview changed')
    raw = canonical(result)
    if not verify_existing:
        operator._save(target, raw, MAX_BYTES)
    reviewop._repeat(target, raw, MAX_BYTES)
    return result


def page(value, expected, family, offset, limit):
    verifier._check(value, expected, PIN, FORMAT, MAX_BYTES)
    require(all(value.get(key) is False for key in FALSE_FIELDS) and family in FAMILIES,
            'Exact private compact coverage page required')
    rows = value[family]
    matrix.integer(offset, 0, len(rows))
    matrix.integer(limit, 1, MAX_PAGE_ROWS)
    end = min(offset+limit, len(rows))
    return _seal({
        'format': PAGE,
        'branch_analysis_review_selection_membership_tables_query_compact_coverage_sha256': expected,
        'family': family, 'offset': offset, 'limit': limit,
        'original_row_count': len(rows), 'returned_row_count': end-offset,
        'remaining_row_count': len(rows)-end, 'next_offset': end if end < len(rows) else None,
        **{key: value[key] for key in ('global_denominators', 'packet_count', 'packet_pair_count',
                                      'original_query_count', 'original_query_pair_count',
                                      'original_population_count', 'coverage_counts')},
        'rows': rows[offset:end],
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PAGE_PIN, MAX_PAGE_BYTES)


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('preview', 'export', 'verify', 'page'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--packet', nargs=2, action='append', required=True, metavar=('PATH', 'SHA256'))
        p.add_argument('--confirm-local-compact-query-coverage', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation in ('export', 'verify'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
        if operation == 'page':
            p.add_argument('--coverage-sha256', required=True)
            p.add_argument('--family', choices=FAMILIES, required=True)
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=1)
    a = parser.parse_args(argv)
    try:
        if a.operation in ('export', 'verify'):
            result = retain(a.packet, target=a.output, expected=a.expected_sha256,
                            confirmed=True, verify_existing=a.operation == 'verify')
        else:
            result = preview(a.packet, confirmed=True)
        key = PIN
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private coverage page disclosure required')
            result = page(result, a.coverage_sha256, a.family, a.offset, a.limit)
            key = PAGE_PIN
        print(canonical(result).decode('ascii') if a.show_private_json else result[key])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private compact coverage refused; inspect exact common-lineage packets and digests.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
