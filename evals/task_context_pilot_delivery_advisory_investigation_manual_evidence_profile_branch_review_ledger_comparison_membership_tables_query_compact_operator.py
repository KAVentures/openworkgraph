"""Compact, explicitly scoped private query metadata for downstream analysis.

The operator reproduces the original independently pinned table package,
query specification and retained query result. It then projects an
explicit subset of coordinate populations and query ordinals into a small
fixed-column packet. No selection is inferred, and scope omissions remain
visible. Query overlap is conserved for the selected predicates rather
than treating their matched bytes as disjoint.

This is local metadata, not permission to transmit it to an external AI.
It contains no source text, private paths, evidence coordinates, claim
text, private reasons, prompt instructions or arbitrary user strings.
"""
from collections import Counter
from itertools import combinations
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_operator as query
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_verification_operator as verifier
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_operator as tabular
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_operator as membership
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

PREFIX = query.PREFIX + '-compact'
FORMAT = PREFIX + '.v1'
PIN = 'branch_analysis_review_selection_membership_tables_query_compact_sha256'
MAX_POPULATIONS = 32
MAX_BYTES = 512 * 1024
IDENTITY_FIELDS = ('population_id', 'scope', 'population_kind', 'artifact_ordinal',
                   'portable_reference', 'original_coordinate_space_bytes')
QUERY_COLUMNS = ('query_ordinal', 'matched_distinct_byte_count', 'unmatched_distinct_byte_count',
                 'matched_membership_group_count', 'unmatched_membership_group_count')
PAIR_COLUMNS = ('left_query_ordinal', 'right_query_ordinal', 'shared_matched_distinct_byte_count',
                'left_only_matched_distinct_byte_count', 'right_only_matched_distinct_byte_count',
                'either_matched_distinct_byte_count', 'neither_matched_distinct_byte_count',
                'exact_matched_retained_byte_sets_equal')
BATCH_COLUMNS = ('matched_query_ordinals', 'distinct_byte_count')
FALSE_FIELDS = tuple(dict.fromkeys((*query.FALSE_FIELDS,
    'scope_selection_inferred', 'omitted_populations_are_zero',
    'omitted_predicates_are_unmatched', 'selected_global_and_row_populations_additive',
    'compact_packet_is_external_distribution_permission',
    'compact_packet_is_complete_original_query_report',
)))
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _scope(value, populations, ordinals):
    require(isinstance(populations, (tuple, list)) and 1 <= len(populations) <= MAX_POPULATIONS
            and all(type(item) is str and tabular.POPULATION_ID.fullmatch(item) for item in populations)
            and len(set(populations)) == len(populations),
            'Explicit bounded unique original population identifiers required')
    available = [row['population_id'] for row in value['populations']]
    require(len(available) == value['original_population_count'] == len(set(available))
            and set(populations) <= set(available),
            'Every selected population must exist in the exact original query result')
    count = matrix.integer(value['query_count'], 1, query.MAX_QUERIES)
    require(isinstance(ordinals, (tuple, list)) and 1 <= len(ordinals) <= count
            and all(type(n) is int and 1 <= n <= count for n in ordinals)
            and list(ordinals) == sorted(set(ordinals)),
            'Explicit unique increasing original query ordinals required')
    # Preserve the original canonical population order, refusing accidental
    # reorderings rather than interpreting caller order as a ranking.
    selected = [identity for identity in available if identity in populations]
    require(list(populations) == selected, 'Population identifiers must follow original order')
    return selected, list(ordinals)


def _identities(value):
    denominators = value['global_denominators']
    matrix.exact(denominators, verifier.DENOMINATORS)
    for count in denominators.values():
        matrix.integer(count, 0, tabular.MAX_COUNT)
    matrix.integer(denominators['original_artifact_count'], 0, membership.MAX_SOURCE_ROWS)
    matrix.integer(denominators['selected_candidate_count'], 0, membership.MAX_CANDIDATE_ROWS)
    expected = verifier._identities(denominators)
    rows = value['populations']
    require(isinstance(rows, list) and len(rows) == len(expected) == value['original_population_count']
            and [tuple(row[k] for k in IDENTITY_FIELDS[:5]) for row in rows] == expected,
            'Exact complete ordered original query population required')
    require(value['global_populations'] == rows[:len(membership.KINDS)],
            'Exact original global population rows required')
    return denominators


def _original_predicates(value, supplied):
    predicates = value['queries']
    require(isinstance(predicates, list) and len(predicates) == value['query_count']
            and 1 <= len(predicates) <= query.MAX_QUERIES
            and value['query_pair_count'] == len(predicates)*(len(predicates)-1)//2,
            'Exact complete original predicate population required')
    for ordinal, row in enumerate(predicates, 1):
        matrix.exact(row, query.SPEC_FIELDS)
        require(type(row['query_ordinal']) is int
                and row == query._predicate(ordinal, *(row[field] for field in query.SPEC_FIELDS[1:]), supplied),
                'Exact original ordered predicate required')
    return predicates


