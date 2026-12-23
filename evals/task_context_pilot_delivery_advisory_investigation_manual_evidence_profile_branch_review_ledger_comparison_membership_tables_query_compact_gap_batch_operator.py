"""Fulfill an explicit bounded batch of retained compact gap requests.

The single-request operator reproduces a full private query for each
request. This batch operator independently replays the original inputs
once, generates only the explicitly selected request ordinals, checks
every resulting compact packet and reconciles the new coverage set.
It retains a new coverage report and the remaining gap roster alongside
the new packets, without widening scope, dropping prior packets,
automatically choosing requests or transmitting data.

The output directory is private. All bytes and budgets are checked
before writing. Exclusive file custody does not claim an atomic
multi-file filesystem transaction if a write fails.
"""
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_fulfillment_operator as fulfillment
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_requests_operator as gap
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_coverage_operator as coverage
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_operator as compact
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_operator as query
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

PREFIX = gap.PREFIX + '-batch-fulfillment'
FORMAT = PREFIX + '.v1'
PIN = 'branch_analysis_review_selection_membership_tables_query_compact_gap_batch_sha256'
RECEIPT = 'private-gap-batch-receipt.json'
COVERAGE = 'private-updated-compact-coverage.json'
REMAINING = 'private-remaining-gap-requests.json'
MAX_RECEIPT_BYTES = 256 * 1024
MAX_NEW_PACKETS = coverage.MAX_PACKETS - 2
MAX_BYTES = MAX_NEW_PACKETS * compact.MAX_BYTES + coverage.MAX_BYTES + gap.MAX_BYTES + MAX_RECEIPT_BYTES
# Standalone coverage never reads the full query. Batch fulfillment
# does, so its receipt must not inherit those downstream-only denials.
DOWNSTREAM_ONLY_FIELDS = frozenset((
    'original_query_report_opened', 'original_table_package_opened',
    'original_query_specification_opened',
    'original_snapshot_membership_groups_reconstructed',
    'original_membership_group_counts_independently_reproduced',
    'omitted_population_arithmetic_verified', 'omitted_predicate_arithmetic_verified',
    'selected_predicates_reexecuted_against_original_membership',
))
FALSE_FIELDS = tuple(dict.fromkeys((*(field for field in coverage.FALSE_FIELDS
                                     if field not in DOWNSTREAM_ONLY_FIELDS),
    'request_selection_inferred',
    'request_scope_enlarged',
    'original_packet_dropped',
    'request_packet_dispatched',
    'package_authorizes_external_distribution',
    'all_original_source_evidence_replayed',
    'atomic_multi_file_write_guaranteed',
    'missing_target_assumed_zero',
    'remaining_gap_roster_is_automatic_execution_instruction',
)))
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _packet_name(ordinal):
    matrix.integer(ordinal, 1, gap.MAX_REQUESTS)
    return 'private-fulfilled-request-%03d.json' % ordinal


def _selected(plan, prior, ordinals):
    count = matrix.integer(plan['request_count'], 0, gap.MAX_REQUESTS)
    capacity = coverage.MAX_PACKETS-len(prior)
    require(isinstance(ordinals, (list, tuple))
            and 1 <= len(ordinals) <= capacity
            and all(type(n) is int and 1 <= n <= count for n in ordinals)
            and list(ordinals) == sorted(set(ordinals)),
            'Explicit unique increasing request ordinals within remaining packet capacity required')
    return [fulfillment._request(plan, n) for n in ordinals]


def _missing_cells(plan):
    """The exact explicitly requested measurement scopes, never byte counts."""
    rows = plan['targets']
    require(type(rows) is list and len(rows) == plan['target_population_count'],
            'Exact complete target population required')
    items = [(row['population_id'], tuple(scope)) for row in rows
             for scope in row['missing_requested_query_scopes']]
    require(len(items) == len(set(items)) == plan['target_missing_measurement_scope_count'],
            'Exact unique missing target measurement scope denominator required')
    return set(items)


