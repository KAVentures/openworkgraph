"""Verify a selected-chain continuation without reopening the full query.

Both the independently pinned selected package and continuation package
must be supplied. The standard inner batch and its exact original
remaining request roster are structurally reconstructed from actual
packet bytes. The continuation wrapper is reproduced byte-for-byte.

The original full-query replay is retained as a receipt assertion. It
is not independently reexecuted by this operation. Source truth and
permission to access, disclose or execute are not inferred.
"""
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_chain_selection_continuation_operator as continuation
from . import task_context_pilot_replay as replay

selection = continuation.selection
selected_verification = continuation.selected_verification
single = continuation.single
batch = continuation.batch
gap = continuation.gap
coverage = continuation.coverage
matrix = continuation.matrix
canonical = continuation.canonical
digest = continuation.digest
require = continuation.require
verifier = continuation.verifier
handoff = continuation.handoff

FORMAT = continuation.FORMAT + '-standalone-verification.v1'
PIN = 'branch_analysis_review_selection_membership_tables_query_compact_gap_selected_continuation_verification_sha256'
MAX_RECEIPT_BYTES = 256 * 1024
FALSE_FIELDS = tuple(dict.fromkeys((*selected_verification.FALSE_FIELDS, *continuation.FALSE_FIELDS,
    'original_full_query_independently_replayed',
    'continuation_prior_packets_reproduced_from_original_query',
    'continuation_new_packets_reexecuted_against_original_query',
    'original_table_package_opened',
    'original_continuation_operator_identity_verified',
    'original_continuation_freshness_verified',
)))


def _receipt(raw, expected):
    value = verifier._json(raw, continuation.MAX_RECEIPT_BYTES)
    require(matrix.pin(expected) and value.get(continuation.PIN) == expected
            and digest({key: item for key, item in value.items() if key != continuation.PIN}) == expected
            and value.get('format') == continuation.FORMAT
            and all(value.get(field) is False for field in continuation.FALSE_FIELDS),
            'Exact independently pinned nonauthorizing continuation receipt required')
    for field in ('selected_package_sha256', 'selected_package_verification_sha256',
                  'inner_batch_sha256', 'inner_batch_standalone_verification_sha256'):
        require(matrix.pin(value[field]), 'Exact continuation lineage digest required')
    matrix.integer(value['maximum_package_bytes'], 1, continuation.MAX_PACKAGE_BYTES)
    matrix.integer(value['inner_batch_maximum_package_bytes'], 1, batch.MAX_BYTES)
    return value


def _check_inputs(value, expected, verification_pin):
    require(value['selected_package_sha256'] == expected
            and value['selected_package_verification_sha256'] == verification_pin,
            'Continuation must bind the independently supplied selected package and verification')


def verify_files(selected_files, selected_pin, verification_pin, files, expected):
    """Reproduce exact continuation bytes and derivable scope lineage."""
    require(type(files) is dict and continuation.RECEIPT in files
            and batch.RECEIPT in files and all(type(raw) is bytes for raw in files.values()),
            'Exact private continuation files required')
    value = _receipt(files[continuation.RECEIPT], expected)
    _check_inputs(value, selected_pin, verification_pin)
    inputs = continuation._selected_inputs(selected_files, selected_pin, verification_pin)
    inner = {name: raw for name, raw in files.items() if name != continuation.RECEIPT}
    expected_files, limits, original = continuation._assemble(
        inputs, inner, value['inner_batch_sha256'], value['maximum_package_bytes'])
    require(set(files) == set(limits) == set(expected_files)
            and all(files[name] == raw for name, raw in expected_files.items())
            and original[continuation.PIN] == expected,
            'Exact continuation wrapper, inner batch and remaining roster do not reproduce')
    result = {
        'format': FORMAT,
        'continuation_sha256': expected,
        'continuation_receipt_bytes_sha256': digest(value),
        'selected_package_sha256': selected_pin,
        'selected_package_verification_sha256': verification_pin,
        'inner_batch_sha256': value['inner_batch_sha256'],
        'inner_batch_standalone_verification_sha256': value['inner_batch_standalone_verification_sha256'],
        'asserted_original_comparison_sha256': value['asserted_original_comparison_sha256'],
        'asserted_selected_chain_verification_sha256': value['asserted_selected_chain_verification_sha256'],
        'full_query_sha256': value['full_query_sha256'],
        'selected_prior_packet_sha256s': value['selected_prior_packet_sha256s'],
        'new_packet_sha256s': value['new_packet_sha256s'],
        'updated_packet_sha256s': value['updated_packet_sha256s'],
        'selected_prior_coverage_sha256': value['selected_prior_coverage_sha256'],
        'updated_coverage_sha256': value['updated_coverage_sha256'],
        'selected_prior_gap_requests_sha256': value['selected_prior_gap_requests_sha256'],
        'remaining_gap_requests_sha256': value['remaining_gap_requests_sha256'],
        'selected_current_request_ordinals': value['selected_current_request_ordinals'],
        'initial_target_missing_scope_count': value['initial_target_missing_scope_count'],
        'previously_fulfilled_target_scope_count': value['previously_fulfilled_target_scope_count'],
        'newly_fulfilled_target_scope_count': value['newly_fulfilled_target_scope_count'],
        'remaining_target_missing_scope_count': value['remaining_target_missing_scope_count'],
        'remaining_packet_capacity': value['remaining_packet_capacity'],
        'explicit_target_fully_supplied': value['explicit_target_fully_supplied'],
        'packet_capacity_exhausted_with_target_gaps': value['packet_capacity_exhausted_with_target_gaps'],
        'continuation_package_file_count': len(files),
        'continuation_package_byte_count': sum(map(len, files.values())),
        'files': handoff._manifest(files),
        'independent_exact_continuation_receipt_digest_checked': True,
        'exact_selected_package_and_inner_batch_structurally_verified': True,
        'original_selected_final_roster_continuity_reconstructed': True,
        'exact_wrapper_and_fixed_package_bytes_reproduced': True,
        'original_full_query_replay_assertion_retained_not_independently_reproduced': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_RECEIPT_BYTES,
            'Private standalone continuation verification exceeds byte budget')
    return result