def _project_row(row, supplied, predicates, selected):
    original = row['original_full_membership']
    groups = membership._counter(original)
    # Recompute the full row from its exact retained group counts and
    # original predicates before reducing it. The CLI additionally
    # reproduces the original source-derived query from the table package.
    full = query.describe(row['retained_distinct_byte_count'], groups, supplied, predicates)
    require({key: value for key, value in row.items() if key not in IDENTITY_FIELDS} == full,
            'Exact original query population arithmetic differs')
    counts = Counter()
    for entry in full['query_batch_membership_groups']:
        identity = tuple(n for n in entry['matched_query_ordinals'] if n in selected)
        counts[identity] += entry['distinct_byte_count']
    retained = full['retained_distinct_byte_count']
    require(sum(counts.values()) == retained, 'Selected predicate batch must conserve retained bytes')
    query_rows = []
    for original_row in full['query_results']:
        n = original_row['query_ordinal']
        if n not in selected:
            continue
        matched = original_row['matched']['distinct_byte_count']
        unmatched = original_row['unmatched']['distinct_byte_count']
        require(matched == sum(size for ids, size in counts.items() if n in ids)
                and unmatched == retained-matched, 'Selected predicate count differs from projected batch')
        query_rows.append([n, matched, unmatched, original_row['matched_membership_group_count'],
                           original_row['unmatched_membership_group_count']])
    require([row[0] for row in query_rows] == selected,
            'Exact selected original query order required')
    pair_rows = []
    for pair in full['query_pairs']:
        a, b = pair['left_query_ordinal'], pair['right_query_ordinal']
        if a not in selected or b not in selected:
            continue
        shared = sum(size for ids, size in counts.items() if a in ids and b in ids)
        require(shared == pair['shared_matched_distinct_byte_count'],
                'Selected pair intersection differs from projected batch')
        pair_rows.append([pair[key] for key in PAIR_COLUMNS])
    require([tuple(row[:2]) for row in pair_rows] == list(combinations(selected, 2)),
            'Exact complete selected predicate pair population required')
    return {
        **{key: row[key] for key in IDENTITY_FIELDS},
        'retained_distinct_byte_count': retained,
        'original_membership_group_count': full['original_membership_group_count'],
        'queries': query_rows, 'pairs': pair_rows,
        'batch_membership': [[list(ids), counts[ids]] for ids in sorted(counts, key=lambda ids: (len(ids), ids))],
        'matched_at_least_one_selected_query_distinct_byte_count': retained-counts[()],
        'matched_no_selected_query_distinct_byte_count': counts[()],
        'matched_every_selected_query_distinct_byte_count': counts[tuple(selected)],
    }


