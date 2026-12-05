"""Deterministic bounded queries over independently verified private byte memberships.

An explicit query selects retained-byte membership groups by required and
excluded available snapshot ordinals and a closed selection-count range.
A batch is descriptive set arithmetic: each predicate is independent, its
matched and unmatched groups partition the retained population, and overlap
between predicates is counted explicitly rather than added as if disjoint.

No SQL, arbitrary code, user expressions, source coordinates, original
evidence access, authorization or reviewer agreement is inferred. Every
operation rechecks the local package and the independently supplied receipt,
verification and query specification digests.
"""
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_verification_operator as verifier
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_operator as tabular
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_operator as membership
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_operator as ledger
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

PREFIX = verifier.PREFIX + '-query'
SPEC = PREFIX + '-specification.v1'
FORMAT = PREFIX + '.v1'
PIN = 'branch_analysis_review_selection_membership_tables_query_sha256'
PAGE = PREFIX + '-page.v1'
PAGE_PIN = 'branch_analysis_review_selection_membership_tables_query_page_sha256'
MAX_QUERIES = 8
MAX_SPEC_BYTES = 32 * 1024
MAX_BYTES = 16 * 1024 * 1024
MAX_PAGE_BYTES = 1024 * 1024
MAX_PAGE_ROWS = 30
FAMILIES = ('queries', 'populations', 'global_populations')
SPEC_FIELDS = ('query_ordinal', 'required_snapshot_ordinals',
               'excluded_snapshot_ordinals', 'min_selected_snapshot_count',
               'max_selected_snapshot_count')
FALSE_FIELDS = tuple(dict.fromkeys((*verifier.FALSE_FIELDS,
    'query_matches_are_source_truth', 'query_matches_are_semantic_support',
    'query_matches_are_reviewer_agreement', 'query_order_is_priority',
    'query_matches_are_workflow_completion', 'query_matches_are_approval',
    'unavailable_selection_counted_as_empty', 'query_results_assumed_disjoint',
    'query_results_are_recommendations', 'arbitrary_query_code_executed',
)))
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _seal(value, key, maximum):
    value[key] = digest(value)
    require(0 < len(canonical(value)) <= maximum, 'Private query result exceeds byte budget')
    return value


def _check(value, expected, key, format_name, maximum):
    require(type(value) is dict and matrix.pin(expected),
            'Exact private query result and independent digest required')
    body = dict(value)
    actual = body.pop(key, None)
    require(actual == expected and digest(body) == expected
            and body.get('format') == format_name
            and all(body.get(field) is False for field in FALSE_FIELDS)
            and len(canonical(value)) <= maximum,
            'Exact nonauthorizing private query metadata required')
    return value


def _predicate(ordinal, required, excluded, minimum, maximum, supplied):
    supplied = membership._ordinal_population(supplied)
    require(bool(supplied), 'At least one available selection artifact is required')
    required = membership._ordinal_population(required)
    excluded = membership._ordinal_population(excluded)
    require(not set(required).intersection(excluded)
            and set(required).union(excluded) <= set(supplied),
            'Required and excluded ordinals must be disjoint available selections')
    minimum = matrix.integer(minimum, 0, len(supplied))
    maximum = matrix.integer(maximum, minimum, len(supplied))
    require(max(minimum, len(required)) <= min(maximum, len(supplied)-len(excluded)),
            'Explicit predicate has no feasible membership combination')
    return dict(zip(SPEC_FIELDS, (ordinal, list(required), list(excluded), minimum, maximum)))


def specification(package_pin, verification_pin, supplied, predicates):
    """Build the exact canonical query specification; no source files are read."""
    require(matrix.pin(package_pin) and matrix.pin(verification_pin)
            and isinstance(predicates, (tuple, list)) and 1 <= len(predicates) <= MAX_QUERIES,
            'Explicit bounded private query specification required')
    supplied = membership._ordinal_population(supplied)
    rows = []
    for ordinal, item in enumerate(predicates, 1):
        require(isinstance(item, (list, tuple)) and len(item) == 4,
                'Exact required/excluded ordinals and count range required')
        rows.append(_predicate(ordinal, *item, supplied))
    value = {
        'format': SPEC,
        'branch_analysis_review_selection_membership_tables_sha256': package_pin,
        'branch_analysis_review_selection_membership_tables_verification_sha256': verification_pin,
        'supplied_selection_snapshot_ordinals': list(supplied),
        'queries': rows,
    }
    validate_specification(value, digest(value), package_pin, verification_pin, supplied)
    return value


