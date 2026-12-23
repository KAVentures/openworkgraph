"""Retain one explicitly selected alternative compact gap chain.

Every supplied branch is independently structurally replayed against
the original ordered compact packet population. Selection is an
operator-supplied branch ordinal plus an independent exact chain
verification digest. The result is a private package of unchanged
compact packets and final retained coverage and gap roster.

No alternative packet is silently included. This does not select an
optimal branch, authorize a request, merge observations, execute an
operation, establish source truth or imply that remaining gaps are zero.
"""
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_chain_comparison_operator as comparison

chain = comparison.chain
single = chain.single
batch = chain.batch
gap = chain.gap
coverage = chain.coverage
compact = chain.compact
matrix = chain.matrix
canonical = chain.canonical
digest = chain.digest
require = chain.require
handoff = single.handoffop
verifier = single.verifier

FORMAT = comparison.FORMAT + '-explicit-selection.v1'
PIN = 'branch_analysis_review_selection_membership_tables_query_compact_gap_chain_selected_sha256'
RECEIPT = 'private-selected-chain-receipt.json'
COVERAGE = 'private-selected-chain-coverage.json'
REMAINING = 'private-selected-chain-remaining-gaps.json'
MAX_RECEIPT_BYTES = 256 * 1024
MAX_PACKAGE_BYTES = coverage.MAX_PACKETS * compact.MAX_BYTES + coverage.MAX_BYTES + gap.MAX_BYTES + MAX_RECEIPT_BYTES
FALSE_FIELDS = tuple(dict.fromkeys((*comparison.FALSE_FIELDS,
    'selection_inferred_from_coverage_counts',
    'selection_recommends_an_alternative',
    'selection_is_approval',
    'selection_authorizes_further_retrieval',
    'unselected_branch_packet_included_because_of_scope_similarity',
    'selected_packet_scope_enlarged',
    'original_packet_dropped',
    'remaining_gap_roster_dispatched',
    'atomic_multi_file_write_guaranteed',
)))


def _packet_name(ordinal):
    matrix.integer(ordinal, 1, coverage.MAX_PACKETS)
    return 'private-selected-chain-packet-%03d.json' % ordinal


def _limits(packet_count):
    matrix.integer(packet_count, 3, coverage.MAX_PACKETS)
    return {
        **{_packet_name(i): compact.MAX_BYTES for i in range(1, packet_count+1)},
        COVERAGE: coverage.MAX_BYTES,
        REMAINING: gap.MAX_BYTES,
        RECEIPT: MAX_RECEIPT_BYTES,
    }


def _selected_row(value, ordinal, chain_pin):
    matrix.integer(ordinal, 1, value['branch_count'])
    require(matrix.pin(chain_pin), 'Independent exact selected chain verification digest required')
    rows = value['branches']
    require(type(rows) is list and len(rows) == value['branch_count'],
            'Exact complete compared branch population required')
    row = rows[ordinal-1]
    require(type(row['branch_ordinal']) is int and row['branch_ordinal'] == ordinal
            and row['chain_verification_sha256'] == chain_pin,
            'Explicit branch ordinal and independent chain digest differ')
    return row