def project(value, expected, populations, ordinals, maximum):
    """Project exact selected rows, retaining explicit omission denominators."""
    query._check(value, expected, query.PIN, query.FORMAT, query.MAX_BYTES)
    matrix.integer(maximum, 1, MAX_BYTES)
    require(value['retained_byte_denominators_conserved'] is True
            and value['query_batch_membership_and_pair_overlap_reconciled'] is True
            and value['authoritative_original_source_replay_still_required'] is True,
            'Exact original descriptive query result required')
    denominators = _identities(value)
    supplied = membership._ordinal_population(value['supplied_selection_snapshot_ordinals'])
    require(bool(supplied)
            and len(supplied) == denominators['supplied_selection_snapshot_count']
            and value['missing_selection_snapshot_ordinals'] ==
                [n for n in range(1, denominators['snapshot_count']+1) if n not in supplied],
            'Exact original available and unavailable selection population required')
    predicates = _original_predicates(value, supplied)
    selected, selected_ordinals = _scope(value, populations, ordinals)
    by_id = {row['population_id']: row for row in value['populations']}
    rows = [_project_row(by_id[identity], supplied, predicates, selected_ordinals) for identity in selected]
    # Explicitly retain the number of selected/omitted rows per scope and
    # coordinate kind. Global rows and original rows are not additive.
    counts = []
    for scope in ('global', 'artifact', 'candidate'):
        for kind in membership.KINDS:
            original = sum(row['scope'] == scope and row['population_kind'] == kind for row in value['populations'])
            included = sum(row['scope'] == scope and row['population_kind'] == kind for row in rows)
            if original:
                counts.append({'scope': scope, 'population_kind': kind, 'original_population_count': original,
                               'selected_population_count': included, 'omitted_population_count': original-included})
    result = {
        'format': FORMAT,
        'branch_analysis_review_selection_membership_tables_query_sha256': expected,
        'branch_analysis_review_selection_membership_tables_sha256':
            value['branch_analysis_review_selection_membership_tables_sha256'],
        'branch_analysis_review_selection_membership_tables_verification_sha256':
            value['branch_analysis_review_selection_membership_tables_verification_sha256'],
        'private_membership_query_specification_bytes_sha256':
            value['private_membership_query_specification_bytes_sha256'],
        'global_denominators': denominators,
        'supplied_selection_snapshot_ordinals': list(supplied),
        'missing_selection_snapshot_ordinals': value['missing_selection_snapshot_ordinals'],
        'original_query_count': len(predicates),
        'selected_query_count': len(selected_ordinals),
        'omitted_query_count': len(predicates)-len(selected_ordinals),
        'selected_query_ordinals': selected_ordinals,
        'omitted_query_ordinals': [n for n in range(1, len(predicates)+1) if n not in selected_ordinals],
        'original_query_pair_count': value['query_pair_count'],
        'selected_query_pair_count': len(selected_ordinals)*(len(selected_ordinals)-1)//2,
        'original_population_count': len(by_id), 'selected_population_count': len(rows),
        'omitted_population_count': len(by_id)-len(rows),
        'selected_population_ids': selected,
        'omitted_population_ids': [identity for identity in by_id if identity not in selected],
        'population_scope_counts': counts,
        'selected_predicates': [predicates[n-1] for n in selected_ordinals],
        'query_columns': list(QUERY_COLUMNS), 'pair_columns': list(PAIR_COLUMNS),
        'batch_membership_columns': list(BATCH_COLUMNS),
        'populations': rows, 'maximum_packet_bytes': maximum,
        'counts_are_exact_descriptive_retained_byte_counts': True,
        'selected_batch_membership_recomputed_from_full_batch': True,
        'global_and_row_populations_must_not_be_added': True,
        'copied_and_marker_candidates_partition_candidate_population': True,
        'original_report_retained_separately_for_full_detail': True,
        'source_coordinates_and_private_text_excluded': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    require(sum(row['selected_population_count'] for row in counts) == len(rows)
            and sum(row['original_population_count'] for row in counts) == len(by_id),
            'Exact compact population scope denominators required')
    result[PIN] = digest(result)
    require(0 < len(canonical(result)) <= maximum, 'Compact private packet exceeds explicit byte budget')
    return result


def preview(args, retained_query_path, query_pin, populations, ordinals, maximum, *,
            confirmed=False, extras=()):
    require(confirmed is True and matrix.pin(query_pin),
            'Explicit local compact query confirmation and independent retained query digest required')
    path = review._path(retained_query_path)
    value = query.preview(*args, confirmed=True, extras=[path, *extras])
    require(value[query.PIN] == query_pin, 'Original exact retained query changed')
    raw = canonical(value)
    reviewop._repeat(path, raw, query.MAX_BYTES)
    result = project(value, query_pin, populations, ordinals, maximum)
    reviewop._repeat(path, raw, query.MAX_BYTES)
    return result


def retain(*args, target, expected, confirmed=False, verify=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit local compact packet retention and independent preview digest required')
    target = review._path(target)
    result = preview(*args, confirmed=True, extras=[target])
    require(result[PIN] == expected, 'Original exact compact query preview changed')
    raw = canonical(result)
    if not verify:
        operator._save(target, raw, MAX_BYTES)
    reviewop._repeat(target, raw, MAX_BYTES)
    return result


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--retained-selection-membership-tables', type=Path, required=True)
        p.add_argument('--selection-membership-tables-sha256', required=True)
        p.add_argument('--verification-sha256', required=True)
        p.add_argument('--query-specification', type=Path, required=True)
        p.add_argument('--query-specification-sha256', required=True)
        p.add_argument('--retained-query-result', type=Path, required=True)
        p.add_argument('--query-sha256', required=True)
        p.add_argument('--population-id', action='append', required=True)
        p.add_argument('--query-ordinal', type=int, action='append', required=True)
        p.add_argument('--max-compact-packet-bytes', type=int, required=True)
        p.add_argument('--confirm-local-membership-table-verification', action='store_true', required=True)
        p.add_argument('--confirm-local-membership-query', action='store_true', required=True)
        p.add_argument('--confirm-local-compact-query', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        original = (a.retained_selection_membership_tables, a.selection_membership_tables_sha256,
                    a.verification_sha256, a.query_specification, a.query_specification_sha256)
        args = (original, a.retained_query_result, a.query_sha256, a.population_id,
                a.query_ordinal, a.max_compact_packet_bytes)
        result = (preview(*args, confirmed=True) if a.operation == 'preview' else retain(
            *args, target=a.output, expected=a.expected_sha256, confirmed=True, verify=a.operation == 'verify'))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private compact query refused; inspect exact retained inputs, scope and byte budget.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
