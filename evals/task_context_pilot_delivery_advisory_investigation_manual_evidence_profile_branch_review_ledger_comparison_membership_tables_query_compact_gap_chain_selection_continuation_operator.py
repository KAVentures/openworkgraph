"""Continue one independently pinned selected retrieval package locally.

The operator explicitly names request ordinals from the selected package's
exact final remaining roster. The original full query must be replayed
from the retained table package, and every selected prior packet must
reproduce from that query. The output retains the standard batch files
plus a separate continuation receipt binding the selected package.

No branch is chosen, scope enlarged, packet replaced, permission inferred,
source fact established or provider contacted. A structural downstream
verification is intentionally distinct from the original full query replay.
"""
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_chain_selection_verification_operator as selected_verification
from . import task_context_pilot_replay as replay

selection = selected_verification.selection
single = selection.single
batch = selection.batch
gap = selection.gap
coverage = selection.coverage
compact = selection.compact
fulfillment = batch.fulfillment
query = batch.query
matrix = selection.matrix
canonical = selection.canonical
digest = selection.digest
require = selection.require
verifier = selection.verifier
handoff = selection.handoff

FORMAT = selection.FORMAT + '-continuation.v1'
PIN = 'branch_analysis_review_selection_membership_tables_query_compact_gap_selected_continuation_sha256'
RECEIPT = 'private-selected-chain-continuation-receipt.json'
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = batch.MAX_BYTES + MAX_RECEIPT_BYTES
FALSE_FIELDS = tuple(dict.fromkeys((*batch.FALSE_FIELDS,
    'original_comparison_replayed',
    'original_batch_packages_replayed',
    'original_source_truth_verified',
    'alternative_branch_packets_merged',
    'further_request_selection_inferred',
    'selected_chain_continuation_is_execution_authority',
)))


def _selected_inputs(files, expected, verification_pin):
    require(matrix.pin(expected) and matrix.pin(verification_pin),
            'Independent selected package and verification digests required')
    checked = selected_verification.verify_files(files, expected)
    require(checked[selected_verification.PIN] == verification_pin,
            'Exact retained selected package verification differs')
    receipt = selected_verification._receipt(files[selection.RECEIPT], expected)
    prior = []
    for ordinal, pin in enumerate(receipt['selected_final_packet_sha256s'], 1):
        packet = verifier._json(files[selection._packet_name(ordinal)], compact.MAX_BYTES)
        prior.append((packet, pin))
    before = coverage.project(prior)
    plan = selected_verification._plan(before, receipt['target'])
    require(before[coverage.PIN] == receipt['selected_final_coverage_sha256']
            and plan[gap.PIN] == receipt['selected_final_gap_requests_sha256']
            and canonical(before) == files[selection.COVERAGE]
            and canonical(plan) == files[selection.REMAINING],
            'Exact selected final coverage and remaining roster required')
    return receipt, checked, prior, before, plan


