"""Create bounded local evidence pages from an independently verified checkpoint.

Only the checkpoint's explicitly requested target measurements are
projected. Each supplied measurement identifies every exact retained
packet that supplies it; missing observations are represented by null,
never zero or inferred joint measurements. Pages contain private
structural metadata and exact numeric observations, not source text,
predicate definitions, paths, prompts, recommendations, or permission.
No provider is contacted. An external reviewer must interpret the
observations and separately establish authoritative source provenance.
"""
from itertools import combinations
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_verification_operator as structural

checkpoint = structural.checkpoint
single = checkpoint.single
coverage = checkpoint.coverage
compact = checkpoint.compact
gap = checkpoint.gap
matrix = checkpoint.matrix
canonical = checkpoint.canonical
digest = checkpoint.digest
require = checkpoint.require
verifier = checkpoint.verifier

FORMAT = checkpoint.FORMAT + '-target-evidence-page.v1'
PIN = 'branch_analysis_review_selection_membership_tables_query_compact_gap_checkpoint_target_evidence_page_sha256'
MAX_PAGE_ROWS = 100
MAX_PAGE_BYTES = 512 * 1024
AVAILABILITY = ('all', 'supplied', 'unavailable')
COUNT_FIELDS = (
    'matched_distinct_byte_count', 'unmatched_distinct_byte_count',
    'matched_membership_group_count', 'unmatched_membership_group_count',
)
PAIR_FIELDS = (
    'matched_both_distinct_byte_count', 'matched_left_only_distinct_byte_count',
    'matched_right_only_distinct_byte_count', 'matched_either_distinct_byte_count',
    'matched_neither_distinct_byte_count', 'matched_byte_sets_equal',
)
FALSE_FIELDS = tuple(dict.fromkeys((*structural.FALSE_FIELDS,
    'new_query_executed',
    'source_text_embedded',
    'predicate_definitions_embedded',
    'local_paths_embedded',
    'unavailable_measurements_assumed_zero',
    'measurements_summed_across_populations',
    'joint_measurement_inferred_from_separate_packets',
    'page_is_complete_target_without_explicit_denominator',
    'page_is_external_distribution_permission',
    'review_conclusion_generated',
)))


def _inputs(files, expected, structural_pin):
    require(matrix.pin(expected) and matrix.pin(structural_pin),
            'Independent checkpoint and structural verification digests required')
    checked = structural.verify_files(files, expected)
    require(checked[structural.PIN] == structural_pin,
            'Exact standalone checkpoint verification digest differs')
    return _inputs_from_verified(files, expected, checked)


def _inputs_from_verified(files, expected, checked):
    """Build page inputs from a freshly independently verified checkpoint."""
    require(checked['checkpoint_sha256'] == expected,
            'Verified checkpoint identity differs from exact requested checkpoint')
    value = structural._receipt(files[checkpoint.RECEIPT], expected)
    items = []
    for i, pin in enumerate(value['final_packet_sha256s'], 1):
        packet = verifier._json(files[checkpoint._packet_name(i)], compact.MAX_BYTES)
        items.append((packet, pin))
    cover = coverage.project(items)
    plan = checkpoint.selected_verification._plan(cover, value['target'])
    require(canonical(cover) == files[checkpoint.COVERAGE]
            and canonical(plan) == files[checkpoint.REMAINING],
            'Exact final coverage and remaining roster required')
    return value, checked, cover, plan, coverage._packets(items)


def _scopes(mode, ordinals):
    if mode == 'counts':
        return [(n,) for n in ordinals]
    if mode == 'pairs':
        return list(combinations(ordinals, 2))
    require(mode == 'joint', 'Exact target measurement mode required')
    return [tuple(ordinals)]


def _supplier_ordinals(target, mode, scope):
    if mode == 'counts':
        rows = [row for row in target['target_query_availability']
                if row['query_ordinal'] == scope[0]]
        require(len(rows) == 1, 'Exact target query scope required')
        return rows[0]['supplying_packet_ordinals']
    if mode == 'pairs':
        rows = [row for row in target['target_pair_availability']
                if tuple(row['query_ordinals']) == scope]
        require(len(rows) == 1, 'Exact target pair scope required')
        return rows[0]['supplying_packet_ordinals']
    require(tuple(target['target_query_ordinals']) == scope,
            'Exact target joint scope required')
    return target['target_joint_supplying_packet_ordinals']


