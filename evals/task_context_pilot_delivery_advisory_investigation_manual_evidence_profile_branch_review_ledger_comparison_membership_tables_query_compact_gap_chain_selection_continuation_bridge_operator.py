"""Export unchanged standard gap batch files from a verified continuation.

The source is an exact selected-chain package and its exact continuation
wrapper, not an arbitrary directory or a manifest-provided path. Every
file is reproduced through the existing standalone verifiers before
export. The output is a standard batch directory with no extra wrapper
or report file; its independent original batch pin remains unchanged.

The bridge receipt is separate metadata. This operation does not
reexecute the original full query, change packet scopes, collect
source evidence, choose further requests or authorize execution.
"""
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_chain_selection_continuation_verification_operator as verification

continuation = verification.continuation
selection = continuation.selection
single = continuation.single
batch = continuation.batch
matrix = continuation.matrix
canonical = continuation.canonical
digest = continuation.digest
require = continuation.require
handoff = continuation.handoff

FORMAT = continuation.FORMAT + '-standard-batch-bridge.v1'
PIN = 'branch_analysis_review_selection_membership_tables_query_compact_gap_selected_continuation_bridge_sha256'
MAX_RECEIPT_BYTES = 128 * 1024
FALSE_FIELDS = tuple(dict.fromkeys((*verification.FALSE_FIELDS,
    'output_batch_receipt_rewritten',
    'output_packet_bytes_rewritten',
    'output_packet_scope_enlarged',
    'additional_requests_executed',
    'original_selected_package_replaced',
    'standard_batch_directory_contains_bridge_receipt',
)))


def _assemble(files, checked, expected, maximum):
    matrix.integer(maximum, 1, batch.MAX_BYTES)
    require(matrix.pin(expected) and checked[verification.PIN] == expected,
            'Independent continuation verification digest required')
    inner_pin = checked['inner_batch_sha256']
    inner = single._receipt(files[batch.RECEIPT], inner_pin)
    limits = single._limits(inner)
    result = {name: files[name] for name in limits}
    require(set(files) == set(limits) | {continuation.RECEIPT}
            and set(result) == set(limits),
            'Exact standard inner batch file population required')
    # The original standard batch already has its own independent byte
    # budget. The bridge's additional cap can only constrain export.
    handoff._bounded(result, limits, min(maximum, inner['maximum_package_bytes']))
    receipt = {
        'format': FORMAT,
        'selected_package_sha256': checked['selected_package_sha256'],
        'selected_package_verification_sha256': checked['selected_package_verification_sha256'],
        'continuation_sha256': checked['continuation_sha256'],
        'continuation_verification_sha256': expected,
        'standard_batch_sha256': inner_pin,
        'standard_batch_standalone_verification_sha256': checked['inner_batch_standalone_verification_sha256'],
        'standard_batch_receipt_bytes_sha256': digest(inner),
        'prior_packet_sha256s': checked['selected_prior_packet_sha256s'],
        'new_packet_sha256s': checked['new_packet_sha256s'],
        'updated_packet_sha256s': checked['updated_packet_sha256s'],
        'prior_coverage_sha256': checked['selected_prior_coverage_sha256'],
        'updated_coverage_sha256': checked['updated_coverage_sha256'],
        'prior_gap_requests_sha256': checked['selected_prior_gap_requests_sha256'],
        'remaining_gap_requests_sha256': checked['remaining_gap_requests_sha256'],
        'output_file_count': len(result),
        'output_byte_count': sum(map(len, result.values())),
        'original_standard_batch_maximum_package_bytes': inner['maximum_package_bytes'],
        'maximum_output_bytes': maximum,
        'files': handoff._manifest(result),
        'selected_and_continuation_packages_structurally_reverified': True,
        'standard_batch_files_retained_byte_for_byte': True,
        'standard_batch_receipt_identity_preserved': True,
        'standard_batch_uses_selected_prior_packet_population': True,
        'original_full_query_replay_assertion_retained_not_independently_reproduced': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    receipt[PIN] = digest(receipt)
    require(len(canonical(receipt)) <= MAX_RECEIPT_BYTES,
            'Private standard batch bridge receipt exceeds byte budget')
    return result, limits, receipt


def project(selected_files, selected_pin, selected_verification_pin,
            files, continuation_pin, verification_pin, maximum):
    checked = verification.verify_files(
        selected_files, selected_pin, selected_verification_pin, files, continuation_pin)
    result, _, receipt = _assemble(files, checked, verification_pin, maximum)
    return result, receipt


def _package(selected_root, selected_pin, selected_verification_pin, root,
             continuation_pin, retained_verification, verification_pin, maximum,
             *, confirmed=False, extras=()):
    require(confirmed is True and matrix.pin(verification_pin),
            'Explicit local standard batch export and independent continuation verification pin required')
    retained_verification = single.review._path(retained_verification)
    _, files, checked, recheck = verification._material(
        selected_root, selected_pin, selected_verification_pin, root, continuation_pin,
        confirmed=True, extras=[retained_verification, *extras])
    require(checked[verification.PIN] == verification_pin,
            'Exact original retained continuation verification differs')
    raw = canonical(checked)
    single.reviewop._repeat(retained_verification, raw, verification.MAX_RECEIPT_BYTES)
    result, limits, receipt = _assemble(files, checked, verification_pin, maximum)
    recheck()
    single.reviewop._repeat(retained_verification, raw, verification.MAX_RECEIPT_BYTES)
    return result, limits, receipt


def preview(*args, confirmed=False):
    return _package(*args, confirmed=confirmed)[2]


def retain(*args, target, expected, confirmed=False, verify_existing=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit private standard batch retention and independent bridge digest required')
    root = single.clientop._root(Path(target), verify=verify_existing)
    files, limits, receipt = _package(*args, confirmed=True, extras=[root])
    require(receipt[PIN] == expected, 'Original exact standard batch bridge preview changed')
    handoff._write(root, files, limits, verify_existing)
    return receipt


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
        p.add_argument('--retained-continuation-verification', type=Path, required=True)
        p.add_argument('--continuation-verification-sha256', required=True)
        p.add_argument('--max-standard-batch-output-bytes', type=int, required=True)
        p.add_argument('--confirm-local-selected-gap-chain-standard-batch-export',
                       action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.retained_selected_chain, a.selected_chain_package_sha256,
                a.selected_chain_verification_sha256, a.retained_selected_chain_continuation,
                a.selected_chain_continuation_sha256, a.retained_continuation_verification,
                a.continuation_verification_sha256, a.max_standard_batch_output_bytes)
        result = (preview(*args, confirmed=True) if a.operation == 'preview' else retain(
            *args, target=a.output, expected=a.expected_sha256, confirmed=True,
            verify_existing=a.operation == 'verify'))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private standard batch bridge refused; inspect exact package pins and output budget.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