def validate_specification(value, expected, package_pin, verification_pin, supplied):
    matrix.exact(value, ('format', 'branch_analysis_review_selection_membership_tables_sha256',
                         'branch_analysis_review_selection_membership_tables_verification_sha256',
                         'supplied_selection_snapshot_ordinals', 'queries'))
    supplied = membership._ordinal_population(supplied)
    require(matrix.pin(expected) and matrix.pin(package_pin) and matrix.pin(verification_pin)
            and value['format'] == SPEC and digest(value) == expected
            and len(canonical(value)) <= MAX_SPEC_BYTES
            and value['branch_analysis_review_selection_membership_tables_sha256'] == package_pin
            and value['branch_analysis_review_selection_membership_tables_verification_sha256'] == verification_pin
            and value['supplied_selection_snapshot_ordinals'] == list(supplied)
            and isinstance(value['queries'], list) and 1 <= len(value['queries']) <= MAX_QUERIES,
            'Exact independently pinned query specification and available population required')
    # Reject repeated exact predicate fields. Distinct predicates may
    # still be logically equivalent or match the same retained bytes.
    seen = set()
    for ordinal, row in enumerate(value['queries'], 1):
        matrix.exact(row, SPEC_FIELDS)
        require(type(row['query_ordinal']) is int
                and row == _predicate(ordinal, *(row[field] for field in SPEC_FIELDS[1:]), supplied),
                'Exact ordered private query predicate required')
        identity = canonical({key: row[key] for key in SPEC_FIELDS[1:]})
        require(identity not in seen, 'Repeated private query predicate refused')
        seen.add(identity)
    return value


def matches(group, predicate):
    values = set(group)
    return (set(predicate['required_snapshot_ordinals']) <= values
            and not values.intersection(predicate['excluded_snapshot_ordinals'])
            and predicate['min_selected_snapshot_count'] <= len(values)
                <= predicate['max_selected_snapshot_count'])


def _group_rows(counts):
    return [{'selected_snapshot_ordinals': list(group), 'distinct_byte_count': counts[group]}
            for group in sorted(counts, key=lambda group: (len(group), group))]


def _distribution(counts, supplied):
    """Preserve complete selection-count histogram and every observed snapshot count."""
    result = Counter()
    for group, size in counts.items():
        result[len(group)] += size
    return {
        'distinct_byte_count': sum(counts.values()),
        'membership_groups': _group_rows(counts),
        'selected_snapshot_count_histogram': [
            {'selected_snapshot_count': i, 'distinct_byte_count': result[i]}
            for i in range(len(supplied)+1)],
        'selected_distinct_byte_count_by_snapshot': [
            {'snapshot_ordinal': ordinal,
             'distinct_byte_count': sum(size for group, size in counts.items() if ordinal in group)}
            for ordinal in supplied],
    }


def _pair(counts, first, second):
    a = b = shared = 0
    for group, size in counts.items():
        left, right = matches(group, first), matches(group, second)
        if left:
            a += size
        if right:
            b += size
        if left and right:
            shared += size
    total = sum(counts.values())
    require(shared <= min(a, b) and a+b-shared <= total,
            'Exact query overlap must remain inside retained population')
    return {
        'left_query_ordinal': first['query_ordinal'],
        'right_query_ordinal': second['query_ordinal'],
        'left_matched_distinct_byte_count': a, 'right_matched_distinct_byte_count': b,
        'shared_matched_distinct_byte_count': shared,
        'left_only_matched_distinct_byte_count': a-shared,
        'right_only_matched_distinct_byte_count': b-shared,
        'either_matched_distinct_byte_count': a+b-shared,
        'neither_matched_distinct_byte_count': total-a-b+shared,
        'exact_matched_retained_byte_sets_equal': a == b == shared,
    }