def _numeric(packet_row, mode, scope):
    if mode == 'counts':
        rows = [row for row in packet_row['queries'] if row[0] == scope[0]]
        require(len(rows) == 1 and len(rows[0]) == len(COUNT_FIELDS)+1,
                'Exact original query measurement required')
        result = dict(zip(COUNT_FIELDS, rows[0][1:]))
        require(result['matched_distinct_byte_count']+result['unmatched_distinct_byte_count']
                == packet_row['retained_distinct_byte_count'],
                'Query measurement must conserve retained byte denominator')
        return result
    if mode == 'pairs':
        rows = [row for row in packet_row['pairs'] if tuple(row[:2]) == scope]
        require(len(rows) == 1 and len(rows[0]) == len(PAIR_FIELDS)+2,
                'Exact original pair measurement required')
        result = dict(zip(PAIR_FIELDS, rows[0][2:]))
        require(result['matched_either_distinct_byte_count'] ==
                result['matched_both_distinct_byte_count']+
                result['matched_left_only_distinct_byte_count']+
                result['matched_right_only_distinct_byte_count']
                and result['matched_either_distinct_byte_count']+
                result['matched_neither_distinct_byte_count'] ==
                packet_row['retained_distinct_byte_count'],
                'Pair measurement must conserve retained byte denominator')
        return result
    require(mode == 'joint', 'Exact target measurement mode required')
    groups = coverage._project_batch(packet_row, list(scope))
    counts = {tuple(ids): size for ids, size in groups}
    retained = packet_row['retained_distinct_byte_count']
    return {
        'disjoint_membership_groups': [
            {'matched_query_ordinals': ids, 'distinct_byte_count': size} for ids, size in groups],
        'matched_at_least_one_distinct_byte_count': retained-counts.get((), 0),
        'matched_none_distinct_byte_count': counts.get((), 0),
        'matched_every_distinct_byte_count': counts.get(scope, 0),
    }


def _missing_status(population, scope, mode):
    if not population['population_supplied']:
        return 'population_not_supplied'
    if not set(scope) <= set(population['supplied_query_ordinals']):
        return 'query_not_supplied_for_population'
    require(mode != 'counts', 'Supplied individual query cannot be unavailable')
    return 'queries_not_jointly_supplied_for_population'


def _request_index(plan):
    result = {}
    for request in plan['requests']:
        for identity in request['population_ids']:
            key = identity, tuple(request['query_ordinals'])
            require(key not in result, 'Exact distinct current missing request scopes required')
            result[key] = request['request_ordinal']
    return result


def _provenance(value, ordinals):
    rows = []
    for ordinal in ordinals:
        row = value['packets'][ordinal-1]
        require(row['packet_ordinal'] == ordinal, 'Exact packet lineage ordinal required')
        rows.append({
            'packet_ordinal': ordinal,
            'compact_packet_sha256': row['compact_packet_sha256'],
            'origin': row['origin'],
            'stage_ordinal': row['stage_ordinal'],
            'stage_request_ordinal': row['stage_request_ordinal'],
        })
    return rows


