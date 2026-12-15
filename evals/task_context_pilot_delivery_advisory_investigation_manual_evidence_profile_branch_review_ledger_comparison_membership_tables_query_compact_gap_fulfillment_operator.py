"""Fulfill one explicitly retained compact gap request from the original query.

A gap roster describes unavailable observations; it cannot itself
establish evidence or authorize access. To produce another compact
packet, the operator must separately supply the exact original table
package, verification, query specification and retained full query.
Reproduce the gap roster and every prior packet against that full
query before generating the chosen request's exact compact scope.

The result is the existing compact packet format, not a new inference,
permission, or provider call. No automatic request selection, dispatch,
scope enlargement, or silent budget adjustment is performed.
"""
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_requests_operator as gap
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_coverage_operator as coverage
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_operator as compact
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_verification_operator as verify
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_operator as query
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_verification_operator as verifier
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_quote_context_operator as context
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_operator as review
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_operator as profile
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

require = matrix.require
canonical = matrix.canonical


def _request(value, ordinal):
    rows = value['requests']
    require(type(rows) is list and len(rows) == value['request_count'],
            'Exact retained gap request population required')
    matrix.integer(ordinal, 1, len(rows))
    row = rows[ordinal-1]
    require(type(row['request_ordinal']) is int and row['request_ordinal'] == ordinal
            and row['request_can_be_used_as_explicit_compact_projection_scope'] is True
            and row['request_packet_generated'] is False
            and row['request_dispatched'] is False,
            'Explicit original unexecuted gap request ordinal required')
    return row


def _lineage(plan, full, full_pin):
    require(plan['branch_analysis_review_selection_membership_tables_query_sha256'] == full_pin,
            'Gap request must bind the exact original retained full query')
    for key in coverage.COMMON_FIELDS:
        if key == 'branch_analysis_review_selection_membership_tables_query_sha256':
            continue
        full_key = {'original_query_count': 'query_count',
                    'original_query_pair_count': 'query_pair_count'}.get(key, key)
        require(canonical(plan[key]) == canonical(full[full_key]),
                'Gap request and original full query lineage or denominators differ')


def _reproduce_prior(full, full_pin, packet, expected):
    value = compact.project(full, full_pin, packet['selected_population_ids'],
                            packet['selected_query_ordinals'], packet['maximum_packet_bytes'])
    require(value[compact.PIN] == expected and canonical(value) == canonical(packet),
            'Previously supplied compact packet does not reproduce from original full query')
    return value


def _validate_replay(plan, plan_pin, full, full_pin, prior):
    """Reproduce exact prior coverage, gap plan and full-query projections."""
    verifier._check(plan, plan_pin, gap.PIN, gap.FORMAT, gap.MAX_BYTES)
    require(all(plan.get(key) is False for key in gap.FALSE_FIELDS)
            and plan['request_scopes_partition_exact_explicitly_missing_targets'] is True,
            'Exact nonauthorizing retained gap request plan required')
    query._check(full, full_pin, query.PIN, query.FORMAT, query.MAX_BYTES)
    _lineage(plan, full, full_pin)
    require(isinstance(prior, (list, tuple))
            and len(prior) == plan['original_packet_count'],
            'Complete original supplied compact packet population required')
    # Reconstruct the coverage and request plan from the actual packet
    # population, not just the previously retained coverage digest.
    compared = coverage.project(prior)
    require(compared[coverage.PIN] ==
            plan['branch_analysis_review_selection_membership_tables_query_compact_coverage_sha256'],
            'Exact original compact coverage population differs')
    reproduced = gap.project(compared, compared[coverage.PIN], plan['target_population_ids'],
                             plan['target_query_ordinals'], plan['target_mode'],
                             plan['max_populations_per_request'], plan['maximum_request_count'],
                             plan['maximum_compact_packet_bytes'])
    require(canonical(reproduced) == canonical(plan), 'Exact original gap request plan differs')
    for packet, expected in prior:
        _reproduce_prior(full, full_pin, packet, expected)
    return compared


def _project_request(plan, full, full_pin, prior, ordinal):
    request = _request(plan, ordinal)
    value = compact.project(full, full_pin, request['population_ids'], request['query_ordinals'],
                            request['maximum_compact_packet_bytes'])
    verify.project(value, value[compact.PIN])
    require(value[compact.PIN] not in {expected for _, expected in prior},
            'A gap request must produce a distinct compact scope')
    return value


def project(plan, plan_pin, full, full_pin, prior, ordinal):
    """Pure gap fulfillment; reproduce the original plan before projecting."""
    _validate_replay(plan, plan_pin, full, full_pin, prior)
    return _project_request(plan, full, full_pin, prior, ordinal)