def describe(retained, groups, supplied, predicates):
    """Evaluate validated predicates against complete membership groups."""
    supplied = membership._ordinal_population(supplied)
    require(bool(supplied) and isinstance(predicates, list) and 1 <= len(predicates) <= MAX_QUERIES,
            'Explicit bounded available private query population required')
    original = membership._describe(retained, groups, supplied)
    results, matched_sets = [], Counter()
    for predicate in predicates:
        matched, unmatched = Counter(), Counter()
        for group, size in groups.items():
            (matched if matches(group, predicate) else unmatched)[group] = size
        require(matched + unmatched == groups and not set(matched).intersection(unmatched),
                'Exact disjoint matched and unmatched membership partition required')
        first, second = _distribution(matched, supplied), _distribution(unmatched, supplied)
        require(first['distinct_byte_count'] + second['distinct_byte_count'] == retained,
                'Exact query retained-byte denominator required')
        for a, b, full in zip(first['selected_snapshot_count_histogram'],
                              second['selected_snapshot_count_histogram'],
                              original['selected_snapshot_count_histogram']):
            require(a['distinct_byte_count'] + b['distinct_byte_count'] == full['distinct_byte_count'],
                    'Query histogram partition must reproduce original')
        for a, b, full in zip(first['selected_distinct_byte_count_by_snapshot'],
                              second['selected_distinct_byte_count_by_snapshot'],
                              original['selected_distinct_byte_count_by_snapshot']):
            require(a['distinct_byte_count'] + b['distinct_byte_count'] == full['distinct_byte_count'],
                    'Query snapshot partition must reproduce original')
        results.append({
            'query_ordinal': predicate['query_ordinal'],
            'matched': first, 'unmatched': second,
            'matched_membership_group_count': len(matched),
            'unmatched_membership_group_count': len(unmatched),
        })
    for group, size in groups.items():
        identity = tuple(predicate['query_ordinal'] for predicate in predicates if matches(group, predicate))
        matched_sets[identity] += size
    require(sum(matched_sets.values()) == retained,
            'Exact whole-query-batch membership partition required')
    pairs = [_pair(groups, left, right) for left, right in combinations(predicates, 2)]
    for row in results:
        ordinal = row['query_ordinal']
        require(sum(size for group, size in matched_sets.items() if ordinal in group)
                == row['matched']['distinct_byte_count'],
                'Exact batch membership must reproduce individual query count')
    for pair in pairs:
        left, right = pair['left_query_ordinal'], pair['right_query_ordinal']
        require(sum(size for group, size in matched_sets.items() if left in group and right in group)
                == pair['shared_matched_distinct_byte_count'],
                'Exact batch membership must reproduce pair intersection')
    return {
        'retained_distinct_byte_count': retained,
        'original_membership_group_count': len(groups),
        'original_full_membership': original,
        'query_results': results, 'query_pairs': pairs,
        'query_batch_membership_groups': [
            {'matched_query_ordinals': list(group), 'distinct_byte_count': matched_sets[group]}
            for group in sorted(matched_sets, key=lambda group: (len(group), group))],
        'matched_at_least_one_query_distinct_byte_count': retained-matched_sets[()],
        'matched_no_query_distinct_byte_count': matched_sets[()],
        'matched_every_query_distinct_byte_count': matched_sets[tuple(
            predicate['query_ordinal'] for predicate in predicates)],
    }


def _sum_descriptions(values, supplied, predicates):
    groups = Counter()
    retained = 0
    for value in values:
        groups.update(membership._counter(value['original_full_membership']))
        retained += value['retained_distinct_byte_count']
    return describe(retained, groups, supplied, predicates)


