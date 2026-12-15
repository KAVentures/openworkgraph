"""Standalone compact private query packet integrity and arithmetic verification.

A compact packet intentionally omits original membership detail. Its
independently retained body digest authenticates the exact packet bytes,
not the packet creator, current authority, or original evidence. Verify
the fixed metadata contract and recompute all selected-query arithmetic
from the disjoint batch groups. Do not claim to verify the omitted
predicates, original snapshot memberships, or the original matched and
unmatched membership group counts. Those require the full retained query.

This command opens only the explicitly supplied private packet file.
It neither discovers original paths nor transmits metadata.
"""
from collections import Counter
from itertools import combinations
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_operator as compact
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_operator as query
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_verification_operator as verifier
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_operator as tabular
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_operator as membership
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_context_operator as context
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

PREFIX = compact.PREFIX + '-standalone-verification'
FORMAT = PREFIX + '.v1'
PIN = 'branch_analysis_review_selection_membership_tables_query_compact_verification_sha256'
PAGE = PREFIX + '-page.v1'
PAGE_PIN = 'branch_analysis_review_selection_membership_tables_query_compact_verification_page_sha256'
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PAGE_BYTES = 128 * 1024
MAX_PAGE_ROWS = 100
FAMILIES = ('populations', 'predicates', 'query_counts', 'pair_counts', 'batch_groups')
PINS = (
    'branch_analysis_review_selection_membership_tables_query_sha256',
    'branch_analysis_review_selection_membership_tables_sha256',
    'branch_analysis_review_selection_membership_tables_verification_sha256',
    'private_membership_query_specification_bytes_sha256',
)
TRUE_FIELDS = (
    'counts_are_exact_descriptive_retained_byte_counts',
    'selected_batch_membership_recomputed_from_full_batch',
    'global_and_row_populations_must_not_be_added',
    'copied_and_marker_candidates_partition_candidate_population',
    'original_report_retained_separately_for_full_detail',
    'source_coordinates_and_private_text_excluded',
    'authoritative_original_source_replay_still_required',
)
FIELDS = (
    'format', *PINS, 'global_denominators', 'supplied_selection_snapshot_ordinals',
    'missing_selection_snapshot_ordinals', 'original_query_count', 'selected_query_count',
    'omitted_query_count', 'selected_query_ordinals', 'omitted_query_ordinals',
    'original_query_pair_count', 'selected_query_pair_count', 'original_population_count',
    'selected_population_count', 'omitted_population_count', 'selected_population_ids',
    'omitted_population_ids', 'population_scope_counts', 'selected_predicates',
    'query_columns', 'pair_columns', 'batch_membership_columns', 'populations',
    'maximum_packet_bytes', *TRUE_FIELDS, *compact.FALSE_FIELDS, compact.PIN,
)
ROW_FIELDS = (
    *compact.IDENTITY_FIELDS, 'retained_distinct_byte_count',
    'original_membership_group_count', 'queries', 'pairs', 'batch_membership',
    'matched_at_least_one_selected_query_distinct_byte_count',
    'matched_no_selected_query_distinct_byte_count',
    'matched_every_selected_query_distinct_byte_count',
)
FALSE_FIELDS = tuple(dict.fromkeys((*compact.FALSE_FIELDS,
    'original_query_report_opened',
    'original_table_package_opened',
    'original_query_specification_opened',
    'original_snapshot_membership_groups_reconstructed',
    'original_membership_group_counts_independently_reproduced',
    'omitted_population_arithmetic_verified',
    'omitted_predicate_arithmetic_verified',
    'selected_predicates_reexecuted_against_original_membership',
    'packet_creator_identity_verified',
    'packet_freshness_verified',
    'authorization_inferred_from_packet_digest',
)))
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _seal(value, key, maximum):
    value[key] = digest(value)
    require(0 < len(canonical(value)) <= maximum, 'Private verification metadata exceeds byte budget')
    return value