def _assemble(inputs, batch_files, batch_pin, maximum):
    """Build wrapper from exact standard batch bytes and verified selected inputs.

    This step is reusable by a downstream structural verifier. It never
    independently reexecutes the original full query; the inner batch's
    replay assertion is retained without promoting it to new source proof.
    """
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    selected, checked, prior, before, plan = inputs
    require(type(batch_files) is dict and RECEIPT not in batch_files,
            'Exact standard inner batch files required')
    inner_checked = single.verify_files(batch_files, batch_pin, prior)
    inner = single._receipt(batch_files[batch.RECEIPT], batch_pin)
    require(inner['previous_compact_packet_sha256s'] == selected['selected_final_packet_sha256s']
            and inner['previous_compact_coverage_sha256'] == before[coverage.PIN]
            and inner['branch_analysis_review_selection_membership_tables_query_compact_gap_requests_sha256'] ==
            plan[gap.PIN]
            and inner['branch_analysis_review_selection_membership_tables_query_sha256'] ==
            selected['full_query_sha256'],
            'Continuation must consume exact selected final packet population and remaining roster')
    after = verifier._json(batch_files[batch.COVERAGE], coverage.MAX_BYTES)
    remaining = verifier._json(batch_files[batch.REMAINING], gap.MAX_BYTES)
    require(canonical(selected_verification.chain._target(remaining)) == canonical(selected['target']),
            'Continuation may not change original target or request budgets')
    initial = selected['initial_target_missing_scope_count']
    earlier = selected['selected_fulfilled_target_scope_count']
    newly = inner['fulfilled_target_measurement_scope_count']
    pending = inner['remaining_target_missing_measurement_scope_count']
    require(initial == earlier+newly+pending
            and selected['selected_remaining_target_missing_scope_count'] == newly+pending,
            'Continuation must conserve original target missing scope partition')
    result = {
        'format': FORMAT,
        'selected_package_sha256': selected[selection.PIN],
        'selected_package_verification_sha256': checked[selected_verification.PIN],
        'asserted_original_comparison_sha256': selected['comparison_sha256'],
        'asserted_selected_chain_verification_sha256': selected['selected_chain_verification_sha256'],
        'full_query_sha256': selected['full_query_sha256'],
        'selected_prior_packet_sha256s': inner['previous_compact_packet_sha256s'],
        'new_packet_sha256s': inner['new_compact_packet_sha256s'],
        'updated_packet_sha256s': inner['updated_compact_packet_sha256s'],
        'selected_prior_packet_count': inner['previous_packet_count'],
        'new_packet_count': inner['new_packet_count'],
        'updated_packet_count': inner['updated_packet_count'],
        'remaining_packet_capacity': inner['remaining_packet_capacity'],
        'selected_prior_coverage_sha256': before[coverage.PIN],
        'updated_coverage_sha256': after[coverage.PIN],
        'selected_prior_gap_requests_sha256': plan[gap.PIN],
        'remaining_gap_requests_sha256': remaining[gap.PIN],
        'selected_current_request_ordinals': inner['selected_original_request_ordinals'],
        'selected_current_request_count': inner['original_request_count'],
        'remaining_request_count': remaining['request_count'],
        'target': selected['target'],
        'initial_target_missing_scope_count': initial,
        'previously_fulfilled_target_scope_count': earlier,
        'newly_fulfilled_target_scope_count': newly,
        'remaining_target_missing_scope_count': pending,
        'explicit_target_fully_supplied': pending == 0,
        'packet_capacity_exhausted_with_target_gaps': (
            inner['remaining_packet_capacity'] == 0 and pending > 0),
        'coverage_measurement_delta_for_continuation': inner['coverage_measurement_delta'],
        'inner_batch_sha256': batch_pin,
        'inner_batch_standalone_verification_sha256': inner_checked[single.PIN],
        'inner_batch_maximum_package_bytes': inner['maximum_package_bytes'],
        'maximum_package_bytes': maximum,
        'files': handoff._manifest(batch_files),
        'exact_selected_package_independently_structurally_verified': True,
        'only_explicit_current_requests_fulfilled': True,
        'selected_prior_packet_prefix_preserved_exactly': True,
        'inner_batch_full_query_replay_assertion_retained': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    files = dict(batch_files)
    files[RECEIPT] = canonical(result)
    limits = {**single._limits(inner), RECEIPT: MAX_RECEIPT_BYTES}
    handoff._bounded(files, limits, maximum)
    return files, limits, result


def _project(inputs, full, full_pin, ordinals, batch_maximum, maximum):
    selected, _, prior, _, plan = inputs
    require(matrix.pin(full_pin) and full_pin == selected['full_query_sha256'],
            'Exact selected original full query digest required')
    # The standard batch operator independently reconstructs the plan,
    # reproduces all prior packets against the original full query and
    # projects only explicitly selected current request scopes.
    files, inner = batch.project(plan, plan[gap.PIN], full, full_pin, prior,
                                 ordinals, batch_maximum)
    return _assemble(inputs, files, inner[batch.PIN], maximum)


def project(selected_files, selected_pin, verification_pin, full, full_pin,
            ordinals, batch_maximum, maximum):
    """Pure projection against supplied exact full-query value."""
    inputs = _selected_inputs(selected_files, selected_pin, verification_pin)
    files, _, receipt = _project(inputs, full, full_pin, ordinals, batch_maximum, maximum)
    return files, receipt


@replay.unchanged_sources
def _material(root, selected_pin, verification_pin, retained_verification,
              query_args, full_path, full_pin, ordinals, batch_maximum, maximum,
              *, confirmed=False, extras=()):
    require(confirmed is True and matrix.pin(full_pin) and matrix.pin(verification_pin),
            'Explicit local selected continuation and independent full-query and verification pins required')
    require(isinstance(query_args, (tuple, list)) and len(query_args) == 5,
            'Complete original retained table and query specification required')
    root = single.review._path(root)
    retained_verification = single.review._path(retained_verification)
    full_path = single.review._path(full_path)
    query_root = single.review._path(query_args[0])
    spec = single.review._path(query_args[3])
    output_paths = list(map(single.review._path, extras))
    single.operator._separate([root, retained_verification, full_path,
                               query_root, spec, *output_paths])
    selected_files, _, checked, recheck = selected_verification._material(
        root, selected_pin, confirmed=True,
        extras=[retained_verification, full_path, query_root, spec, *output_paths])
    require(checked[selected_verification.PIN] == verification_pin,
            'Exact selected package verification digest differs')
    verification_raw = canonical(checked)
    single.reviewop._repeat(retained_verification, verification_raw,
                            selected_verification.MAX_RECEIPT_BYTES)
    inputs = _selected_inputs(selected_files, selected_pin, verification_pin)
    selected, _, prior, _, plan = inputs
    require(selected['full_query_sha256'] == full_pin,
            'Exact selected original full query pin required')
    # Fail before any table/query replay if the explicit current selection
    # is invalid or capacity is already exhausted.
    batch._selected(plan, prior, ordinals)
    full = query.preview(*query_args, confirmed=True,
                         extras=[root, retained_verification, full_path, *output_paths])
    require(full[query.PIN] == full_pin, 'Original exact full query replay differs')
    full_raw = canonical(full)
    single.reviewop._repeat(full_path, full_raw, query.MAX_BYTES)
    files, limits, receipt = _project(inputs, full, full_pin, ordinals, batch_maximum, maximum)
    recheck()
    single.reviewop._repeat(retained_verification, verification_raw,
                            selected_verification.MAX_RECEIPT_BYTES)
    single.reviewop._repeat(full_path, full_raw, query.MAX_BYTES)
    return files, limits, receipt


def preview(*args, confirmed=False):
    return _material(*args, confirmed=confirmed)[2]


def retain(*args, target, expected, confirmed=False, verify_existing=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit private continuation retention and independent preview digest required')
    root = single.clientop._root(Path(target), verify=verify_existing)
    files, limits, receipt = _material(*args, confirmed=True, extras=[root])
    require(receipt[PIN] == expected, 'Original exact continuation preview changed')
    handoff._write(root, files, limits, verify_existing)
    return receipt


def main(argv=None):
    parser = single.profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=single.profile._Parser)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--retained-selected-chain', type=Path, required=True)
        p.add_argument('--selected-chain-package-sha256', required=True)
        p.add_argument('--retained-selected-chain-verification', type=Path, required=True)
        p.add_argument('--selected-chain-verification-sha256', required=True)
        p.add_argument('--retained-selection-membership-tables', type=Path, required=True)
        p.add_argument('--selection-membership-tables-sha256', required=True)
        p.add_argument('--verification-sha256', required=True)
        p.add_argument('--query-specification', type=Path, required=True)
        p.add_argument('--query-specification-sha256', required=True)
        p.add_argument('--retained-query-result', type=Path, required=True)
        p.add_argument('--query-sha256', required=True)
        p.add_argument('--request-ordinal', type=int, action='append', required=True)
        p.add_argument('--max-gap-batch-package-bytes', type=int, required=True)
        p.add_argument('--max-continuation-package-bytes', type=int, required=True)
        p.add_argument('--confirm-local-membership-table-verification', action='store_true', required=True)
        p.add_argument('--confirm-local-membership-query', action='store_true', required=True)
        p.add_argument('--confirm-local-selected-gap-chain-verification', action='store_true', required=True)
        p.add_argument('--confirm-local-selected-gap-chain-continuation', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        query_args = (a.retained_selection_membership_tables, a.selection_membership_tables_sha256,
                      a.verification_sha256, a.query_specification, a.query_specification_sha256)
        args = (a.retained_selected_chain, a.selected_chain_package_sha256,
                a.selected_chain_verification_sha256, a.retained_selected_chain_verification,
                query_args, a.retained_query_result, a.query_sha256, a.request_ordinal,
                a.max_gap_batch_package_bytes, a.max_continuation_package_bytes)
        result = (preview(*args, confirmed=True) if a.operation == 'preview' else retain(
            *args, target=a.output, expected=a.expected_sha256, confirmed=True,
            verify_existing=a.operation == 'verify'))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private selected-chain continuation refused; inspect exact selected package, query, requests and budgets.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
