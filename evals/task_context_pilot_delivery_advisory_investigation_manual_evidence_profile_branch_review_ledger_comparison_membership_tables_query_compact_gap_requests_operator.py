"""Explicit local retrieval scopes for gaps in compact query coverage.

The operator does not rank or recommend evidence. A caller names the
original populations, original predicate ordinals, and required
measurement shape (individual counts, pair counts, or one joint batch).
We identify which requested observations were not supplied in any
actual compact packet and group the exact missing scopes into bounded
requests for the existing compact-query projection.

A request is not a permission grant, an external service call, or a
claim that the underlying evidence is available. The retained original
full query must still be independently replayed before generating
another compact packet. No request is automatically executed.
"""
from collections import defaultdict
from itertools import combinations
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_coverage_operator as coverage
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_operator as compact
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_verification_operator as verify
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_operator as query
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_verification_operator as verifier
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_operator as tabular
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

PREFIX = coverage.PREFIX + '-gap-requests'
FORMAT = PREFIX + '.v1'
PIN = 'branch_analysis_review_selection_membership_tables_query_compact_gap_requests_sha256'
PAGE = PREFIX + '-page.v1'
PAGE_PIN = 'branch_analysis_review_selection_membership_tables_query_compact_gap_requests_page_sha256'
MODES = ('counts', 'pairs', 'joint')
FAMILIES = ('targets', 'requests')
MAX_TARGET_POPULATIONS = 128
MAX_REQUESTS = 512
MAX_BYTES = 2 * 1024 * 1024
MAX_PAGE_BYTES = 256 * 1024
MAX_PAGE_ROWS = 100
FALSE_FIELDS = tuple(dict.fromkeys((*coverage.FALSE_FIELDS,
    'request_scope_inferred_without_explicit_target',
    'requested_observations_ranked_by_importance',
    'request_is_execution_authority',
    'request_is_external_distribution_permission',
    'request_packet_generated',
    'request_dispatched',
    'missing_observation_assumed_zero',
    'joint_observation_inferred_from_separate_packets',
    'request_budget_estimated_as_provider_token_count',
)))
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def _seal(value, key, maximum):
    value[key] = digest(value)
    require(0 < len(canonical(value)) <= maximum, 'Private gap request metadata exceeds byte budget')
    return value


def _exact_list(value, expected, message):
    require(type(value) is list and canonical(value) == canonical(expected), message)


def _identities(value):
    denominators = value['global_denominators']
    matrix.exact(denominators, verifier.DENOMINATORS)
    for count in denominators.values():
        matrix.integer(count, 0, tabular.MAX_COUNT)
    matrix.integer(denominators['original_artifact_count'], 0, tabular.membership.MAX_SOURCE_ROWS)
    matrix.integer(denominators['selected_candidate_count'], 0, tabular.membership.MAX_CANDIDATE_ROWS)
    identities = verifier._identities(denominators)
    ids = [row[0] for row in identities]
    require(value['original_population_count'] == len(ids) == len(set(ids)) <= tabular.MAX_POPULATIONS,
            'Exact original coordinate population denominator required')
    rows = value['populations']
    require(type(rows) is list and len(rows) == len(ids),
            'Exact original coverage population required')
    for identity, row in zip(identities, rows):
        _exact_list([row[key] for key in compact.IDENTITY_FIELDS[:5]], list(identity),
                    'Exact original coordinate identity required')
    return ids


def _scope(value, populations, ordinals, mode, per_request, max_requests, maximum):
    ids = _identities(value)
    count = matrix.integer(value['original_query_count'], 1, query.MAX_QUERIES)
    require(mode in MODES, 'Explicit gap measurement mode required')
    require(isinstance(populations, (tuple, list)) and 1 <= len(populations) <= MAX_TARGET_POPULATIONS
            and all(type(identity) is str and identity in ids for identity in populations)
            and list(populations) == [identity for identity in ids if identity in populations],
            'Explicit unique original-order target population identifiers required')
    require(isinstance(ordinals, (list, tuple)) and 1 <= len(ordinals) <= count
            and all(type(n) is int and 1 <= n <= count for n in ordinals)
            and list(ordinals) == sorted(set(ordinals)),
            'Explicit increasing original query ordinals required')
    if mode == 'pairs':
        require(len(ordinals) >= 2, 'Pair gap requests need at least two query ordinals')
    matrix.integer(per_request, 1, compact.MAX_POPULATIONS)
    matrix.integer(max_requests, 1, MAX_REQUESTS)
    matrix.integer(maximum, 1, compact.MAX_BYTES)
    return list(populations), list(ordinals), ids, count