def _materialize_selected(value, stages, prior, ordinal, chain_pin, maximum):
    """Build package from already independently verified comparison inputs.

    The selected branch is independently reproduced again against the
    exact retained packet population; its original comparison identity
    is not used as a substitute for verification of actual packet bytes.
    """
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    selected = _selected_row(value, ordinal, chain_pin)
    require([pin for _, pin in stages] == selected['stage_sha256s'],
            'Selected stage sequence differs from compared branch')
    checked = chain.project(stages, prior, chain.MAX_INPUT_BYTES)
    require(checked[chain.PIN] == chain_pin,
            'Selected chain verification does not reproduce exactly')
    require(canonical(comparison._branch_row(ordinal, checked)) == canonical(selected),
            'Selected branch metadata differs from exact comparison')
    accumulated = list(prior)
    packet_lineage = [
        {'packet_ordinal': index, 'origin': 'original',
         'selected_stage_ordinal': None, 'selected_stage_request_ordinal': None,
         'compact_packet_sha256': expected}
        for index, (_, expected) in enumerate(prior, 1)
    ]
    for stage_ordinal, (stage_files, stage_pin) in enumerate(stages, 1):
        receipt = single._receipt(stage_files[batch.RECEIPT], stage_pin)
        packets = single._new_packets(stage_files, receipt)
        rows = receipt['new_packets']
        require(len(packets) == len(rows), 'Exact selected stage packet population required')
        for packet, row in zip(packets, rows):
            expected = packet[compact.PIN]
            require(canonical(packet) == stage_files[row['name']]
                    and expected == row['compact_packet_sha256'],
                    'Original selected stage packet bytes differ')
            accumulated.append((packet, expected))
            packet_lineage.append({
                'packet_ordinal': len(accumulated), 'origin': 'selected_stage',
                'selected_stage_ordinal': stage_ordinal,
                'selected_stage_request_ordinal': row['original_request_ordinal'],
                'compact_packet_sha256': expected,
            })
    pins = [pin for _, pin in accumulated]
    require(len(pins) <= coverage.MAX_PACKETS
            and len(pins) == len(set(pins))
            and pins == checked['final_packet_sha256s']
            and pins == selected['final_packet_sha256s']
            and pins[:len(prior)] == value['initial_packet_sha256s'],
            'Selected packet population does not reproduce exact original prefix and selected branch')
    after = coverage.project(accumulated)
    target = checked['target']
    remaining = gap.project(
        after, after[coverage.PIN], target['target_population_ids'],
        target['target_query_ordinals'], target['target_mode'],
        target['max_populations_per_request'], target['maximum_request_count'],
        target['maximum_compact_packet_bytes'])
    final_stage_files, _ = stages[-1]
    require(after[coverage.PIN] == checked['final_coverage_sha256']
            and canonical(after) == final_stage_files[batch.COVERAGE]
            and remaining[gap.PIN] == checked['final_gap_requests_sha256']
            and canonical(remaining) == final_stage_files[batch.REMAINING],
            'Final selected coverage and remaining roster do not reproduce exactly')
    require(batch._missing_cells(remaining) == comparison._scope_set(checked['remaining_target_scopes']),
            'Exact selected remaining scope membership differs')
    files = {}
    packet_rows = []
    for (packet, expected), lineage in zip(accumulated, packet_lineage):
        name = _packet_name(lineage['packet_ordinal'])
        raw = canonical(packet)
        single.verify.project(packet, expected)
        files[name] = raw
        packet_rows.append({
            **lineage,
            'name': name,
            'byte_count': len(raw),
            'compact_packet_bytes_sha256': digest(packet),
        })
    files[COVERAGE] = canonical(after)
    files[REMAINING] = canonical(remaining)
    # The unselected-only identity count is a descriptive exclusion,
    # never a reason to include a packet with similar scope or content.
    selected_new = set(pins[len(prior):])
    alternative_only = {
        pin for row in value['branches'] if row['branch_ordinal'] != ordinal
        for pin in row['final_packet_sha256s'][len(prior):]
    } - selected_new
    require(not (alternative_only & set(pins)),
            'Unselected-only packet identity cannot enter selected package')
    receipt = {
        'format': FORMAT,
        'comparison_sha256': value[comparison.PIN],
        'comparison_bytes_sha256': digest(value),
        'full_query_sha256': checked['full_query_sha256'],
        'initial_gap_requests_sha256': checked['initial_gap_requests_sha256'],
        'initial_coverage_sha256': checked['initial_coverage_sha256'],
        'initial_packet_sha256s': value['initial_packet_sha256s'],
        'compared_branch_count': value['branch_count'],
        'selected_branch_ordinal': ordinal,
        'selected_chain_verification_sha256': chain_pin,
        'selected_stage_sha256s': selected['stage_sha256s'],
        'selected_stage_count': selected['stage_count'],
        'unselected_branch_count': value['branch_count']-1,
        'unselected_only_new_packet_identity_count': len(alternative_only),
        'selected_new_packet_count': len(selected_new),
        'selected_packet_count': len(pins),
        'selected_final_packet_sha256s': pins,
        'selected_final_coverage_sha256': after[coverage.PIN],
        'selected_final_gap_requests_sha256': remaining[gap.PIN],
        'selected_remaining_packet_capacity': checked['remaining_packet_capacity'],
        'target': target,
        'initial_target_missing_scope_count': checked['initial_target_missing_scope_count'],
        'selected_fulfilled_target_scope_count': checked['newly_fulfilled_target_scope_count'],
        'selected_remaining_target_missing_scope_count': checked['remaining_target_missing_scope_count'],
        'selected_explicit_target_fully_supplied': checked['explicit_target_fully_supplied'],
        'selected_packet_capacity_exhausted_with_target_gaps': checked['packet_capacity_exhausted_with_target_gaps'],
        'selected_coverage_measurement_delta': checked['coverage_measurement_delta'],
        'packets': packet_rows,
        'maximum_package_bytes': maximum,
        'files': handoff._manifest(files),
        'all_compared_branches_independently_structurally_verified': True,
        'selected_branch_independently_structurally_verified': True,
        'only_explicitly_selected_branch_packets_retained': True,
        'original_packet_prefix_preserved_exactly': True,
        'final_coverage_and_remaining_roster_reproduced': True,
        'original_full_query_replay_assertions_not_independently_reproduced': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    limits = _limits(len(pins))
    handoff._bounded(files, limits, maximum)
    return files, limits, receipt


def project(branches, prior, comparison_expected, input_maximum, ordinal, chain_pin, maximum):
    """Pure package projection, requiring exact original comparison identity."""
    require(matrix.pin(comparison_expected), 'Independent exact comparison pin required')
    value = comparison.project(branches, prior, input_maximum)
    require(value[comparison.PIN] == comparison_expected,
            'Original exact comparison does not reproduce')
    _selected_row(value, ordinal, chain_pin)
    files, _, receipt = _materialize_selected(
        value, branches[ordinal-1], prior, ordinal, chain_pin, maximum)
    return files, receipt


def _package(branches, prior_bindings, input_maximum, retained, comparison_pin,
             ordinal, chain_pin, maximum, *, confirmed=False, extras=()):
    require(confirmed is True and matrix.pin(comparison_pin) and matrix.pin(chain_pin),
            'Explicit private branch selection and independent comparison and chain pins required')
    retained = single.review._path(retained)
    value, bound_branches, prior, recheck = comparison._material(
        branches, prior_bindings, input_maximum, confirmed=True,
        extras=[retained, *extras])
    require(value[comparison.PIN] == comparison_pin, 'Original exact retained comparison differs')
    raw = canonical(value)
    single.reviewop._repeat(retained, raw, comparison.MAX_RECEIPT_BYTES)
    _selected_row(value, ordinal, chain_pin)
    files, limits, receipt = _materialize_selected(
        value, bound_branches[ordinal-1], prior, ordinal, chain_pin, maximum)
    recheck()
    single.reviewop._repeat(retained, raw, comparison.MAX_RECEIPT_BYTES)
    return files, limits, receipt


def preview(*args, confirmed=False):
    return _package(*args, confirmed=confirmed)[2]


def retain(*args, target, expected, confirmed=False, verify_existing=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit private retention and independent selected package digest required')
    root = single.clientop._root(Path(target), verify=verify_existing)
    files, limits, receipt = _package(*args, confirmed=True, extras=[root])
    require(receipt[PIN] == expected, 'Original exact selected chain package preview changed')
    handoff._write(root, files, limits, verify_existing)
    return receipt


def main(argv=None):
    parser = single.profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=single.profile._Parser)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--branch-batch', nargs=3, action='append', required=True,
                       metavar=('BRANCH', 'PATH', 'SHA256'))
        p.add_argument('--packet', nargs=2, action='append', required=True, metavar=('PATH', 'SHA256'))
        p.add_argument('--max-comparison-input-bytes', type=int, required=True)
        p.add_argument('--retained-chain-comparison', type=Path, required=True)
        p.add_argument('--chain-comparison-sha256', required=True)
        p.add_argument('--selected-branch-ordinal', type=int, required=True)
        p.add_argument('--selected-chain-verification-sha256', required=True)
        p.add_argument('--max-selected-chain-package-bytes', type=int, required=True)
        p.add_argument('--confirm-local-gap-chain-selection', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (comparison._cli_branches(a.branch_batch), a.packet, a.max_comparison_input_bytes,
                a.retained_chain_comparison, a.chain_comparison_sha256,
                a.selected_branch_ordinal, a.selected_chain_verification_sha256,
                a.max_selected_chain_package_bytes)
        result = (preview(*args, confirmed=True) if a.operation == 'preview' else retain(
            *args, target=a.output, expected=a.expected_sha256, confirmed=True,
            verify_existing=a.operation == 'verify'))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private gap chain selection refused; inspect exact comparison, branch, pins and budgets.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