def _request_cells(requests):
    items = [(identity, tuple(row['query_ordinals'])) for row in requests
             for identity in row['population_ids']]
    require(len(items) == len(set(items)), 'Selected requests must not repeat a missing measurement scope')
    return set(items)


def _coverage_delta(before, after):
    """Preserve supplied/unavailable measurement counts, not source-byte totals."""
    first = before['coverage_counts']
    second = after['coverage_counts']
    result = {}
    for family in ('population', 'query_measurement', 'pair_measurement'):
        original = 'original_'+family+'_count'
        supplied = 'supplied_'+family+'_count'
        unavailable = 'unavailable_'+family+'_count'
        require(first[original] == second[original]
                and first[supplied]+first[unavailable] == first[original]
                and second[supplied]+second[unavailable] == second[original]
                and first[supplied] <= second[supplied]
                and first[unavailable] >= second[unavailable],
                'Adding exact compact packets must conserve original coverage denominators')
        result[family] = {
            'original_count': first[original],
            'previously_supplied_count': first[supplied],
            'newly_supplied_count': second[supplied]-first[supplied],
            'updated_supplied_count': second[supplied],
            'remaining_unavailable_count': second[unavailable],
        }
    for field in ('populations_with_joint_batch_for_all_original_queries',):
        # A joint covering all original predicates cannot be lost by
        # adding more packets. The narrower joint-for-supplied-queries
        # metric is deliberately not monotonic: its target may expand.
        require(first[field] <= second[field],
                'Previously observed full original joint batch cannot be lost')
    result['joint_batches_for_all_original_queries'] = {
        'previous_count': first['populations_with_joint_batch_for_all_original_queries'],
        'updated_count': second['populations_with_joint_batch_for_all_original_queries'],
    }
    result['joint_batches_for_currently_supplied_queries'] = {
        'previous_count': first['populations_with_joint_batch_for_supplied_queries'],
        'updated_count': second['populations_with_joint_batch_for_supplied_queries'],
        'target_scope_may_expand': True,
    }
    return result


def _updated_plan(plan, compared):
    return gap.project(
        compared, compared[coverage.PIN], plan['target_population_ids'],
        plan['target_query_ordinals'], plan['target_mode'],
        plan['max_populations_per_request'], plan['maximum_request_count'],
        plan['maximum_compact_packet_bytes'])