def _count(value, maximum=tabular.MAX_COUNT):
    return matrix.integer(value, 0, maximum)


def _ordinals(values, maximum, *, nonempty=False):
    require(type(values) is list and (not nonempty or bool(values))
            and all(type(n) is int and 1 <= n <= maximum for n in values)
            and values == sorted(set(values)),
            'Exact unique increasing ordinal population required')
    return values


def _integer_equal(value, expected, message):
    require(type(value) is int and value == expected, message)


def _denominators(value):
    denominators = value['global_denominators']
    matrix.exact(denominators, verifier.DENOMINATORS)
    for count in denominators.values():
        _count(count)
    snapshots = matrix.integer(denominators['snapshot_count'], 2, membership.MAX_SNAPSHOTS)
    supplied_count = matrix.integer(denominators['supplied_selection_snapshot_count'], 1, snapshots)
    matrix.integer(denominators['original_artifact_count'], 0, membership.MAX_SOURCE_ROWS)
    matrix.integer(denominators['selected_candidate_count'], 0, membership.MAX_CANDIDATE_ROWS)
    require(denominators['pair_count'] == snapshots*(snapshots-1)//2
            and denominators['literal_occurrence_count'] ==
                denominators['retained_occurrence_count'] + denominators['unretained_occurrence_count'],
            'Exact original global denominators required')
    supplied = _ordinals(value['supplied_selection_snapshot_ordinals'], snapshots, nonempty=True)
    missing = _ordinals(value['missing_selection_snapshot_ordinals'], snapshots)
    require(len(supplied) == supplied_count
            and missing == [n for n in range(1, snapshots+1) if n not in supplied],
            'Exact supplied and unavailable selection partition required')
    return denominators, supplied