def _check_partition(total, copied, marker, supplied):
    membership._partition(total['original_full_membership'], copied['original_full_membership'],
                          marker['original_full_membership'], supplied)
    for result, a, b in zip(total['query_results'], copied['query_results'], marker['query_results']):
        require(result['query_ordinal'] == a['query_ordinal'] == b['query_ordinal'],
                'Exact copied and marker query identities required')
        for family in ('matched', 'unmatched'):
            groups = lambda item: Counter({tuple(row['selected_snapshot_ordinals']): row['distinct_byte_count']
                                           for row in item[family]['membership_groups']})
            require(groups(result) == groups(a) + groups(b)
                    and result[family]['distinct_byte_count'] ==
                        a[family]['distinct_byte_count'] + b[family]['distinct_byte_count'],
                    'Exact copied and marker query membership partition required')
    for row, a, b in zip(total['query_pairs'], copied['query_pairs'], marker['query_pairs']):
        for key in row:
            if key.endswith('_ordinal'):
                require(row[key] == a[key] == b[key], 'Exact copied and marker query pair identity required')
            elif key == 'exact_matched_retained_byte_sets_equal':
                require(row[key] is (a[key] and b[key]), 'Exact query pair set equality partition required')
            else:
                require(row[key] == a[key] + b[key], 'Exact copied and marker query pair count partition required')
    batch = lambda item: Counter({tuple(row['matched_query_ordinals']): row['distinct_byte_count']
                                 for row in item['query_batch_membership_groups']})
    require(batch(total) == batch(copied) + batch(marker),
            'Exact copied and marker whole-query-batch membership partition required')