def _packet_scopes(value, ids, count):
    packets = value['packets']
    size = matrix.integer(value['packet_count'], 2, coverage.MAX_PACKETS)
    require(type(packets) is list and len(packets) == size
            and value['packet_pair_count'] == size*(size-1)//2,
            'Exact original supplied compact packet population required')
    result = defaultdict(list)
    pins = set()
    for ordinal, packet in enumerate(packets, 1):
        matrix.exact(packet, ('packet_ordinal', 'compact_packet_sha256',
                             'standalone_verification_sha256', 'selected_population_ids',
                             'selected_query_ordinals'))
        require(type(packet['packet_ordinal']) is int and packet['packet_ordinal'] == ordinal
                and matrix.pin(packet['compact_packet_sha256'])
                and packet['compact_packet_sha256'] not in pins
                and matrix.pin(packet['standalone_verification_sha256']),
                'Exact distinct original packet identities required')
        pins.add(packet['compact_packet_sha256'])
        selected = packet['selected_population_ids']
        ordinals = packet['selected_query_ordinals']
        require(type(selected) is list and 1 <= len(selected) <= compact.MAX_POPULATIONS
                and selected == [identity for identity in ids if identity in selected],
                'Exact ordered packet population scope required')
        require(type(ordinals) is list and 1 <= len(ordinals) <= count
                and all(type(n) is int and 1 <= n <= count for n in ordinals)
                and ordinals == sorted(set(ordinals)), 'Exact original packet query scope required')
        for identity in selected:
            result[identity].append((ordinal, frozenset(ordinals)))
    return result


def _suppliers(scopes, ordinals):
    requested = set(ordinals)
    return [ordinal for ordinal, scope in scopes if requested <= scope]


def _check_observed_row(row, scopes, original_count):
    """Check coverage availability against actual retained packet scopes."""
    original = list(range(1, original_count+1))
    supplied = [n for n in original if _suppliers(scopes, [n])]
    unavailable = [n for n in original if n not in supplied]
    require(row['population_supplied'] is bool(scopes),
            'Coverage population availability differs from packet scope')
    _exact_list(row['supplying_packet_ordinals'], [ordinal for ordinal, _ in scopes],
                'Coverage population suppliers differ from packet scope')
    _exact_list(row['supplied_query_ordinals'], supplied,
                'Coverage supplied query population differs from packet scope')
    _exact_list(row['unavailable_query_ordinals'], unavailable,
                'Coverage unavailable query population differs from packet scope')
    require(type(row['query_measurements']) is list and len(row['query_measurements']) == len(supplied),
            'Coverage query measurement count differs')
    for n, measurement in zip(supplied, row['query_measurements']):
        require(type(measurement['query_ordinal']) is int and measurement['query_ordinal'] == n,
                'Coverage query identity differs')
        _exact_list(measurement['supplying_packet_ordinals'], _suppliers(scopes, [n]),
                    'Coverage query suppliers differ from packet scope')
    supplied_pairs, missing_pairs = [], []
    for a, b in combinations(original, 2):
        actual = _suppliers(scopes, [a, b])
        if actual:
            supplied_pairs.append((a, b, actual))
        else:
            missing_pairs.append((a, b))
    require(type(row['pair_measurements']) is list and len(row['pair_measurements']) == len(supplied_pairs)
            and type(row['unavailable_pair_measurements']) is list
            and len(row['unavailable_pair_measurements']) == len(missing_pairs),
            'Coverage pair availability differs from packet scope')
    for (a, b, actual), measurement in zip(supplied_pairs, row['pair_measurements']):
        _exact_list([measurement['left_query_ordinal'], measurement['right_query_ordinal']], [a, b],
                    'Coverage pair identity differs')
        _exact_list(measurement['supplying_packet_ordinals'], actual,
                    'Coverage pair suppliers differ from packet scope')
    for (a, b), measurement in zip(missing_pairs, row['unavailable_pair_measurements']):
        _exact_list([measurement['left_query_ordinal'], measurement['right_query_ordinal']], [a, b],
                    'Coverage missing pair identity differs')
    return supplied


def _targets(value, selected, ordinals, mode, scopes, count):
    rows = {row['population_id']: row for row in value['populations']}
    results = []
    for identity in selected:
        observed = scopes.get(identity, [])
        supplied = _check_observed_row(rows[identity], observed, count)
        counts = [{'query_ordinal': n, 'supplying_packet_ordinals': _suppliers(observed, [n])}
                  for n in ordinals]
        pairs = [{'query_ordinals': [a, b], 'supplying_packet_ordinals': _suppliers(observed, [a, b])}
                 for a, b in combinations(ordinals, 2)]
        joint = _suppliers(observed, ordinals)
        if mode == 'counts':
            missing = [[row['query_ordinal']] for row in counts if not row['supplying_packet_ordinals']]
        elif mode == 'pairs':
            missing = [row['query_ordinals'] for row in pairs if not row['supplying_packet_ordinals']]
        else:
            missing = [] if joint else [ordinals]
        results.append({
            'population_id': identity,
            'population_already_supplied': bool(observed),
            'original_population_supplied_query_count': len(supplied),
            'target_query_ordinals': ordinals,
            'target_query_availability': counts,
            'target_pair_availability': pairs,
            'target_joint_supplying_packet_ordinals': joint,
            'target_joint_observation_available': bool(joint),
            'missing_requested_query_scopes': missing,
            'requested_measurement_already_fully_available': not missing,
        })
    return results