def _assemble_expected(plan, plan_pin, full_pin, prior, before, ordinals, packets, maximum):
    """Assemble deterministic batch bytes from exact supplied projections.

    Original fulfillment calls this only after full-query replay.
    A standalone verifier may compare these expected bytes with an
    independently retained package; that does not reestablish the
    original receipt's full-query replay assertion.
    """
    matrix.integer(maximum, 1, MAX_BYTES)
    selected = _selected(plan, prior, ordinals)
    require(isinstance(packets, (list, tuple)) and len(packets) == len(selected),
            'Exact complete selected compact packet population required')
    original_missing = _missing_cells(plan)
    fulfilled = _request_cells(selected)
    require(fulfilled <= original_missing, 'Every selected request must bind an exact original gap')
    files = {}
    limits = {}
    new = []
    packet_rows = []
    seen = {expected for _, expected in prior}
    for request, packet in zip(selected, packets):
        ordinal = request['request_ordinal']
        require(canonical(packet['selected_population_ids']) == canonical(request['population_ids'])
                and canonical(packet['selected_query_ordinals']) == canonical(request['query_ordinals'])
                and packet['maximum_packet_bytes'] == request['maximum_compact_packet_bytes']
                and packet['branch_analysis_review_selection_membership_tables_query_sha256'] == full_pin,
                'Fulfilled packet differs from exact original request scope or budget')
        pin = packet[compact.PIN]
        require(pin not in seen, 'Distinct new packet identity required for every selected request')
        seen.add(pin)
        name = _packet_name(ordinal)
        raw = canonical(packet)
        files[name] = raw
        limits[name] = compact.MAX_BYTES
        new.append((packet, pin))
        packet_rows.append({
            'original_request_ordinal': ordinal,
            'updated_packet_ordinal': len(prior)+len(new),
            'name': name,
            'compact_packet_sha256': pin,
            'compact_packet_bytes_sha256': digest(packet),
            'byte_count': len(raw),
            'population_ids': request['population_ids'],
            'query_ordinals': request['query_ordinals'],
            'maximum_compact_packet_bytes': request['maximum_compact_packet_bytes'],
            'fulfilled_target_measurement_scope_count': len(request['population_ids']),
        })
    # Reconciliation validates every added packet in context; no prior
    # packets are removed merely to satisfy the eight-packet cap.
    after = coverage.project([*prior, *new])
    require(after['packet_count'] == len(prior)+len(new) <= coverage.MAX_PACKETS,
            'Exact updated compact packet population required')
    remaining = _updated_plan(plan, after)
    require(_missing_cells(remaining) == original_missing-fulfilled,
            'Updated target gaps must equal exactly the unfulfilled original scopes')
    for key in ('target_mode', 'target_population_ids', 'target_query_ordinals',
                'target_measurement_scope_count', 'max_populations_per_request',
                'maximum_request_count', 'maximum_compact_packet_bytes'):
        require(canonical(remaining[key]) == canonical(plan[key]),
                'Remaining gap roster must preserve the exact original target and budgets')
    files[COVERAGE] = canonical(after)
    files[REMAINING] = canonical(remaining)
    limits[COVERAGE] = coverage.MAX_BYTES
    limits[REMAINING] = gap.MAX_BYTES
    result = {
        'format': FORMAT,
        'branch_analysis_review_selection_membership_tables_query_compact_gap_requests_sha256': plan_pin,
        'branch_analysis_review_selection_membership_tables_query_sha256': full_pin,
        'previous_compact_coverage_sha256': before[coverage.PIN],
        'updated_compact_coverage_sha256': after[coverage.PIN],
        'remaining_gap_requests_sha256': remaining[gap.PIN],
        'previous_compact_packet_sha256s': [pin for _, pin in prior],
        'new_compact_packet_sha256s': [pin for _, pin in new],
        'updated_compact_packet_sha256s': [pin for _, pin in [*prior, *new]],
        'previous_packet_count': len(prior),
        'new_packet_count': len(new),
        'updated_packet_count': len(prior)+len(new),
        'remaining_packet_capacity': coverage.MAX_PACKETS-len(prior)-len(new),
        'original_request_count': plan['request_count'],
        'selected_original_request_ordinals': list(ordinals),
        'unselected_original_request_ordinals': [
            n for n in range(1, plan['request_count']+1) if n not in ordinals],
        'remaining_request_count': remaining['request_count'],
        'remaining_request_ordinals_recomputed_for_updated_roster': True,
        'target_mode': plan['target_mode'],
        'target_population_ids': plan['target_population_ids'],
        'target_query_ordinals': plan['target_query_ordinals'],
        'original_target_measurement_scope_count': plan['target_measurement_scope_count'],
        'previous_target_missing_measurement_scope_count': len(original_missing),
        'fulfilled_target_measurement_scope_count': len(fulfilled),
        'remaining_target_missing_measurement_scope_count': len(original_missing-fulfilled),
        'coverage_measurement_delta': _coverage_delta(before, after),
        'new_packets': packet_rows,
        'maximum_package_bytes': maximum,
        'files': handoffop._manifest(files),
        'prior_packets_reproduced_from_original_full_query': True,
        'only_explicit_selected_original_requests_fulfilled': True,
        'updated_coverage_independently_reconciled': True,
        'remaining_gaps_recomputed_from_updated_packet_scopes': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    files[RECEIPT] = canonical(result)
    limits[RECEIPT] = MAX_RECEIPT_BYTES
    handoffop._bounded(files, limits, maximum)
    return files, limits, result


def _package(plan, plan_pin, full, full_pin, prior, ordinals, maximum):
    matrix.integer(maximum, 1, MAX_BYTES)
    before = fulfillment._validate_replay(plan, plan_pin, full, full_pin, prior)
    selected = _selected(plan, prior, ordinals)
    packets = [fulfillment._project_request(plan, full, full_pin, prior, row['request_ordinal'])
               for row in selected]
    return _assemble_expected(plan, plan_pin, full_pin, prior, before, ordinals, packets, maximum)


def project(plan, plan_pin, full, full_pin, prior, ordinals, maximum):
    """Pure exact batch projection; returns fixed private files and receipt."""
    files, _, result = _package(plan, plan_pin, full, full_pin, prior, ordinals, maximum)
    return files, result


@replay.unchanged_sources
def _material(gap_args, plan_path, plan_pin, query_args, full_path, full_pin,
              ordinals, maximum, *, confirmed=False, extras=()):
    require(confirmed is True, 'Explicit local bounded batch gap fulfillment confirmation required')
    plan, full, prior, recheck = fulfillment._load(
        gap_args, plan_path, plan_pin, query_args, full_path, full_pin,
        confirmed=True, extras=extras)
    files, limits, receipt = _package(plan, plan_pin, full, full_pin, prior, ordinals, maximum)
    recheck()
    return files, limits, receipt


def preview(*args, confirmed=False):
    return _material(*args, confirmed=confirmed)[2]


def retain(*args, target, expected, confirmed=False, verify_existing=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit private batch retention and independent preview digest required')
    root = clientop._root(Path(target), verify=verify_existing)
    files, limits, result = _material(*args, confirmed=True, extras=[root])
    require(result[PIN] == expected, 'Original exact private batch fulfillment preview changed')
    handoffop._write(root, files, limits, verify_existing)
    return result


def main(argv=None):
    parser = profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=profile._Parser)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--packet', nargs=2, action='append', required=True, metavar=('PATH', 'SHA256'))
        p.add_argument('--retained-compact-coverage', type=Path, required=True)
        p.add_argument('--compact-coverage-sha256', required=True)
        p.add_argument('--target-population-id', action='append', required=True)
        p.add_argument('--target-query-ordinal', type=int, action='append', required=True)
        p.add_argument('--target-mode', choices=gap.MODES, required=True)
        p.add_argument('--max-populations-per-request', type=int, required=True)
        p.add_argument('--max-request-count', type=int, required=True)
        p.add_argument('--max-compact-packet-bytes', type=int, required=True)
        p.add_argument('--retained-gap-requests', type=Path, required=True)
        p.add_argument('--gap-requests-sha256', required=True)
        p.add_argument('--request-ordinal', type=int, action='append', required=True)
        p.add_argument('--max-gap-batch-package-bytes', type=int, required=True)
        p.add_argument('--retained-selection-membership-tables', type=Path, required=True)
        p.add_argument('--selection-membership-tables-sha256', required=True)
        p.add_argument('--verification-sha256', required=True)
        p.add_argument('--query-specification', type=Path, required=True)
        p.add_argument('--query-specification-sha256', required=True)
        p.add_argument('--retained-query-result', type=Path, required=True)
        p.add_argument('--query-sha256', required=True)
        p.add_argument('--confirm-local-compact-gap-requests', action='store_true', required=True)
        p.add_argument('--confirm-local-membership-table-verification', action='store_true', required=True)
        p.add_argument('--confirm-local-membership-query', action='store_true', required=True)
        p.add_argument('--confirm-local-gap-batch-fulfillment', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        gap_args = (a.packet, a.retained_compact_coverage, a.compact_coverage_sha256,
                    a.target_population_id, a.target_query_ordinal, a.target_mode,
                    a.max_populations_per_request, a.max_request_count, a.max_compact_packet_bytes)
        query_args = (a.retained_selection_membership_tables, a.selection_membership_tables_sha256,
                      a.verification_sha256, a.query_specification, a.query_specification_sha256)
        args = (gap_args, a.retained_gap_requests, a.gap_requests_sha256, query_args,
                a.retained_query_result, a.query_sha256, a.request_ordinal, a.max_gap_batch_package_bytes)
        result = (preview(*args, confirmed=True) if a.operation == 'preview' else retain(
            *args, target=a.output, expected=a.expected_sha256, confirmed=True,
            verify_existing=a.operation == 'verify'))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private gap batch refused; inspect exact replay bindings, selected requests and budgets.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