def _row(value, population, target, scope, packets, request_index, ordinal):
    identity = population['population_id']
    mode = value['target']['target_mode']
    declared = _supplier_ordinals(target, mode, scope)
    suppliers = [
        packet for packet in packets if identity in packet['rows']
        and set(scope) <= set(packet['predicates'])]
    actual = [packet['ordinal'] for packet in suppliers]
    require(declared == actual, 'Exact supplying packet population differs from reconstructed scope')
    request = request_index.get((identity, scope))
    missing = tuple(scope) in {tuple(ids) for ids in target['missing_requested_query_scopes']}
    require(missing is (not suppliers) and missing is (request is not None),
            'Measurement availability and current missing request roster must reconcile')
    measurement = None
    status = _missing_status(population, scope, mode) if missing else 'supplied'
    if suppliers:
        values = [_numeric(packet['rows'][identity], mode, scope) for packet in suppliers]
        measurement = values[0]
        require(all(canonical(other) == canonical(measurement) for other in values),
                'Every actual supplying packet must reproduce the same exact observation')
    provenance = _provenance(value, actual)
    first = provenance[0] if provenance else None
    return {
        'target_scope_ordinal': ordinal,
        'population_id': identity,
        'population_scope': population['scope'],
        'population_kind': population['population_kind'],
        'query_ordinals': list(scope),
        'measurement_mode': mode,
        'status': status,
        'measurement': measurement,
        'population_retained_distinct_byte_count': population['retained_distinct_byte_count'],
        'population_original_coordinate_space_bytes': population['original_coordinate_space_bytes'],
        'population_original_membership_group_count': population['original_membership_group_count'],
        'supplying_packet_count': len(actual),
        'supplying_packets': provenance,
        'first_supplied_in_retained_order': first,
        'remaining_request_ordinal': request,
    }


def _index(inputs):
    """Enumerate availability before projecting only the requested page.

    Structural verification checks the complete checkpoint; the page
    itself need not repeatedly materialize all joint numeric groups
    or supplying-packet metadata merely to count filtered rows.
    """
    value, _, cover, plan, _ = inputs
    populations = {row['population_id']: row for row in cover['populations']}
    request_index = _request_index(plan)
    mode = value['target']['target_mode']
    scopes = _scopes(mode, value['target']['target_query_ordinals'])
    rows = []
    for target in plan['targets']:
        identity = target['population_id']
        population = populations[identity]
        for scope in scopes:
            supplied = bool(_supplier_ordinals(target, mode, scope))
            require(supplied is ((identity, scope) not in request_index),
                    'Exact indexed target availability and missing roster must reconcile')
            rows.append((len(rows)+1, population, target, scope, supplied))
    missing = sum(not row[-1] for row in rows)
    require(len(rows) == plan['target_measurement_scope_count']
            and missing == len(request_index) == plan['target_missing_measurement_scope_count']
            == value['remaining_target_missing_scope_count'],
            'Exact target evidence row denominator and missing scope partition required')
    return rows, request_index


def _filtered_index(inputs, availability):
    """Reuse the exact availability index for multiple pages of one scope."""
    require(availability in AVAILABILITY, 'Explicit target evidence availability filter required')
    rows, request_index = _index(inputs)
    supplied_count = sum(row[-1] for row in rows)
    filtered = [row for row in rows if availability == 'all' or
                row[-1] is (availability == 'supplied')]
    return rows, request_index, supplied_count, filtered


def _page_indexed(inputs, availability, index, offset, limit, maximum):
    """Internal page builder for a freshly computed matching private index."""
    matrix.integer(maximum, 1, MAX_PAGE_BYTES)
    matrix.integer(limit, 1, MAX_PAGE_ROWS)
    require(availability in AVAILABILITY, 'Explicit target evidence availability filter required')
    value, checked, cover, plan, packets = inputs
    rows, request_index, supplied_count, filtered = index
    matrix.integer(offset, 0, len(filtered))
    end = min(offset+limit, len(filtered))
    page_rows = [_row(value, population, target, scope, packets, request_index, ordinal)
                 for ordinal, population, target, scope, _ in filtered[offset:end]]
    result = {
        'format': FORMAT,
        'checkpoint_sha256': value[checkpoint.PIN],
        'checkpoint_structural_verification_sha256': checked[structural.PIN],
        'full_query_sha256': value['full_query_sha256'],
        'final_coverage_sha256': cover[coverage.PIN],
        'final_gap_requests_sha256': plan[gap.PIN],
        'measurement_mode': value['target']['target_mode'],
        'target_population_count': plan['target_population_count'],
        'target_query_count': plan['target_query_count'],
        'target_measurement_scope_count': len(rows),
        'target_supplied_measurement_scope_count': supplied_count,
        'target_unavailable_measurement_scope_count': len(rows)-supplied_count,
        'availability_filter': availability,
        'filtered_row_count': len(filtered),
        'offset': offset, 'limit': limit,
        'returned_row_count': end-offset,
        'remaining_filtered_row_count': len(filtered)-end,
        'next_offset': end if end < len(filtered) else None,
        'remaining_packet_capacity': value['remaining_packet_capacity'],
        'maximum_page_bytes': maximum,
        'rows': page_rows,
        'exact_checkpoint_independently_structurally_verified': True,
        'all_supplier_packet_identities_reconciled': True,
        'measurement_rows_in_original_target_order_not_priority_order': True,
        'numeric_projection_limited_to_requested_page': True,
        'first_supplied_refers_to_retained_packet_order_not_chronology': True,
        'missing_measurements_are_null_not_zero': True,
        'joint_measurements_require_an_actual_jointly_supplied_packet': True,
        'private_metadata_visible_in_page': True,
        'original_full_query_replay_not_independently_performed_by_this_operator': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= maximum,
            'Exact target evidence page exceeds explicit byte budget; reduce page size')
    return result