def _project(rows, verification, spec, spec_pin):
    package_pin = verification['branch_analysis_review_selection_membership_tables_sha256']
    verification_pin = verification[verifier.PIN]
    supplied = verification['supplied_selection_snapshot_ordinals']
    validate_specification(spec, spec_pin, package_pin, verification_pin, supplied)
    predicates = spec['queries']
    groups = defaultdict(Counter)
    for row in rows[tabular.GROUPS]:
        identity = row['population_id']
        group = tuple(row['selected_snapshot_ordinals'])
        require(group not in groups[identity], 'Repeated original private group refused')
        groups[identity][group] = matrix.integer(row['distinct_byte_count'], 1, tabular.MAX_COUNT)
    result, global_rows, original_rows, by_identity = [], [], defaultdict(list), {}
    for original in rows[tabular.POPULATIONS]:
        identity = original['population_id']
        value = describe(original['retained_distinct_byte_count'], groups[identity], supplied, predicates)
        for key in ('selected_at_least_once_distinct_byte_count',
                    'selected_in_every_supplied_selection_distinct_byte_count',
                    'selected_in_no_supplied_selection_distinct_byte_count'):
            require(value['original_full_membership'][key] == original[key],
                    'Exact original retained membership denominator required')
        row = {key: original[key] for key in ('population_id', 'scope', 'population_kind',
                                             'artifact_ordinal', 'portable_reference',
                                             'original_coordinate_space_bytes')}
        row.update(value)
        result.append(row)
        by_identity[identity] = value
        kind = original['population_kind']
        if original['scope'] == 'global':
            global_rows.append(row)
        else:
            original_rows[kind].append(value)
    require(len(result) == verification['population_count']
            and [row['population_kind'] for row in global_rows] == list(membership.KINDS),
            'Exact complete original coordinate population required')
    for kind in membership.KINDS:
        require(by_identity['global-'+kind] == _sum_descriptions(original_rows[kind], supplied, predicates),
                'Global query groups must reproduce original coordinate populations')
    globals_original = {row['population']: {k: v for k, v in row.items() if k != 'population'}
                        for row in verification['global_membership_populations']}
    for kind in membership.KINDS:
        require(by_identity['global-'+kind]['original_full_membership'] == globals_original[kind],
                'Full retained membership must reproduce verified package population')
    _check_partition(by_identity['global-candidate'], by_identity['global-copied_candidate'],
                     by_identity['global-marker_candidate'], supplied)
    denominators = verification['global_denominators']
    for i in range(1, denominators['selected_candidate_count']+1):
        prefix = 'candidate-%03d-' % i
        _check_partition(by_identity[prefix+'candidate'], by_identity[prefix+'copied_candidate'],
                         by_identity[prefix+'marker_candidate'], supplied)
    return _seal({
        'format': FORMAT,
        'branch_analysis_review_selection_membership_tables_sha256': package_pin,
        'branch_analysis_review_selection_membership_tables_verification_sha256': verification_pin,
        'private_membership_query_specification_bytes_sha256': spec_pin,
        'global_denominators': denominators,
        'supplied_selection_snapshot_ordinals': supplied,
        'missing_selection_snapshot_ordinals': verification['missing_selection_snapshot_ordinals'],
        'query_count': len(predicates), 'query_pair_count': len(predicates)*(len(predicates)-1)//2,
        'original_population_count': len(result), 'queries': predicates,
        'populations': result, 'global_populations': global_rows,
        'explicit_fixed_predicate_language_only': True,
        'retained_byte_denominators_conserved': True,
        'query_batch_membership_and_pair_overlap_reconciled': True,
        'query_matched_and_unmatched_histograms_reconciled': True,
        'unavailable_selections_excluded_from_predicates': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PIN, MAX_BYTES)


def project(files, package_pin, verification_pin, spec, spec_pin):
    rows, verification = verifier.verify_files(files, package_pin)
    verifier._check(verification, verification_pin, verifier.PIN, verifier.FORMAT,
                    verifier.MAX_RECEIPT_BYTES)
    return _project(rows, verification, spec, spec_pin)


def preview(root, package_pin, verification_pin, spec_path, spec_pin, *, confirmed=False, extras=()):
    require(confirmed is True, 'Explicit local private membership query confirmation required')
    spec_path = review._path(spec_path)
    rows, verification = verifier._read_package(root, package_pin, [spec_path, *extras])
    verifier._check(verification, verification_pin, verifier.PIN, verifier.FORMAT,
                    verifier.MAX_RECEIPT_BYTES)
    raw, spec = reviewop._read(spec_path, spec_pin, MAX_SPEC_BYTES)
    value = _project(rows, verification, spec, spec_pin)
    reviewop._repeat(spec_path, raw, MAX_SPEC_BYTES)
    return value


def retain(*args, target, expected, confirmed=False, verify=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit local private query retention and independent preview digest required')
    target = review._path(target)
    result = preview(*args, confirmed=True, extras=[target])
    require(result[PIN] == expected, 'Original exact private query preview changed')
    raw = canonical(result)
    if not verify:
        operator._save(target, raw, MAX_BYTES)
    reviewop._repeat(target, raw, MAX_BYTES)
    return result


def page(value, expected, family, offset, limit):
    _check(value, expected, PIN, FORMAT, MAX_BYTES)
    require(family in FAMILIES, 'Explicit private query page family required')
    rows = value[family]
    require(isinstance(rows, list) and len(rows) <= tabular.MAX_POPULATIONS,
            'Exact bounded private query page population required')
    matrix.integer(offset, 0, len(rows))
    matrix.integer(limit, 1, MAX_PAGE_ROWS)
    end = min(offset+limit, len(rows))
    return _seal({
        'format': PAGE, 'branch_analysis_review_selection_membership_tables_query_sha256': expected,
        'branch_analysis_review_selection_membership_tables_verification_sha256':
            value['branch_analysis_review_selection_membership_tables_verification_sha256'],
        'private_membership_query_specification_bytes_sha256':
            value['private_membership_query_specification_bytes_sha256'],
        'family': family, 'offset': offset, 'limit': limit,
        'original_row_count': len(rows), 'returned_row_count': end-offset,
        'remaining_row_count': len(rows)-end, 'next_offset': end if end < len(rows) else None,
        **{key: value[key] for key in ('global_denominators', 'supplied_selection_snapshot_ordinals',
                                      'missing_selection_snapshot_ordinals', 'query_count',
                                      'query_pair_count', 'original_population_count')},
        'rows': rows[offset:end],
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PAGE_PIN, MAX_PAGE_BYTES)


def _parse_ordinal_set(label):
    require(type(label) is str and len(label) <= 24,
            'Use none or an increasing underscore-separated set such as s1_s3')
    return verifier._decode_cell(label, 'ordinal_set', False)


def parse_predicate(fields):
    require(isinstance(fields, (tuple, list)) and len(fields) == 4,
            'Explicit required/excluded ordinal sets and integer bounds required')
    required, excluded, minimum, maximum = fields
    return (_parse_ordinal_set(required), _parse_ordinal_set(excluded),
            verifier._decode_cell(minimum, 'count', False),
            verifier._decode_cell(maximum, 'count', False))


def specification_preview(root, package_pin, verification_pin, predicates, *,
                          confirmed=False, target=None):
    """Author a specification against actual available selection identities."""
    require(confirmed is True, 'Explicit local private query specification authoring required')
    extras = [] if target is None else [review._path(target)]
    _, verification = verifier._read_package(root, package_pin, extras)
    verifier._check(verification, verification_pin, verifier.PIN, verifier.FORMAT,
                    verifier.MAX_RECEIPT_BYTES)
    return specification(package_pin, verification_pin,
                         verification['supplied_selection_snapshot_ordinals'], predicates)


def retain_specification(root, package_pin, verification_pin, predicates, *,
                         target, expected, confirmed=False, verify=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit local specification retention and independent preview digest required')
    target = review._path(target)
    value = specification_preview(root, package_pin, verification_pin, predicates,
                                  confirmed=True, target=target)
    require(digest(value) == expected, 'Original exact private query specification preview changed')
    raw = canonical(value)
    if not verify:
        operator._save(target, raw, MAX_SPEC_BYTES)
    reviewop._repeat(target, raw, MAX_SPEC_BYTES)
    return value


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('spec-preview', 'spec-export', 'spec-verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--retained-selection-membership-tables', type=Path, required=True)
        p.add_argument('--selection-membership-tables-sha256', required=True)
        p.add_argument('--verification-sha256', required=True)
        p.add_argument('--predicate', nargs=4, action='append', required=True,
                       metavar=('REQUIRED', 'EXCLUDED', 'MIN', 'MAX'))
        p.add_argument('--confirm-local-membership-table-verification', action='store_true', required=True)
        p.add_argument('--confirm-local-membership-query-specification', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'spec-preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    for operation in ('preview', 'export', 'verify', 'page'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--retained-selection-membership-tables', type=Path, required=True)
        p.add_argument('--selection-membership-tables-sha256', required=True)
        p.add_argument('--verification-sha256', required=True)
        p.add_argument('--query-specification', type=Path, required=True)
        p.add_argument('--query-specification-sha256', required=True)
        p.add_argument('--confirm-local-membership-table-verification', action='store_true', required=True)
        p.add_argument('--confirm-local-membership-query', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation in ('export', 'verify'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
        if operation == 'page':
            p.add_argument('--query-sha256', required=True)
            p.add_argument('--family', choices=FAMILIES, required=True)
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=1)
    a = parser.parse_args(argv)
    try:
        if a.operation.startswith('spec-'):
            args = (a.retained_selection_membership_tables, a.selection_membership_tables_sha256,
                    a.verification_sha256, [parse_predicate(fields) for fields in a.predicate])
            value = (specification_preview(*args, confirmed=True) if a.operation == 'spec-preview'
                     else retain_specification(*args, target=a.output, expected=a.expected_sha256,
                                               confirmed=True, verify=a.operation == 'spec-verify'))
            print(canonical(value).decode('ascii') if a.show_private_json else digest(value))
            return 0
        args = (a.retained_selection_membership_tables, a.selection_membership_tables_sha256,
                a.verification_sha256, a.query_specification, a.query_specification_sha256)
        if a.operation in ('export', 'verify'):
            result = retain(*args, target=a.output, expected=a.expected_sha256,
                            confirmed=True, verify=a.operation == 'verify')
        else:
            result = preview(*args, confirmed=True)
        key = PIN
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private query page disclosure required')
            result = page(result, a.query_sha256, a.family, a.offset, a.limit)
            key = PAGE_PIN
        print(canonical(result).decode('ascii') if a.show_private_json else result[key])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private membership query refused; inspect exact package pins and bounded predicates.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
