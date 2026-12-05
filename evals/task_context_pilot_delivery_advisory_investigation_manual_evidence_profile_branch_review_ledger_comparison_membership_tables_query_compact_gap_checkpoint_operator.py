"""Create a cumulative private retrieval checkpoint from a selected chain.

A checkpoint retains exact original and selected packets and only the
new packets from explicitly ordered, independently pinned standard
batches. Each added batch must consume precisely the preceding roster.
It is a convenient compact local state, not a new selected alternative
or a new full-query replay. No original packet is dropped, no alternative
is merged, and no further request is automatically selected or executed.
"""
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_chain_selection_continuation_operator as continuation

selection = continuation.selection
selected_verification = continuation.selected_verification
chain = selection.chain
single = selection.single
batch = selection.batch
gap = selection.gap
coverage = selection.coverage
compact = selection.compact
matrix = selection.matrix
canonical = selection.canonical
digest = selection.digest
require = selection.require
verifier = selection.verifier
handoff = selection.handoff

FORMAT = selection.FORMAT + '-cumulative-checkpoint.v1'
PIN = 'branch_analysis_review_selection_membership_tables_query_compact_gap_checkpoint_sha256'
RECEIPT = 'private-gap-checkpoint-receipt.json'
COVERAGE = 'private-gap-checkpoint-coverage.json'
REMAINING = 'private-gap-checkpoint-remaining-gaps.json'
MAX_RECEIPT_BYTES = 512 * 1024
MAX_INPUT_BYTES = selection.MAX_PACKAGE_BYTES + (coverage.MAX_PACKETS-3)*batch.MAX_BYTES
MAX_OUTPUT_BYTES = coverage.MAX_PACKETS * compact.MAX_BYTES + coverage.MAX_BYTES + gap.MAX_BYTES + MAX_RECEIPT_BYTES
FALSE_FIELDS = tuple(dict.fromkeys((*selected_verification.FALSE_FIELDS,
    'checkpoint_is_new_alternative_selection',
    'checkpoint_authorizes_retrieval_or_disclosure',
    'additional_batch_full_query_replay_independently_reproduced',
    'original_packet_bytes_rewritten',
    'selected_packet_bytes_rewritten',
    'unselected_alternative_merged',
    'implicit_stage_inserted',
    'additional_requests_executed',
)))


def _packet_name(ordinal):
    matrix.integer(ordinal, 1, coverage.MAX_PACKETS)
    return 'private-gap-checkpoint-packet-%03d.json' % ordinal


def _limits(count):
    matrix.integer(count, 4, coverage.MAX_PACKETS)
    return {
        **{_packet_name(i): compact.MAX_BYTES for i in range(1, count+1)},
        COVERAGE: coverage.MAX_BYTES, REMAINING: gap.MAX_BYTES,
        RECEIPT: MAX_RECEIPT_BYTES,
    }


def _stage_pins(stages, remaining_capacity):
    require(isinstance(stages, (tuple, list)) and 1 <= len(stages) <= remaining_capacity,
            'Explicit bounded ordered additional batch stages required')
    pins = []
    for item in stages:
        require(isinstance(item, (tuple, list)) and len(item) == 2 and matrix.pin(item[1]),
                'Every additional batch requires an independent exact digest')
        pins.append(item[1])
    require(len(pins) == len(set(pins)), 'Duplicate additional batch identity refused')
    return pins


def _selected_rows(selected):
    rows = []
    initial_count = len(selected['initial_packet_sha256s'])
    for row in selected['packets']:
        ordinal = row['packet_ordinal']
        require(ordinal == len(rows)+1, 'Exact selected packet order required')
        rows.append({
            'packet_ordinal': ordinal,
            'origin': 'original' if ordinal <= initial_count else 'selected_stage',
            'stage_ordinal': row['selected_stage_ordinal'],
            'stage_request_ordinal': row['selected_stage_request_ordinal'],
            'compact_packet_sha256': row['compact_packet_sha256'],
        })
    return rows