def _request_rows(targets, mode, per_request, max_requests, maximum):
    # All request rows preserve the original population order and group
    # only identical explicitly missing query scopes. No ranking or
    # broader scope is inferred from measurement values.
    grouped = defaultdict(list)
    for row in targets:
        for missing in row['missing_requested_query_scopes']:
            grouped[tuple(missing)].append(row)
    results = []
    for ordinals in sorted(grouped, key=lambda ids: (len(ids), ids)):
        target_rows = grouped[ordinals]
        for offset in range(0, len(target_rows), per_request):
            selected = target_rows[offset:offset+per_request]
            require(len(results) < max_requests, 'Explicit gap request count budget exceeded; narrow target scope')
            actual_counts = sum(not entry['supplying_packet_ordinals']
                                for row in selected for entry in row['target_query_availability']
                                if entry['query_ordinal'] in ordinals)
            actual_pairs = sum(not entry['supplying_packet_ordinals']
                               for row in selected for entry in row['target_pair_availability']
                               if set(entry['query_ordinals']) <= set(ordinals))
            count = len(selected)*len(ordinals)
            pair_count = len(selected)*len(ordinals)*(len(ordinals)-1)//2
            results.append({
                'request_ordinal': len(results)+1,
                'population_ids': [row['population_id'] for row in selected],
                'query_ordinals': list(ordinals),
                'population_count': len(selected),
                'query_count': len(ordinals),
                'query_measurement_count': count,
                'pair_measurement_count': pair_count,
                'currently_unavailable_query_measurement_count': actual_counts,
                'currently_unavailable_pair_measurement_count': actual_pairs,
                'already_supplied_query_measurements_repeated_by_request': count-actual_counts,
                'already_supplied_pair_measurements_repeated_by_request': pair_count-actual_pairs,
                'requested_joint_batch_population_count': len(selected) if mode == 'joint' else 0,
                'maximum_compact_packet_bytes': maximum,
                'request_can_be_used_as_explicit_compact_projection_scope': True,
                'request_packet_generated': False,
                'request_dispatched': False,
            })
    expected = {(row['population_id'], tuple(ids)) for row in targets
                for ids in row['missing_requested_query_scopes']}
    actual = [(identity, tuple(row['query_ordinals'])) for row in results
              for identity in row['population_ids']]
    require(len(actual) == len(set(actual)) == len(expected) and set(actual) == expected,
            'Exact requested missing scope partition required')
    return results


