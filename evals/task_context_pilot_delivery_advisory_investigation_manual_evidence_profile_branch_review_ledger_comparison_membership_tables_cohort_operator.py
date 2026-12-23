"""Explicit snapshot cohort analysis from an independently verified local table package.

Project each exact retained byte-membership group onto a human-supplied
nonempty subset of the available selection snapshots. Distinguish the
chosen cohort, other supplied selections, and unavailable selections.
All retained coordinate populations are conserved; this is descriptive
set arithmetic, not reviewer independence, progress, agreement,
priority or source verification.

No original source files are opened and no source coordinates are
reconstructed. The original independently pinned table package is
reverified before each operation.
"""
from collections import Counter, defaultdict
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_verification_operator as verifier
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_operator as tabular
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_operator as membership
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

PREFIX = verifier.PREFIX + '-cohort'
FORMAT = PREFIX + '.v1'
PIN = 'branch_analysis_review_selection_membership_tables_cohort_sha256'
PAGE = PREFIX + '-page.v1'
PAGE_PIN = 'branch_analysis_review_selection_membership_tables_cohort_page_sha256'
MAX_BYTES = 16 * 1024 * 1024
MAX_PAGE_BYTES = 2 * 1024 * 1024
MAX_PAGE_ROWS = 30
FAMILIES = ('snapshots', 'populations', 'global_populations')
FALSE_FIELDS = tuple(dict.fromkeys((*verifier.FALSE_FIELDS,
    'cohort_identity_is_independent_reviewer_identity',
    'cohort_selection_is_recommendation',
    'cohort_difference_is_agreement',
    'cohort_difference_is_progress',
    'unavailable_selection_counted_as_empty',
    'other_supplied_selection_implicitly_added_to_cohort',
    'noncohort_missing_selection_included_in_complement',
    'cohort_coverage_is_semantic_support',
)))
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _seal(value, key, maximum):
    value[key] = digest(value)
    require(0 < len(canonical(value)) <= maximum, 'Private cohort metadata exceeds byte budget')
    return value


def _check(value, expected, key, format_name, maximum):
    require(type(value) is dict and matrix.pin(expected),
            'Exact private cohort metadata and independent digest required')
    body = dict(value)
    actual = body.pop(key, None)
    require(actual == expected and digest(body) == expected
            and body.get('format') == format_name
            and all(body.get(field) is False for field in FALSE_FIELDS)
            and len(canonical(value)) <= maximum,
            'Exact nonauthorizing private cohort metadata required')
    return value


def _cohort(supplied, chosen):
    supplied = membership._ordinal_population(supplied)
    chosen = membership._ordinal_population(chosen)
    require(bool(chosen) and set(chosen) <= set(supplied),
            'Explicit nonempty cohort of available selection snapshots required')
    outside = tuple(n for n in supplied if n not in chosen)
    return supplied, chosen, outside


def _project_counter(counts, ordinals):
    allowed = set(ordinals)
    result = Counter()
    for group, size in counts.items():
        result[tuple(n for n in group if n in allowed)] += size
    return result


def _count_matrix(counts, chosen, outside):
    left, right = set(chosen), set(outside)
    result = Counter()
    for group, size in counts.items():
        result[len(left.intersection(group)), len(right.intersection(group))] += size
    return result


def _selected_union(description):
    return description['selected_at_least_once_distinct_byte_count']


def _cross_summary(counts, chosen, outside):
    """Describe disjoint union membership in chosen and other supplied selections."""
    if not outside:
        return None
    left, right = set(chosen), set(outside)
    neither = left_only = right_only = both = 0
    for group, size in counts.items():
        a = bool(left.intersection(group))
        b = bool(right.intersection(group))
        if a and b:
            both += size
        elif a:
            left_only += size
        elif b:
            right_only += size
        else:
            neither += size
    return {
        'selected_in_chosen_cohort_only_distinct_byte_count': left_only,
        'selected_in_other_supplied_only_distinct_byte_count': right_only,
        'selected_in_both_cohorts_distinct_byte_count': both,
        'selected_in_neither_cohort_distinct_byte_count': neither,
        'selected_in_either_cohort_distinct_byte_count': left_only+right_only+both,
        'chosen_minus_other_selected_union_byte_count': left_only-right_only,
        'exact_selected_union_sets_equal': left_only == right_only == 0,
    }