def _append_rows(stages, checked, accumulated, rows, selected_stage_count):
    for index, ((files, pin), stage) in enumerate(zip(stages, checked['stages']), 1):
        receipt = single._receipt(files[batch.RECEIPT], pin)
        packets = single._new_packets(files, receipt)
        require(stage['batch_sha256'] == pin
                and stage['previous_packet_count'] == len(accumulated)
                and len(packets) == len(receipt['new_packets']),
                'Exact appended stage and packet population required')
        for packet, row in zip(packets, receipt['new_packets']):
            expected = packet[compact.PIN]
            require(canonical(packet) == files[row['name']]
                    and expected == row['compact_packet_sha256'],
                    'Original appended packet bytes differ')
            accumulated.append((packet, expected))
            rows.append({
                'packet_ordinal': len(accumulated), 'origin': 'appended_stage',
                'stage_ordinal': selected_stage_count+index,
                'stage_request_ordinal': row['original_request_ordinal'],
                'compact_packet_sha256': expected,
            })
        require(stage['updated_packet_count'] == len(accumulated),
                'Exact cumulative appended packet count differs')


def _checkpoint(inputs, selected_files, stages, maximum_input, maximum_output):
    matrix.integer(maximum_input, 1, MAX_INPUT_BYTES)
    matrix.integer(maximum_output, 1, MAX_OUTPUT_BYTES)
    selected, selected_checked, selected_prior, before, plan = inputs
    pins = _stage_pins(stages, selected['selected_remaining_packet_capacity'])
    require(not (set(pins) & set(selected['selected_stage_sha256s'])),
            'Additional batch may not repeat an asserted selected-stage digest')
    initial_bytes = sum(map(len, selected_files.values()))
    require(initial_bytes < maximum_input, 'No remaining checkpoint input byte capacity')
    stage_bytes = 0
    for files, _ in stages:
        require(type(files) is dict and all(type(raw) is bytes for raw in files.values()),
                'Exact retained additional batch bytes required')
        stage_bytes += sum(map(len, files.values()))
        require(initial_bytes+stage_bytes <= maximum_input,
                'Cumulative checkpoint input byte budget exceeded')
    # Chain.project checks the exact order, receipt and packet identities,
    # roster continuity and scope partition at every added stage.
    appended = chain.project(stages, selected_prior, chain.MAX_INPUT_BYTES)
    require(appended['initial_gap_requests_sha256'] == plan[gap.PIN]
            and appended['initial_coverage_sha256'] == before[coverage.PIN]
            and appended['full_query_sha256'] == selected['full_query_sha256']
            and canonical(appended['target']) == canonical(selected['target']),
            'First additional batch must consume exact selected final roster and target')
    require(appended['aggregate_input_byte_count'] ==
            sum(len(canonical(packet)) for packet, _ in selected_prior)+stage_bytes,
            'Exact appended chain input byte accounting differs')
    accumulated = list(selected_prior)
    rows = _selected_rows(selected)
    selected_stage_count = selected['selected_stage_count']
    _append_rows(stages, appended, accumulated, rows, selected_stage_count)
    final_pins = [pin for _, pin in accumulated]
    selected_pins = selected['selected_final_packet_sha256s']
    require(final_pins == appended['final_packet_sha256s']
            and final_pins[:len(selected_pins)] == selected_pins
            and len(final_pins) == len(set(final_pins)) <= coverage.MAX_PACKETS,
            'Checkpoint must preserve exact selected ordered packet prefix')
    final_coverage = coverage.project(accumulated)
    final_plan = selected_verification._plan(final_coverage, selected['target'])
    require(final_coverage[coverage.PIN] == appended['final_coverage_sha256']
            and final_plan[gap.PIN] == appended['final_gap_requests_sha256']
            and canonical(final_coverage) == stages[-1][0][batch.COVERAGE]
            and canonical(final_plan) == stages[-1][0][batch.REMAINING],
            'Exact final appended coverage and remaining roster differ')
    original_count = len(selected['initial_packet_sha256s'])
    original_coverage = coverage.project(accumulated[:original_count])
    original_plan = selected_verification._plan(original_coverage, selected['target'])
    original_missing = batch._missing_cells(original_plan)
    selected_missing = batch._missing_cells(plan)
    final_missing = batch._missing_cells(final_plan)
    require(final_missing <= selected_missing <= original_missing,
            'Checkpoint may not introduce previously fulfilled scopes')
    initial = len(original_missing)
    previously = len(original_missing-selected_missing)
    newly = len(selected_missing-final_missing)
    pending = len(final_missing)
    require(initial == previously+newly+pending
            and initial == selected['initial_target_missing_scope_count']
            and previously == selected['selected_fulfilled_target_scope_count']
            and newly == appended['newly_fulfilled_target_scope_count'],
            'Exact original, selected and appended scope partitions differ')
    files = {}
    packet_rows = []
    for (packet, expected), row in zip(accumulated, rows):
        name = _packet_name(row['packet_ordinal'])
        raw = canonical(packet)
        require(row['compact_packet_sha256'] == expected, 'Packet lineage digest differs')
        if row['packet_ordinal'] <= len(selected_pins):
            require(raw == selected_files[selection._packet_name(row['packet_ordinal'])],
                    'Selected packet may not be rewritten')
        files[name] = raw
        packet_rows.append({**row, 'name': name, 'byte_count': len(raw),
                            'compact_packet_bytes_sha256': digest(packet)})
    files[COVERAGE] = canonical(final_coverage)
    files[REMAINING] = canonical(final_plan)
    receipt = {
        'format': FORMAT,
        'selected_package_sha256': selected[selection.PIN],
        'selected_package_verification_sha256': selected_checked[selected_verification.PIN],
        'asserted_original_comparison_sha256': selected['comparison_sha256'],
        'asserted_original_selected_chain_verification_sha256': selected['selected_chain_verification_sha256'],
        'asserted_original_selected_stage_sha256s': selected['selected_stage_sha256s'],
        'selected_stage_count': selected_stage_count,
        'appended_stage_sha256s': pins,
        'appended_stage_count': len(pins),
        'appended_chain_verification_sha256': appended[chain.PIN],
        'appended_stages': appended['stages'],
        'full_query_sha256': selected['full_query_sha256'],
        'target': selected['target'],
        'original_packet_sha256s': selected['initial_packet_sha256s'],
        'selected_packet_sha256s': selected_pins,
        'final_packet_sha256s': final_pins,
        'original_packet_count': original_count,
        'selected_packet_count': len(selected_pins),
        'final_packet_count': len(final_pins),
        'appended_packet_count': len(final_pins)-len(selected_pins),
        'remaining_packet_capacity': coverage.MAX_PACKETS-len(final_pins),
        'original_coverage_sha256': original_coverage[coverage.PIN],
        'selected_coverage_sha256': before[coverage.PIN],
        'final_coverage_sha256': final_coverage[coverage.PIN],
        'original_gap_requests_sha256': original_plan[gap.PIN],
        'selected_gap_requests_sha256': plan[gap.PIN],
        'final_gap_requests_sha256': final_plan[gap.PIN],
        'initial_target_missing_scope_count': initial,
        'selected_fulfilled_target_scope_count': previously,
        'appended_fulfilled_target_scope_count': newly,
        'remaining_target_missing_scope_count': pending,
        'explicit_target_fully_supplied': pending == 0,
        'packet_capacity_exhausted_with_target_gaps': (
            len(final_pins) == coverage.MAX_PACKETS and pending > 0),
        'coverage_measurement_delta_from_original': batch._coverage_delta(original_coverage, final_coverage),
        'coverage_measurement_delta_from_selection': batch._coverage_delta(before, final_coverage),
        'packets': packet_rows,
        'selected_input_byte_count': initial_bytes,
        'appended_input_byte_count': stage_bytes,
        'aggregate_input_byte_count': initial_bytes+stage_bytes,
        'maximum_input_bytes': maximum_input,
        'maximum_output_bytes': maximum_output,
        'files': handoff._manifest(files),
        'selected_package_independently_structurally_verified': True,
        'all_appended_standard_batches_independently_structurally_verified': True,
        'original_selected_ordered_packet_prefix_preserved_exactly': True,
        'exact_original_target_and_roster_continuity_reconstructed': True,
        'final_coverage_and_remaining_roster_reproduced': True,
        'original_full_query_replay_assertions_retained_not_independently_reproduced': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    limits = _limits(len(final_pins))
    handoff._bounded(files, limits, maximum_output)
    return files, limits, receipt


def project(selected_files, selected_pin, verification_pin, stages, maximum_input, maximum_output):
    """Pure checkpoint projection from exact selected and standard batch bytes."""
    inputs = continuation._selected_inputs(selected_files, selected_pin, verification_pin)
    files, _, receipt = _checkpoint(inputs, selected_files, stages, maximum_input, maximum_output)
    return files, receipt


def _package(selected_root, selected_pin, verification_pin, retained_verification,
             stage_bindings, maximum_input, maximum_output, *, confirmed=False, extras=()):
    require(confirmed is True and matrix.pin(verification_pin),
            'Explicit local checkpoint confirmation and independent verification pin required')
    matrix.integer(maximum_input, 1, MAX_INPUT_BYTES)
    matrix.integer(maximum_output, 1, MAX_OUTPUT_BYTES)
    _stage_pins(stage_bindings, coverage.MAX_PACKETS-3)
    selected_root = single.clientop._root(Path(selected_root), verify=True)
    retained_verification = single.review._path(retained_verification)
    roots = [(single.clientop._root(Path(path), verify=True), pin) for path, pin in stage_bindings]
    protected = [retained_verification, *[root for root, _ in roots], *extras]
    single.operator._separate([selected_root, *map(single.review._path, protected)])
    selected_files, selected_receipt, checked, recheck = selected_verification._material(
        selected_root, selected_pin, confirmed=True, extras=protected)
    require(checked[selected_verification.PIN] == verification_pin,
            'Exact retained selected verification differs')
    verification_raw = canonical(checked)
    single.reviewop._repeat(retained_verification, verification_raw,
                            selected_verification.MAX_RECEIPT_BYTES)
    _stage_pins(stage_bindings, selected_receipt['selected_remaining_packet_capacity'])
    total = sum(map(len, selected_files.values()))
    stages, retained = [], []
    for root, pin in roots:
        require(total < maximum_input, 'No remaining checkpoint input capacity')
        files, limits, size = chain._load_stage(root, pin, maximum_input-total)
        stages.append((files, pin))
        retained.append((root, files, limits))
        total += size
    inputs = continuation._selected_inputs(selected_files, selected_pin, verification_pin)
    files, limits, receipt = _checkpoint(
        inputs, selected_files, stages, maximum_input, maximum_output)
    require(receipt['aggregate_input_byte_count'] == total,
            'Exact cumulative checkpoint input byte accounting differs')
    for root, stage_files, stage_limits in retained:
        single.clientop.ws.exact_names(root, tuple(stage_limits))
        for name, raw in stage_files.items():
            single.reviewop._repeat(root/name, raw, stage_limits[name])
        single.clientop.ws.exact_names(root, tuple(stage_limits))
    recheck()
    single.reviewop._repeat(retained_verification, verification_raw,
                            selected_verification.MAX_RECEIPT_BYTES)
    return files, limits, receipt


def preview(*args, confirmed=False):
    return _package(*args, confirmed=confirmed)[2]


def retain(*args, target, expected, confirmed=False, verify_existing=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit checkpoint retention and independent preview digest required')
    root = single.clientop._root(Path(target), verify=verify_existing)
    files, limits, receipt = _package(*args, confirmed=True, extras=[root])
    require(receipt[PIN] == expected, 'Original exact checkpoint preview changed')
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
        p.add_argument('--retained-selected-chain-verification', type=Path, required=True)
        p.add_argument('--batch', nargs=2, action='append', required=True, metavar=('PATH', 'SHA256'))
        p.add_argument('--max-checkpoint-input-bytes', type=int, required=True)
        p.add_argument('--max-checkpoint-output-bytes', type=int, required=True)
        p.add_argument('--confirm-local-gap-checkpoint', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.retained_selected_chain, a.selected_chain_package_sha256,
                a.selected_chain_verification_sha256, a.retained_selected_chain_verification,
                a.batch, a.max_checkpoint_input_bytes, a.max_checkpoint_output_bytes)
        result = (preview(*args, confirmed=True) if a.operation == 'preview' else retain(
            *args, target=a.output, expected=a.expected_sha256, confirmed=True,
            verify_existing=a.operation == 'verify'))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private gap checkpoint refused; inspect exact selected package, ordered batches and budgets.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