def _page(inputs, availability, offset, limit, maximum):
    return _page_indexed(inputs, availability, _filtered_index(inputs, availability),
                         offset, limit, maximum)


def project(files, expected, structural_pin, availability, offset, limit, maximum):
    """Pure bounded page over actual independently verified checkpoint packets."""
    return _page(_inputs(files, expected, structural_pin), availability, offset, limit, maximum)


def preview(root, expected, structural_pin, retained_structural, availability, offset, limit,
            maximum, *, confirmed=False, extras=()):
    require(confirmed is True and matrix.pin(structural_pin),
            'Explicit local private target evidence page and independent verification pin required')
    retained_structural = single.review._path(retained_structural)
    files, _, checked, recheck = structural._material(
        root, expected, confirmed=True, extras=[retained_structural, *extras])
    require(checked[structural.PIN] == structural_pin,
            'Exact independently retained structural verification differs')
    raw = canonical(checked)
    single.reviewop._repeat(retained_structural, raw, structural.MAX_RECEIPT_BYTES)
    result = project(files, expected, structural_pin, availability, offset, limit, maximum)
    recheck()
    single.reviewop._repeat(retained_structural, raw, structural.MAX_RECEIPT_BYTES)
    return result


def retain(*args, target, expected, confirmed=False, verify_existing=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit private evidence page retention and independent preview digest required')
    target = single.review._path(target)
    result = preview(*args, confirmed=True, extras=[target])
    require(result[PIN] == expected, 'Original exact target evidence page preview changed')
    raw = canonical(result)
    if not verify_existing:
        single.operator._save(target, raw, MAX_PAGE_BYTES)
    single.reviewop._repeat(target, raw, MAX_PAGE_BYTES)
    return result


def main(argv=None):
    parser = single.profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=single.profile._Parser)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--retained-gap-checkpoint', type=Path, required=True)
        p.add_argument('--gap-checkpoint-sha256', required=True)
        p.add_argument('--retained-checkpoint-verification', type=Path, required=True)
        p.add_argument('--checkpoint-verification-sha256', required=True)
        p.add_argument('--availability', choices=AVAILABILITY, required=True)
        p.add_argument('--offset', type=int, required=True)
        p.add_argument('--limit', type=int, required=True)
        p.add_argument('--max-page-bytes', type=int, required=True)
        p.add_argument('--confirm-local-gap-checkpoint-target-evidence-page',
                       action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.retained_gap_checkpoint, a.gap_checkpoint_sha256,
                a.checkpoint_verification_sha256, a.retained_checkpoint_verification,
                a.availability, a.offset, a.limit, a.max_page_bytes)
        result = (preview(*args, confirmed=True) if a.operation == 'preview' else retain(
            *args, target=a.output, expected=a.expected_sha256, confirmed=True,
            verify_existing=a.operation == 'verify'))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private checkpoint evidence page refused; inspect exact checkpoint, filter and budget.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