def _load(root, expected, selected_pin, verification_pin):
    raw = single.storage._private_bytes(root/continuation.RECEIPT, continuation.MAX_RECEIPT_BYTES)
    value = _receipt(raw, expected)
    _check_inputs(value, selected_pin, verification_pin)
    total = len(raw)
    allowance = min(batch.MAX_RECEIPT_BYTES, value['maximum_package_bytes']-total,
                    value['inner_batch_maximum_package_bytes'])
    require(allowance > 0, 'No remaining inner batch receipt capacity')
    inner_raw = single.storage._private_bytes(root/batch.RECEIPT, allowance)
    inner = single._receipt(inner_raw, value['inner_batch_sha256'])
    require(inner['maximum_package_bytes'] == value['inner_batch_maximum_package_bytes'],
            'Exact original inner batch budget required')
    limits = {**single._limits(inner), continuation.RECEIPT: continuation.MAX_RECEIPT_BYTES}
    single.clientop.ws.exact_names(root, tuple(limits))
    files = {continuation.RECEIPT: raw, batch.RECEIPT: inner_raw}
    inner_total = len(inner_raw)
    total += inner_total
    for name, limit in limits.items():
        if name in files:
            continue
        allowance = min(limit, value['maximum_package_bytes']-total,
                        inner['maximum_package_bytes']-inner_total)
        require(allowance > 0, 'Retained continuation exceeds original package budget')
        files[name] = single.storage._private_bytes(root/name, allowance)
        total += len(files[name])
        inner_total += len(files[name])
    return files, limits


@replay.unchanged_sources
def _material(selected_root, selected_pin, verification_pin, root, expected,
              *, confirmed=False, extras=()):
    """Return exact verified continuation inputs and a final custody check."""
    require(confirmed is True, 'Explicit local standalone continuation verification required')
    selected_root = single.clientop._root(Path(selected_root), verify=True)
    root = single.clientop._root(Path(root), verify=True)
    single.operator._separate([selected_root, root, *map(single.review._path, extras)])
    selected_files, _, checked, selected_recheck = selected_verification._material(
        selected_root, selected_pin, confirmed=True, extras=[root, *extras])
    require(checked[selected_verification.PIN] == verification_pin,
            'Exact independently supplied selected package verification differs')
    files, limits = _load(root, expected, selected_pin, verification_pin)
    result = verify_files(selected_files, selected_pin, verification_pin, files, expected)

    def recheck():
        single.clientop.ws.exact_names(root, tuple(limits))
        for name, raw in files.items():
            single.reviewop._repeat(root/name, raw, limits[name])
        single.clientop.ws.exact_names(root, tuple(limits))
        selected_recheck()

    recheck()
    return selected_files, files, result, recheck


def preview(selected_root, selected_pin, verification_pin, root, expected,
            *, confirmed=False, extras=()):
    return _material(selected_root, selected_pin, verification_pin, root, expected,
                     confirmed=confirmed, extras=extras)[2]


def retain(*args, target, verification_pin, confirmed=False, verify_existing=False):
    require(confirmed is True and matrix.pin(verification_pin),
            'Explicit private continuation verification retention and preview digest required')
    target = single.review._path(target)
    result = preview(*args, confirmed=True, extras=[target])
    require(result[PIN] == verification_pin, 'Original exact continuation verification preview changed')
    raw = canonical(result)
    if not verify_existing:
        single.operator._save(target, raw, MAX_RECEIPT_BYTES)
    single.reviewop._repeat(target, raw, MAX_RECEIPT_BYTES)
    return result


def main(argv=None):
    parser = single.profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=single.profile._Parser)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--retained-selected-chain', type=Path, required=True)
        p.add_argument('--selected-chain-package-sha256', required=True)
        p.add_argument('--selected-chain-verification-sha256', required=True)
        p.add_argument('--retained-selected-chain-continuation', type=Path, required=True)
        p.add_argument('--selected-chain-continuation-sha256', required=True)
        p.add_argument('--confirm-local-selected-gap-chain-continuation-verification',
                       action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.retained_selected_chain, a.selected_chain_package_sha256,
                a.selected_chain_verification_sha256, a.retained_selected_chain_continuation,
                a.selected_chain_continuation_sha256)
        result = (preview(*args, confirmed=True) if a.operation == 'preview' else retain(
            *args, target=a.output, verification_pin=a.expected_sha256, confirmed=True,
            verify_existing=a.operation == 'verify'))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private continuation verification refused; inspect exact selected and continuation packages.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