def describe(retained, original_groups, supplied_ordinals, chosen_ordinals):
    """Compute cohort and other-supplied membership from exact original group counts."""
    supplied, chosen, outside = _cohort(supplied_ordinals, chosen_ordinals)
    original = membership._describe(retained, original_groups, supplied)
    # The validated original groups partition the entire retained union.
    left_counts = _project_counter(original_groups, chosen)
    left = membership._describe(retained, left_counts, chosen)
    right_counts = _project_counter(original_groups, outside) if outside else None
    right = membership._describe(retained, right_counts, outside)
    full_hist = original['selected_snapshot_count_histogram']
    joint = None
    cross = _cross_summary(original_groups, chosen, outside)
    if outside:
        counts = _count_matrix(original_groups, chosen, outside)
        joint = [{
            'chosen_selected_snapshot_count': a,
            'other_supplied_selected_snapshot_count': b,
            'distinct_byte_count': counts[a, b],
        } for a in range(len(chosen)+1) for b in range(len(outside)+1)]
        require(sum(row['distinct_byte_count'] for row in joint) == retained,
                'Exact joint cohort byte denominator required')
        for a, bucket in enumerate(left['selected_snapshot_count_histogram']):
            require(sum(counts[a, b] for b in range(len(outside)+1)) == bucket['distinct_byte_count'],
                    'Joint cohort histogram must reproduce chosen marginal')
        for b, bucket in enumerate(right['selected_snapshot_count_histogram']):
            require(sum(counts[a, b] for a in range(len(chosen)+1)) == bucket['distinct_byte_count'],
                    'Joint cohort histogram must reproduce other supplied marginal')
        for total, bucket in enumerate(full_hist):
            require(sum(size for (a, b), size in counts.items() if a+b == total)
                    == bucket['distinct_byte_count'],
                    'Joint cohort histogram must reproduce original full histogram')
        require(cross['selected_in_either_cohort_distinct_byte_count'] == _selected_union(original)
                and cross['selected_in_neither_cohort_distinct_byte_count'] ==
                    original['selected_in_no_supplied_selection_distinct_byte_count']
                and cross['selected_in_chosen_cohort_only_distinct_byte_count'] +
                    cross['selected_in_both_cohorts_distinct_byte_count'] == _selected_union(left)
                and cross['selected_in_other_supplied_only_distinct_byte_count'] +
                    cross['selected_in_both_cohorts_distinct_byte_count'] == _selected_union(right),
                'Exact cohort union denominators must reproduce full membership')
    else:
        require(left == original and right['membership_groups'] is None,
                'All-supplied cohort must preserve original groups and unavailable complement')
    return {
        'retained_distinct_byte_count': retained,
        'original_supplied_selection_snapshot_count': len(supplied),
        'chosen_selection_snapshot_count': len(chosen),
        'other_supplied_selection_snapshot_count': len(outside),
        'chosen_membership': left, 'other_supplied_membership': right,
        'joint_selection_count_histogram': joint,
        'cross_cohort_union_membership': cross,
        'original_full_membership': original,
        'other_supplied_cohort_available': bool(outside),
    }


def _sum_descriptions(values, supplied, chosen):
    retained = sum(value['retained_distinct_byte_count'] for value in values)
    groups = Counter()
    for value in values:
        groups.update(membership._counter(value['original_full_membership']))
    return describe(retained, groups, supplied, chosen)


def _check_partition(total, copied, marker, supplied, chosen, outside):
    for field, ordinals in (
        ('original_full_membership', supplied),
        ('chosen_membership', chosen),
        ('other_supplied_membership', outside),
    ):
        membership._partition(total[field], copied[field], marker[field], ordinals)
    if outside:
        for parent, first, second in zip(total['joint_selection_count_histogram'],
                                         copied['joint_selection_count_histogram'],
                                         marker['joint_selection_count_histogram']):
            require(parent['distinct_byte_count'] ==
                    first['distinct_byte_count'] + second['distinct_byte_count'],
                    'Exact joint copied and marker histogram partition required')
        for field in total['cross_cohort_union_membership']:
            if field == 'exact_selected_union_sets_equal':
                require(total['cross_cohort_union_membership'][field] is (
                    copied['cross_cohort_union_membership'][field]
                    and marker['cross_cohort_union_membership'][field]),
                    'Exact copied and marker union identity partition required')
            else:
                require(total['cross_cohort_union_membership'][field] ==
                        copied['cross_cohort_union_membership'][field] +
                        marker['cross_cohort_union_membership'][field],
                        'Exact copied and marker cross-cohort union partition required')