def _query_scope(value, supplied):
    count = matrix.integer(value['original_query_count'], 1, query.MAX_QUERIES)
    selected = _ordinals(value['selected_query_ordinals'], count, nonempty=True)
    omitted = _ordinals(value['omitted_query_ordinals'], count)
    require(omitted == [n for n in range(1, count+1) if n not in selected],
            'Exact selected and omitted predicate partition required')
    for key, expected in (
        ('selected_query_count', len(selected)), ('omitted_query_count', len(omitted)),
        ('original_query_pair_count', count*(count-1)//2),
        ('selected_query_pair_count', len(selected)*(len(selected)-1)//2),
    ):
        _integer_equal(value[key], expected, 'Exact predicate scope denominator required')
    predicates = value['selected_predicates']
    require(type(predicates) is list and len(predicates) == len(selected),
            'Exact selected predicate population required')
    seen = set()
    for ordinal, row in zip(selected, predicates):
        matrix.exact(row, query.SPEC_FIELDS)
        required = _ordinals(row['required_snapshot_ordinals'], membership.MAX_SNAPSHOTS)
        excluded = _ordinals(row['excluded_snapshot_ordinals'], membership.MAX_SNAPSHOTS)
        require(type(row['query_ordinal']) is int
                and row == query._predicate(ordinal, required, excluded,
                    row['min_selected_snapshot_count'], row['max_selected_snapshot_count'], supplied),
                'Exact retained selected predicate required')
        identity = canonical({key: row[key] for key in query.SPEC_FIELDS[1:]})
        require(identity not in seen, 'Repeated selected predicate fields refused')
        seen.add(identity)
    return selected


def _population_scope(value, denominators):
    originals = verifier._identities(denominators)
    original_ids = [identity[0] for identity in originals]
    selected = value['selected_population_ids']
    omitted = value['omitted_population_ids']
    require(type(selected) is list and 1 <= len(selected) <= compact.MAX_POPULATIONS
            and all(type(identity) is str and identity in original_ids for identity in selected)
            and selected == [identity for identity in original_ids if identity in selected]
            and type(omitted) is list
            and omitted == [identity for identity in original_ids if identity not in selected],
            'Exact ordered selected and omitted population partition required')
    for key, expected in (
        ('original_population_count', len(originals)), ('selected_population_count', len(selected)),
        ('omitted_population_count', len(omitted)),
    ):
        _integer_equal(value[key], expected, 'Exact population scope denominator required')
    scope_counts = []
    for scope in ('global', 'artifact', 'candidate'):
        for kind in membership.KINDS:
            original = [row for row in originals if row[1:3] == (scope, kind)]
            included = sum(row[0] in selected for row in original)
            if original:
                scope_counts.append({
                    'scope': scope, 'population_kind': kind, 'original_population_count': len(original),
                    'selected_population_count': included,
                    'omitted_population_count': len(original)-included,
                })
    # Compare canonical bytes, not Python's permissive bool == int equality.
    require(canonical(value['population_scope_counts']) == canonical(scope_counts),
            'Exact original population scope counts required')
    rows = value['populations']
    require(type(rows) is list and len(rows) == len(selected),
            'Exact selected compact population rows required')
    original_by_id = {row[0]: row for row in originals}
    for identity, row in zip(selected, rows):
        matrix.exact(row, ROW_FIELDS)
        require(canonical([row[key] for key in compact.IDENTITY_FIELDS[:5]]) ==
                canonical(list(original_by_id[identity])),
                'Exact original coordinate population identity required')
    return originals, selected


def _batch(row, selected, supplied):
    retained = _count(row['retained_distinct_byte_count'])
    original_groups = matrix.integer(row['original_membership_group_count'], 0,
                                     min(2**len(supplied), retained))
    groups = row['batch_membership']
    require(type(groups) is list and len(groups) <= min(2**len(selected), original_groups),
            'Bounded compact disjoint batch group population required')
    counts = Counter()
    for group in groups:
        require(type(group) is list and len(group) == 2,
                'Exact fixed compact batch row required')
        ordinals = tuple(_ordinals(group[0], query.MAX_QUERIES))
        require(set(ordinals) <= set(selected) and ordinals not in counts,
                'Exact unique selected batch membership required')
        counts[ordinals] = matrix.integer(group[1], 1, retained)
    require(sum(counts.values()) == retained
            and (retained == 0) == (original_groups == 0)
            and [tuple(group[0]) for group in groups] == sorted(counts, key=lambda ids: (len(ids), ids)),
            'Exact positive canonical batch partition must conserve retained bytes')
    for key, expected in (
        ('matched_at_least_one_selected_query_distinct_byte_count', retained-counts[()]),
        ('matched_no_selected_query_distinct_byte_count', counts[()]),
        ('matched_every_selected_query_distinct_byte_count', counts[tuple(selected)]),
    ):
        _integer_equal(row[key], expected, 'Exact selected batch union denominator required')
    return retained, original_groups, counts


def _check_query_rows(row, selected, retained, original_groups, counts):
    rows = row['queries']
    require(type(rows) is list and len(rows) == len(selected),
            'Exact complete selected compact query count population required')
    totals = {}
    for ordinal, entry in zip(selected, rows):
        require(type(entry) is list and len(entry) == len(compact.QUERY_COLUMNS)
                and all(type(n) is int for n in entry),
                'Exact fixed integer compact query count row required')
        n, matched, unmatched, matched_groups, unmatched_groups = entry
        expected = sum(size for ids, size in counts.items() if ordinal in ids)
        require(n == ordinal and matched == expected and unmatched == retained-expected,
                'Exact selected query matched and unmatched byte counts required')
        # Original snapshot-membership group counts are not derivable
        # from projected batch groups. Verify only necessary bounds.
        matrix.integer(matched_groups, sum(ordinal in ids for ids in counts), min(matched, original_groups))
        matrix.integer(unmatched_groups, sum(ordinal not in ids for ids in counts), min(unmatched, original_groups))
        require(matched_groups+unmatched_groups == original_groups,
                'Reported original membership group count partition differs')
        totals[n] = matched
    return totals


def _check_pair_rows(row, selected, retained, counts, totals):
    pairs = row['pairs']
    expected_pairs = list(combinations(selected, 2))
    require(type(pairs) is list and len(pairs) == len(expected_pairs),
            'Exact complete selected compact pair population required')
    for (a, b), entry in zip(expected_pairs, pairs):
        require(type(entry) is list and len(entry) == len(compact.PAIR_COLUMNS)
                and all(type(n) is int for n in entry[:-1]) and type(entry[-1]) is bool,
                'Exact typed fixed compact query pair row required')
        shared = sum(size for ids, size in counts.items() if a in ids and b in ids)
        left, right = totals[a], totals[b]
        union = left+right-shared
        require(entry == [a, b, shared, left-shared, right-shared, union, retained-union,
                          left == right == shared],
                'Exact selected query pair overlap arithmetic differs')


def _check_row(row, selected, supplied):
    retained, original_groups, counts = _batch(row, selected, supplied)
    coordinate = row['original_coordinate_space_bytes']
    if row['scope'] == 'global':
        require(coordinate is None, 'Global coordinate size is unavailable')
    else:
        matrix.integer(coordinate, retained, tabular.MAX_COUNT)
    totals = _check_query_rows(row, selected, retained, original_groups, counts)
    _check_pair_rows(row, selected, retained, counts, totals)
    return retained, counts


def _check_selected_partitions(value, originals, selected, checked, denominators):
    """Check all relationships that can be derived from included rows.

    With incomplete scopes only necessary subset bounds are available.
    Never treat absent rows as observed zero; only assert equality when
    every component population is explicitly present.
    """
    by_id = {row['population_id']: row for row in value['populations']}
    checks = []
    for kind in membership.KINDS:
        parent = 'global-'+kind
        all_children = [row[0] for row in originals if row[1] != 'global' and row[2] == kind]
        present = [identity for identity in all_children if identity in selected]
        complete = present == all_children
        if parent in selected:
            retained, counts = checked[parent]
            children = Counter()
            for identity in present:
                children.update(checked[identity][1])
            require(all(size <= counts[ids] for ids, size in children.items()),
                    'Selected original coordinate rows exceed selected global membership')
            if complete:
                require(children == counts and sum(checked[identity][0] for identity in present) == retained,
                        'Complete selected original coordinate rows must reproduce global membership')
        checks.append({
            'population_kind': kind, 'global_row_selected': parent in selected,
            'original_component_count': len(all_children), 'selected_component_count': len(present),
            'complete_global_partition_checked': parent in selected and complete,
            'selected_component_subset_bound_checked': parent in selected and bool(present),
        })
    candidate_partitions = []
    for prefix in ['global-'] + ['candidate-%03d-' % i for i in range(
            1, denominators['selected_candidate_count']+1)]:
        total, copied, marker = (prefix+kind for kind in membership.KINDS[1:])
        if total in selected:
            counts = checked[total][1]
            parts = Counter()
            for identity in (copied, marker):
                if identity in selected:
                    parts.update(checked[identity][1])
            require(all(size <= counts[ids] for ids, size in parts.items()),
                    'Selected copied and marker subsets exceed selected candidate union')
            if copied in selected and marker in selected:
                require(parts == counts, 'Complete selected copied/marker partition differs')
        if prefix != 'global-':
            sizes = {by_id[identity]['original_coordinate_space_bytes']
                     for identity in (total, copied, marker) if identity in selected}
            require(len(sizes) <= 1, 'Selected candidate coordinate sizes differ')
        candidate_partitions.append({
            'candidate_population_id': total,
            'candidate_selected': total in selected,
            'copied_selected': copied in selected,
            'marker_selected': marker in selected,
            'complete_partition_checked': all(identity in selected for identity in (total, copied, marker)),
        })
    artifact_rows = [row for row in value['populations'] if row['scope'] == 'artifact']
    artifact_bytes = sum(row['original_coordinate_space_bytes'] for row in artifact_rows)
    require(artifact_bytes <= denominators['original_material_byte_count'],
            'Selected original artifact sizes exceed original material denominator')
    if len(artifact_rows) == denominators['original_artifact_count']:
        require(artifact_bytes == denominators['original_material_byte_count'],
                'Complete selected original artifact sizes differ from material denominator')
    return checks, candidate_partitions


def validate(value, expected, *unused):
    """Verify exact fixed compact metadata, including derivable scope relationships."""
    matrix.exact(value, FIELDS)
    require(matrix.pin(expected) and value[compact.PIN] == expected
            and digest({key: item for key, item in value.items() if key != compact.PIN}) == expected
            and value['format'] == compact.FORMAT
            and all(matrix.pin(value[key]) for key in PINS)
            and all(value[key] is True for key in TRUE_FIELDS)
            and all(value[key] is False for key in compact.FALSE_FIELDS),
            'Exact independently pinned nonauthorizing compact packet required')
    maximum = matrix.integer(value['maximum_packet_bytes'], 1, compact.MAX_BYTES)
    require(0 < len(canonical(value)) <= maximum, 'Compact packet exceeds its explicit byte budget')
    require(value['query_columns'] == list(compact.QUERY_COLUMNS)
            and value['pair_columns'] == list(compact.PAIR_COLUMNS)
            and value['batch_membership_columns'] == list(compact.BATCH_COLUMNS),
            'Exact fixed compact packet column definitions required')
    denominators, supplied = _denominators(value)
    ordinals = _query_scope(value, supplied)
    originals, selected = _population_scope(value, denominators)
    checked = {row['population_id']: _check_row(row, ordinals, supplied) for row in value['populations']}
    partitions, candidates = _check_selected_partitions(value, originals, selected, checked, denominators)
    return partitions, candidates


def project(value, expected):
    partitions, candidates = validate(value, expected)
    return _seal({
        'format': FORMAT,
        'branch_analysis_review_selection_membership_tables_query_compact_sha256': expected,
        **{key: value[key] for key in PINS},
        'compact_packet_bytes_sha256': digest(value),
        'compact_packet_byte_count': len(canonical(value)),
        'global_denominators': value['global_denominators'],
        **{key: value[key] for key in (
            'supplied_selection_snapshot_ordinals', 'missing_selection_snapshot_ordinals',
            'original_query_count', 'selected_query_count', 'omitted_query_count',
            'selected_query_ordinals', 'omitted_query_ordinals', 'original_query_pair_count',
            'selected_query_pair_count', 'original_population_count', 'selected_population_count',
            'omitted_population_count', 'selected_population_ids', 'omitted_population_ids',
            'population_scope_counts')},
        'selected_global_population_partition_checks': partitions,
        'selected_candidate_partition_checks': candidates,
        'selected_batch_union_and_pair_arithmetic_recomputed': True,
        'reported_original_group_count_bounds_checked_only': True,
        'selected_population_identity_and_scope_checked': True,
        'fixed_compact_packet_schema_and_digest_checked': True,
        'omitted_data_requires_original_full_query': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PIN, MAX_RECEIPT_BYTES)


def _reader(value, expected, key, format_name):
    require(key == compact.PIN and format_name == compact.FORMAT, 'Exact compact reader contract required')
    validate(value, expected)


def _read(path, expected, extras=()):
    path = review._path(path)
    operator._separate([path, *map(review._path, extras)])
    path, raw, value = context._read_report(path, expected, compact.MAX_BYTES,
                                            _reader, compact.PIN, compact.FORMAT)
    result = project(value, expected)
    reviewop._repeat(path, raw, compact.MAX_BYTES)
    return value, result


def preview(path, expected, *, confirmed=False, extras=()):
    require(confirmed is True, 'Explicit local private compact packet verification required')
    return _read(path, expected, extras)[1]


def retain(path, expected, *, target, verification_pin, confirmed=False, verify=False):
    require(confirmed is True and matrix.pin(verification_pin),
            'Explicit local compact verification retention and independent preview digest required')
    target = review._path(target)
    result = preview(path, expected, confirmed=True, extras=[target])
    require(result[PIN] == verification_pin, 'Original exact compact verification preview changed')
    raw = canonical(result)
    if not verify:
        operator._save(target, raw, MAX_RECEIPT_BYTES)
    reviewop._repeat(target, raw, MAX_RECEIPT_BYTES)
    return result


def _rows(value, family):
    if family == 'populations':
        return [{key: row[key] for key in ROW_FIELDS if key not in ('queries', 'pairs', 'batch_membership')}
                for row in value['populations']]
    if family == 'predicates':
        return value['selected_predicates']
    column_map = {'query_counts': ('queries', compact.QUERY_COLUMNS),
                  'pair_counts': ('pairs', compact.PAIR_COLUMNS),
                  'batch_groups': ('batch_membership', compact.BATCH_COLUMNS)}
    key, columns = column_map[family]
    return [{'population_id': row['population_id'], **dict(zip(columns, entry))}
            for row in value['populations'] for entry in row[key]]


def page(path, expected, verification_pin, family, offset, limit, *, confirmed=False):
    require(confirmed is True and family in FAMILIES,
            'Explicit local compact typed page required')
    value, result = _read(path, expected)
    require(matrix.pin(verification_pin) and result[PIN] == verification_pin,
            'Exact independently pinned compact verification required')
    rows = _rows(value, family)
    matrix.integer(offset, 0, len(rows))
    matrix.integer(limit, 1, MAX_PAGE_ROWS)
    end = min(offset+limit, len(rows))
    return _seal({
        'format': PAGE,
        'branch_analysis_review_selection_membership_tables_query_compact_verification_sha256': verification_pin,
        'branch_analysis_review_selection_membership_tables_query_compact_sha256': expected,
        'family': family, 'offset': offset, 'limit': limit,
        'original_row_count': len(rows), 'returned_row_count': end-offset,
        'remaining_row_count': len(rows)-end, 'next_offset': end if end < len(rows) else None,
        **{key: result[key] for key in ('global_denominators', 'original_query_count',
                                      'selected_query_count', 'omitted_query_count',
                                      'original_population_count', 'selected_population_count',
                                      'omitted_population_count', 'supplied_selection_snapshot_ordinals',
                                      'missing_selection_snapshot_ordinals', 'selected_query_ordinals',
                                      'selected_population_ids')},
        'rows': rows[offset:end],
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PAGE_PIN, MAX_PAGE_BYTES)


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('preview', 'export', 'verify', 'page'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--retained-compact-query', type=Path, required=True)
        p.add_argument('--compact-query-sha256', required=True)
        p.add_argument('--confirm-local-compact-query-verification', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation in ('export', 'verify'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
        if operation == 'page':
            p.add_argument('--verification-sha256', required=True)
            p.add_argument('--family', choices=FAMILIES, required=True)
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=20)
    a = parser.parse_args(argv)
    try:
        args = (a.retained_compact_query, a.compact_query_sha256)
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private typed page disclosure required')
            result = page(*args, a.verification_sha256, a.family, a.offset, a.limit, confirmed=True)
            key = PAGE_PIN
        elif a.operation == 'preview':
            result = preview(*args, confirmed=True)
            key = PIN
        else:
            result = retain(*args, target=a.output, verification_pin=a.expected_sha256,
                            confirmed=True, verify=a.operation == 'verify')
            key = PIN
        print(canonical(result).decode('ascii') if a.show_private_json else result[key])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private compact packet verification refused; inspect exact packet bytes and independent digest.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