def project(value, expected, populations, ordinals, mode, per_request, max_requests, maximum):
    verifier._check(value, expected, coverage.PIN, coverage.FORMAT, coverage.MAX_BYTES)
    require(all(value.get(key) is False for key in coverage.FALSE_FIELDS)
            and value['missing_measurements_are_unavailable_not_zero'] is True
            and value['joint_batch_requires_single_jointly_supplied_packet'] is True,
            'Exact nonauthorizing original compact coverage required')
    selected, selected_ordinals, ids, count = _scope(
        value, populations, ordinals, mode, per_request, max_requests, maximum)
    scopes = _packet_scopes(value, ids, count)
    targets = _targets(value, selected, selected_ordinals, mode, scopes, count)
    requests = _request_rows(targets, mode, per_request, max_requests, maximum)
    missing = sum(len(row['missing_requested_query_scopes']) for row in targets)
    requested = len(targets)*(len(selected_ordinals) if mode == 'counts' else
                              len(selected_ordinals)*(len(selected_ordinals)-1)//2 if mode == 'pairs' else 1)
    return _seal({
        'format': FORMAT,
        'branch_analysis_review_selection_membership_tables_query_compact_coverage_sha256': expected,
        **{key: value[key] for key in coverage.COMMON_FIELDS},
        'original_packet_count': value['packet_count'],
        'target_mode': mode,
        'target_population_ids': selected,
        'target_query_ordinals': selected_ordinals,
        'target_population_count': len(selected),
        'nontarget_population_count': len(ids)-len(selected),
        'target_query_count': len(selected_ordinals),
        'nontarget_query_count': count-len(selected_ordinals),
        'target_measurement_scope_count': requested,
        'target_missing_measurement_scope_count': missing,
        'target_already_available_measurement_scope_count': requested-missing,
        'target_populations_with_any_requested_gap': sum(bool(row['missing_requested_query_scopes']) for row in targets),
        'target_populations_fully_available': sum(not row['missing_requested_query_scopes'] for row in targets),
        'max_populations_per_request': per_request,
        'maximum_request_count': max_requests,
        'maximum_compact_packet_bytes': maximum,
        'request_count': len(requests),
        'targets': targets,
        'requests': requests,
        'request_scopes_partition_exact_explicitly_missing_targets': True,
        'request_order_is_canonical_not_priority': True,
        'individual_request_byte_budget_requires_original_compact_projection': True,
        'repeated_marginals_across_requests_must_not_be_summed_as_unique_evidence': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }, PIN, MAX_BYTES)


def preview(bindings, coverage_path, coverage_pin, populations, ordinals, mode,
            per_request, max_requests, maximum, *, confirmed=False, extras=()):
    require(confirmed is True and matrix.pin(coverage_pin),
            'Explicit local compact gap request confirmation and retained coverage digest required')
    path = review._path(coverage_path)
    value = coverage.preview(bindings, confirmed=True, extras=[path, *extras])
    require(value[coverage.PIN] == coverage_pin, 'Original exact retained compact coverage changed')
    raw = canonical(value)
    reviewop._repeat(path, raw, coverage.MAX_BYTES)
    result = project(value, coverage_pin, populations, ordinals, mode, per_request, max_requests, maximum)
    reviewop._repeat(path, raw, coverage.MAX_BYTES)
    return result


def retain(*args, target, expected, confirmed=False, verify_existing=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit local gap request retention and independent preview digest required')
    target = review._path(target)
    result = preview(*args, confirmed=True, extras=[target])
    require(result[PIN] == expected, 'Original exact private gap request preview changed')
    raw = canonical(result)
    if not verify_existing:
        operator._save(target, raw, MAX_BYTES)
    reviewop._repeat(target, raw, MAX_BYTES)
    return result


def page(value, expected, family, offset, limit):
    verifier._check(value, expected, PIN, FORMAT, MAX_BYTES)
    require(all(value.get(key) is False for key in FALSE_FIELDS) and family in FAMILIES,
            'Exact local private gap request page required')
    rows = value[family]
    matrix.integer(offset, 0, len(rows))
    matrix.integer(limit, 1, MAX_PAGE_ROWS)
    end = min(offset+limit, len(rows))
    return _seal({
        'format': PAGE,
        'branch_analysis_review_selection_membership_tables_query_compact_gap_requests_sha256': expected,
        'family': family, 'offset': offset, 'limit': limit,
        'original_row_count': len(rows), 'returned_row_count': end-offset,
        'remaining_row_count': len(rows)-end, 'next_offset': end if end < len(rows) else None,
        **{key: value[key] for key in ('target_mode', 'global_denominators', 'target_population_count',
                                      'target_query_count', 'target_measurement_scope_count',
                                      'target_missing_measurement_scope_count', 'request_count')},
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
        p.add_argument('--retained-compact-coverage', type=Path, required=True)
        p.add_argument('--compact-coverage-sha256', required=True)
        p.add_argument('--target-population-id', action='append', required=True)
        p.add_argument('--target-query-ordinal', type=int, action='append', required=True)
        p.add_argument('--target-mode', choices=MODES, required=True)
        p.add_argument('--max-populations-per-request', type=int, required=True)
        p.add_argument('--max-request-count', type=int, required=True)
        p.add_argument('--max-compact-packet-bytes', type=int, required=True)
        p.add_argument('--confirm-local-compact-gap-requests', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation in ('export', 'verify'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
        if operation == 'page':
            p.add_argument('--gap-requests-sha256', required=True)
            p.add_argument('--family', choices=FAMILIES, required=True)
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=10)
    a = parser.parse_args(argv)
    try:
        args = (a.packet, a.retained_compact_coverage, a.compact_coverage_sha256,
                a.target_population_id, a.target_query_ordinal, a.target_mode,
                a.max_populations_per_request, a.max_request_count, a.max_compact_packet_bytes)
        if a.operation in ('export', 'verify'):
            result = retain(*args, target=a.output, expected=a.expected_sha256,
                            confirmed=True, verify_existing=a.operation == 'verify')
        else:
            result = preview(*args, confirmed=True)
        key = PIN
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private gap request page disclosure required')
            result = page(result, a.gap_requests_sha256, a.family, a.offset, a.limit)
            key = PAGE_PIN
        print(canonical(result).decode('ascii') if a.show_private_json else result[key])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private compact gap requests refused; inspect exact coverage, target scope and budgets.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