def _original_groups(rows, population_rows):
    result = defaultdict(Counter)
    identities = {row['population_id'] for row in population_rows}
    for row in rows:
        identity = row['population_id']
        require(identity in identities, 'Exact original private group foreign key required')
        group = tuple(row['selected_snapshot_ordinals'])
        require(group not in result[identity], 'Repeated original private group refused')
        result[identity][group] = matrix.integer(row['distinct_byte_count'], 1, tabular.MAX_COUNT)
    return result


def _project(rows, verification, chosen_ordinals):
    supplied, chosen, outside = _cohort(verification['supplied_selection_snapshot_ordinals'],
                                         chosen_ordinals)
    groups = _original_groups(rows[tabular.GROUPS], rows[tabular.POPULATIONS])
    population_rows, global_rows, row_values = [], [], defaultdict(list)
    by_identity = {}
    for original in rows[tabular.POPULATIONS]:
        identity = original['population_id']
        value = describe(original['retained_distinct_byte_count'],
                         groups[identity], supplied, chosen)
        for field in ('selected_at_least_once_distinct_byte_count',
                      'selected_in_every_supplied_selection_distinct_byte_count',
                      'selected_in_no_supplied_selection_distinct_byte_count'):
            require(value['original_full_membership'][field] == original[field],
                    'Exact original full selected denominator required')
        row = {
            'population_id': identity, 'scope': original['scope'],
            'population_kind': original['population_kind'],
            'artifact_ordinal': original['artifact_ordinal'],
            'portable_reference': original['portable_reference'],
            'original_coordinate_space_bytes': original['original_coordinate_space_bytes'],
            **value,
        }
        population_rows.append(row)
        by_identity[identity] = value
        kind = original['population_kind']
        if original['scope'] == 'global':
            global_rows.append(row)
        else:
            row_values[kind].append(value)
    require(len(population_rows) == verification['population_count']
            and [row['population_kind'] for row in global_rows] == list(membership.KINDS),
            'Exact complete original coordinate population required')
    for kind in membership.KINDS:
        require(by_identity['global-'+kind] == _sum_descriptions(row_values[kind], supplied, chosen),
                'Global cohort populations must reproduce original coordinate rows')
    original_globals = {row['population']: {k: v for k, v in row.items() if k != 'population'}
                        for row in verification['global_membership_populations']}
    for kind in membership.KINDS:
        require(by_identity['global-'+kind]['original_full_membership'] == original_globals[kind],
                'Full retained membership must reproduce verified package population')
    _check_partition(by_identity['global-candidate'], by_identity['global-copied_candidate'],
                     by_identity['global-marker_candidate'], supplied, chosen, outside)
    denominators = verification['global_denominators']
    for i in range(1, denominators['selected_candidate_count']+1):
        prefix = 'candidate-%03d-' % i
        _check_partition(by_identity[prefix+'candidate'], by_identity[prefix+'copied_candidate'],
                         by_identity[prefix+'marker_candidate'], supplied, chosen, outside)
    snapshot_rows = []
    for original in rows[tabular.SNAPSHOTS]:
        ordinal = original['snapshot_ordinal']
        role = ('chosen' if ordinal in chosen else 'other_supplied' if ordinal in outside
                else 'selection_unavailable')
        snapshot_rows.append({
            'snapshot_ordinal': ordinal, 'ledger_sha256': original['ledger_sha256'],
            'mode': original['mode'], 'selection_artifact_supplied': original['selection_artifact_supplied'],
            'selection_artifact_sha256': original['selection_artifact_sha256'],
            'selected_occurrence_count': original['selected_occurrence_count'],
            'cohort_role': role,
            'selected_distinct_byte_counts': {kind: original['selected_'+kind+'_bytes']
                                              for kind in membership.KINDS},
        })
    return _seal({
        'format': FORMAT,
        'branch_analysis_review_selection_membership_tables_sha256':
            verification['branch_analysis_review_selection_membership_tables_sha256'],
        'branch_analysis_review_selection_membership_tables_verification_sha256': verification[verifier.PIN],
        'branch_analysis_review_selection_membership_sha256':
            verification['branch_analysis_review_selection_membership_sha256'],
        'global_denominators': denominators,
        'original_population_count': len(population_rows),
        'original_supplied_selection_snapshot_ordinals': list(supplied),
        'chosen_snapshot_ordinals': list(chosen),
        'other_supplied_snapshot_ordinals': list(outside),
        'missing_selection_snapshot_ordinals': verification['missing_selection_snapshot_ordinals'],
        'chosen_snapshot_count': len(chosen), 'other_supplied_snapshot_count': len(outside),
        'snapshots': snapshot_rows, 'populations': population_rows, 'global_populations': global_rows,
        'retained_byte_denominators_conserved': True,
        'cohort_explicitly_chosen_by_operator': True,
        'cohort_and_other_supplied_selections_disjoint': True,
        'unavailable_selections_excluded_from_both_cohorts': True,
        'full_membership_and_joint_histogram_reconciled': True,
        'other_supplied_complement_unavailable_when_empty': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PIN, MAX_BYTES)


def project(files, package_pin, verification_pin, chosen_ordinals):
    """Pure package verification plus explicit cohort projection."""
    rows, verification = verifier.verify_files(files, package_pin)
    verifier._check(verification, verification_pin, verifier.PIN, verifier.FORMAT,
                    verifier.MAX_RECEIPT_BYTES)
    return _project(rows, verification, chosen_ordinals)


def preview(root, package_pin, verification_pin, chosen_ordinals, *, confirmed=False, extras=()):
    require(confirmed is True, 'Explicit local private cohort analysis confirmation required')
    rows, verification = verifier._read_package(root, package_pin, extras)
    verifier._check(verification, verification_pin, verifier.PIN, verifier.FORMAT,
                    verifier.MAX_RECEIPT_BYTES)
    return _project(rows, verification, chosen_ordinals)


def retain(*args, target, expected, confirmed=False, verify=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit local private cohort retention and independent preview digest required')
    target = review._path(target)
    result = preview(*args, confirmed=True, extras=[target])
    require(result[PIN] == expected, 'Original exact private cohort preview changed')
    raw = canonical(result)
    if not verify:
        operator._save(target, raw, MAX_BYTES)
    reviewop._repeat(target, raw, MAX_BYTES)
    return result


def page(value, expected, family, offset, limit):
    _check(value, expected, PIN, FORMAT, MAX_BYTES)
    require(family in FAMILIES, 'Explicit private cohort page family required')
    rows = value[family]
    require(isinstance(rows, list) and len(rows) <= tabular.MAX_POPULATIONS,
            'Exact bounded cohort page population required')
    matrix.integer(offset, 0, len(rows))
    matrix.integer(limit, 1, MAX_PAGE_ROWS)
    end = min(offset+limit, len(rows))
    return _seal({
        'format': PAGE, 'branch_analysis_review_selection_membership_tables_cohort_sha256': expected,
        'branch_analysis_review_selection_membership_tables_verification_sha256':
            value['branch_analysis_review_selection_membership_tables_verification_sha256'],
        'family': family, 'offset': offset, 'limit': limit,
        'original_row_count': len(rows), 'returned_row_count': end-offset,
        'remaining_row_count': len(rows)-end, 'next_offset': end if end < len(rows) else None,
        **{key: value[key] for key in ('global_denominators', 'original_population_count',
                                      'original_supplied_selection_snapshot_ordinals',
                                      'chosen_snapshot_ordinals', 'other_supplied_snapshot_ordinals',
                                      'missing_selection_snapshot_ordinals',
                                      'chosen_snapshot_count', 'other_supplied_snapshot_count')},
        'rows': rows[offset:end],
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PAGE_PIN, MAX_PAGE_BYTES)


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('preview', 'export', 'verify', 'page'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--retained-selection-membership-tables', type=Path, required=True)
        p.add_argument('--selection-membership-tables-sha256', required=True)
        p.add_argument('--verification-sha256', required=True)
        p.add_argument('--chosen-snapshot-ordinal', type=int, action='append', required=True)
        p.add_argument('--confirm-local-membership-table-verification', action='store_true', required=True)
        p.add_argument('--confirm-local-membership-cohort', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation in ('export', 'verify'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
        if operation == 'page':
            p.add_argument('--cohort-sha256', required=True)
            p.add_argument('--family', choices=FAMILIES, required=True)
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=10)
    a = parser.parse_args(argv)
    try:
        args = (a.retained_selection_membership_tables, a.selection_membership_tables_sha256,
                a.verification_sha256, a.chosen_snapshot_ordinal)
        if a.operation in ('export', 'verify'):
            result = retain(*args, target=a.output, expected=a.expected_sha256,
                            confirmed=True, verify=a.operation == 'verify')
        else:
            result = preview(*args, confirmed=True)
        key = PIN
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private cohort page disclosure required')
            result = page(result, a.cohort_sha256, a.family, a.offset, a.limit)
            key = PAGE_PIN
        print(canonical(result).decode('ascii') if a.show_private_json else result[key])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private cohort analysis refused; inspect exact package pins and chosen ordinals.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