def _load(gap_args, plan_path, plan_pin, original_query_args, full_query_path,
          full_query_pin, *, confirmed=False, extras=()):
    require(confirmed is True and matrix.pin(plan_pin) and matrix.pin(full_query_pin),
            'Explicit local gap fulfillment confirmation and independent retained digests required')
    require(isinstance(gap_args, (list, tuple)) and len(gap_args) == 9
            and isinstance(original_query_args, (tuple, list)) and len(original_query_args) == 5,
            'Complete original gap and full query replay bindings required')
    plan_path = review._path(plan_path)
    full_query_path = review._path(full_query_path)
    bindings, coverage_path, coverage_pin = gap_args[:3]
    require(isinstance(bindings, (list, tuple)) and 2 <= len(bindings) <= coverage.MAX_PACKETS
            and all(isinstance(item, (list, tuple)) and len(item) == 2 and matrix.pin(item[1])
                    for item in bindings), 'Complete exact prior packet bindings required')
    coverage_path = review._path(coverage_path)
    prior_paths = [review._path(path) for path, _ in bindings]
    query_root = review._path(original_query_args[0])
    spec_path = review._path(original_query_args[3])
    output_paths = list(map(review._path, extras))
    operator._separate([plan_path, full_query_path, coverage_path, *prior_paths,
                        query_root, spec_path, *output_paths])
    plan = gap.preview(*gap_args, confirmed=True,
                       extras=[plan_path, full_query_path, query_root, spec_path, *output_paths])
    require(plan[gap.PIN] == plan_pin, 'Original exact retained gap request plan changed')
    plan_raw = canonical(plan)
    reviewop._repeat(plan_path, plan_raw, gap.MAX_BYTES)
    full = query.preview(*original_query_args, confirmed=True,
                         extras=[full_query_path, plan_path, coverage_path, *prior_paths, *output_paths])
    require(full[query.PIN] == full_query_pin, 'Original exact retained full query changed')
    full_raw = canonical(full)
    reviewop._repeat(full_query_path, full_raw, query.MAX_BYTES)
    prior = []
    for path, (_, expected) in zip(prior_paths, bindings):
        packet, _ = verify._read(path, expected)
        prior.append((packet, expected))
    # The shared report reader accepts a four-argument checker. The
    # table verifier also requires its explicit maximum byte budget.
    # Bind that limit here, rather than weakening the shared validator.
    def check_coverage(value, expected, key, format_name):
        return verifier._check(value, expected, key, format_name, coverage.MAX_BYTES)

    def recheck():
        for path, (packet, _) in zip(prior_paths, prior):
            reviewop._repeat(path, canonical(packet), compact.MAX_BYTES)
        context._read_report(coverage_path, coverage_pin, coverage.MAX_BYTES,
                             check_coverage, coverage.PIN, coverage.FORMAT)
        reviewop._repeat(plan_path, plan_raw, gap.MAX_BYTES)
        reviewop._repeat(full_query_path, full_raw, query.MAX_BYTES)

    return plan, full, prior, recheck


def preview(gap_args, plan_path, plan_pin, original_query_args, full_query_path,
            full_query_pin, ordinal, *, confirmed=False, extras=()):
    plan, full, prior, recheck = _load(
        gap_args, plan_path, plan_pin, original_query_args, full_query_path,
        full_query_pin, confirmed=confirmed, extras=extras)
    result = project(plan, plan_pin, full, full_query_pin, prior, ordinal)
    recheck()
    return result


def retain(*args, target, expected, confirmed=False, verify_existing=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit local gap fulfillment retention and independent preview digest required')
    target = review._path(target)
    result = preview(*args, confirmed=True, extras=[target])
    require(result[compact.PIN] == expected, 'Original exact fulfilled compact packet preview changed')
    raw = canonical(result)
    if not verify_existing:
        operator._save(target, raw, compact.MAX_BYTES)
    reviewop._repeat(target, raw, compact.MAX_BYTES)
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
        p.add_argument('--request-ordinal', type=int, required=True)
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
        p.add_argument('--confirm-local-gap-request-fulfillment', action='store_true', required=True)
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
                a.retained_query_result, a.query_sha256, a.request_ordinal)
        result = (preview(*args, confirmed=True) if a.operation == 'preview' else retain(
            *args, target=a.output, expected=a.expected_sha256, confirmed=True,
            verify_existing=a.operation == 'verify'))
        print(canonical(result).decode('ascii') if a.show_private_json else result[compact.PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private gap request fulfillment refused; inspect exact prior packets, retained plan and full query.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
