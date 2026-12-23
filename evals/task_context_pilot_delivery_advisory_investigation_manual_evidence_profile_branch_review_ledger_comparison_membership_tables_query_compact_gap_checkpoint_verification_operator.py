"""Verify the compact cumulative checkpoint without its source directories.

Actual retained compact packets reproduce each stage's request scope,
all three coverage states and all three gap rosters. Original package,
comparison, batch and verification digests remain lineage assertions:
their underlying package bytes were not supplied to this verifier.

No original query, table package or external provider is opened. A
structurally consistent independently pinned checkpoint is not evidence
of source truth, authenticated review or authorization.
"""
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_operator as checkpoint
from . import task_context_pilot_replay as replay

selection = checkpoint.selection
selected_verification = checkpoint.selected_verification
single = checkpoint.single
chain = checkpoint.chain
batch = checkpoint.batch
gap = checkpoint.gap
coverage = checkpoint.coverage
compact = checkpoint.compact
matrix = checkpoint.matrix
canonical = checkpoint.canonical
digest = checkpoint.digest
require = checkpoint.require
verifier = checkpoint.verifier
handoff = checkpoint.handoff

FORMAT = checkpoint.FORMAT + '-standalone-verification.v1'
PIN = 'branch_analysis_review_selection_membership_tables_query_compact_gap_checkpoint_verification_sha256'
MAX_RECEIPT_BYTES = 512 * 1024
PINS = (
    'selected_package_sha256', 'selected_package_verification_sha256',
    'asserted_original_comparison_sha256', 'asserted_original_selected_chain_verification_sha256',
    'appended_chain_verification_sha256', 'full_query_sha256',
    'original_coverage_sha256', 'selected_coverage_sha256', 'final_coverage_sha256',
    'original_gap_requests_sha256', 'selected_gap_requests_sha256', 'final_gap_requests_sha256',
)
TRUE_FIELDS = (
    'selected_package_independently_structurally_verified',
    'all_appended_standard_batches_independently_structurally_verified',
    'original_selected_ordered_packet_prefix_preserved_exactly',
    'exact_original_target_and_roster_continuity_reconstructed',
    'final_coverage_and_remaining_roster_reproduced',
    'original_full_query_replay_assertions_retained_not_independently_reproduced',
    'authoritative_original_source_replay_still_required',
)
RECEIPT_FIELDS = (
    'format', *PINS, 'asserted_original_selected_stage_sha256s',
    'selected_stage_count', 'appended_stage_sha256s', 'appended_stage_count', 'appended_stages',
    'target', 'original_packet_sha256s', 'selected_packet_sha256s', 'final_packet_sha256s',
    'original_packet_count', 'selected_packet_count', 'final_packet_count',
    'appended_packet_count', 'remaining_packet_capacity', 'initial_target_missing_scope_count',
    'selected_fulfilled_target_scope_count', 'appended_fulfilled_target_scope_count',
    'remaining_target_missing_scope_count', 'explicit_target_fully_supplied',
    'packet_capacity_exhausted_with_target_gaps', 'coverage_measurement_delta_from_original',
    'coverage_measurement_delta_from_selection', 'packets', 'selected_input_byte_count',
    'appended_input_byte_count', 'aggregate_input_byte_count', 'maximum_input_bytes',
    'maximum_output_bytes', 'files', *TRUE_FIELDS, *checkpoint.FALSE_FIELDS, checkpoint.PIN,
)
PACKET_FIELDS = (
    'packet_ordinal', 'origin', 'stage_ordinal', 'stage_request_ordinal',
    'compact_packet_sha256', 'name', 'byte_count', 'compact_packet_bytes_sha256',
)
APPENDED_ASSERTION_FIELDS = (
    'batch_sha256', 'standalone_verification_sha256', 'package_file_count', 'package_byte_count',
)
STAGE_FIELDS = (
    'stage_ordinal', 'input_gap_requests_sha256', 'output_gap_requests_sha256',
    'input_coverage_sha256', 'output_coverage_sha256', 'selected_stage_request_ordinals',
    'previous_packet_count', 'new_packet_count', 'updated_packet_count', 'new_packet_sha256s',
    'previous_target_missing_scope_count', 'newly_fulfilled_scope_count',
    'remaining_target_missing_scope_count', 'fulfilled_scopes',
)
FALSE_FIELDS = tuple(dict.fromkeys((*checkpoint.FALSE_FIELDS,
    'original_selected_package_replayed',
    'original_selected_verification_receipt_replayed',
    'appended_standard_batch_packages_replayed',
    'appended_standard_batch_verification_digests_independently_reproduced',
    'asserted_original_input_byte_counts_independently_measured',
    'checkpoint_creator_identity_verified',
    'checkpoint_freshness_verified',
)))


def _pin_list(value, field, count):
    pins = value[field]
    require(type(pins) is list and len(pins) == count
            and all(matrix.pin(pin) for pin in pins) and len(set(pins)) == count,
            'Exact distinct ordered checkpoint digest population required')
    return pins


def _receipt(raw, expected):
    value = verifier._json(raw, checkpoint.MAX_RECEIPT_BYTES)
    matrix.exact(value, RECEIPT_FIELDS)
    require(matrix.pin(expected) and value[checkpoint.PIN] == expected
            and digest({key: item for key, item in value.items() if key != checkpoint.PIN}) == expected
            and value['format'] == checkpoint.FORMAT
            and all(matrix.pin(value[key]) for key in PINS)
            and all(value[key] is True for key in TRUE_FIELDS)
            and all(value[key] is False for key in checkpoint.FALSE_FIELDS),
            'Exact independently pinned nonauthorizing checkpoint receipt required')
    final_count = matrix.integer(value['final_packet_count'], 4, coverage.MAX_PACKETS)
    original_count = matrix.integer(value['original_packet_count'], 2, final_count-2)
    selected_count = matrix.integer(value['selected_packet_count'], original_count+1, final_count-1)
    selected_stages = matrix.integer(value['selected_stage_count'], 1, selected_count-original_count)
    appended_stages = matrix.integer(value['appended_stage_count'], 1, final_count-selected_count)
    matrix.integer(value['appended_packet_count'], final_count-selected_count, final_count-selected_count)
    matrix.integer(value['remaining_packet_capacity'],
                   coverage.MAX_PACKETS-final_count, coverage.MAX_PACKETS-final_count)
    original_pins = _pin_list(value, 'original_packet_sha256s', original_count)
    selected_pins = _pin_list(value, 'selected_packet_sha256s', selected_count)
    final_pins = _pin_list(value, 'final_packet_sha256s', final_count)
    require(final_pins[:selected_count] == selected_pins
            and selected_pins[:original_count] == original_pins,
            'Exact original and selected packet prefixes required')
    selected_stage_pins = _pin_list(value, 'asserted_original_selected_stage_sha256s', selected_stages)
    appended_stage_pins = _pin_list(value, 'appended_stage_sha256s', appended_stages)
    require(not (set(selected_stage_pins) & set(appended_stage_pins)),
            'Duplicate selected and appended stage identity refused')
    matrix.exact(value['target'], selected_verification.TARGET_FIELDS)
    require(type(value['packets']) is list and len(value['packets']) == final_count
            and type(value['appended_stages']) is list and len(value['appended_stages']) == appended_stages,
            'Exact checkpoint packet and appended stage populations required')
    limit = matrix.integer(value['maximum_input_bytes'], 1, checkpoint.MAX_INPUT_BYTES)
    matrix.integer(value['maximum_output_bytes'], 1, checkpoint.MAX_OUTPUT_BYTES)
    selected_bytes = matrix.integer(value['selected_input_byte_count'], 1, selection.MAX_PACKAGE_BYTES)
    appended_bytes = matrix.integer(value['appended_input_byte_count'], 1, appended_stages*batch.MAX_BYTES)
    matrix.integer(value['aggregate_input_byte_count'], selected_bytes+appended_bytes,
                   selected_bytes+appended_bytes)
    require(selected_bytes+appended_bytes <= limit,
            'Asserted original input byte accounting exceeds checkpoint budget')
    return value


def _manifest(files, receipt):
    limits = checkpoint._limits(receipt['final_packet_count'])
    handoff._bounded(files, limits, receipt['maximum_output_bytes'])
    require(set(files) == set(limits), 'Exact fixed checkpoint file population required')
    manifest = handoff._manifest({name: raw for name, raw in files.items() if name != checkpoint.RECEIPT})
    require(canonical(receipt['files']) == canonical(manifest), 'Exact retained checkpoint manifest differs')


def _packets(files, value):
    original_count = value['original_packet_count']
    selected_count = value['selected_packet_count']
    stage_count = value['selected_stage_count']+value['appended_stage_count']
    packets, groups = [], []
    for i, row in enumerate(value['packets'], 1):
        matrix.exact(row, PACKET_FIELDS)
        matrix.integer(row['packet_ordinal'], i, i)
        expected = value['final_packet_sha256s'][i-1]
        name = checkpoint._packet_name(i)
        raw = files[name]
        packet = verifier._json(raw, compact.MAX_BYTES)
        single.verify.project(packet, expected)
        require(row['name'] == name and row['compact_packet_sha256'] == expected
                and row['compact_packet_bytes_sha256'] == digest(packet),
                'Exact checkpoint packet name, content and digest required')
        matrix.integer(row['byte_count'], len(raw), len(raw))
        packets.append((packet, expected))
        if i <= original_count:
            require(row['origin'] == 'original' and row['stage_ordinal'] is None
                    and row['stage_request_ordinal'] is None,
                    'Original checkpoint packet cannot carry invented stage lineage')
            continue
        selected = i <= selected_count
        origin = 'selected_stage' if selected else 'appended_stage'
        require(row['origin'] == origin, 'Exact checkpoint packet origin required')
        stage = matrix.integer(row['stage_ordinal'], 1, stage_count)
        require((stage <= value['selected_stage_count']) is selected
                and len(groups) <= stage <= len(groups)+1,
                'Checkpoint stage ordinals must be contiguous and preserve selection boundary')
        if stage == len(groups)+1:
            groups.append([])
        request = matrix.integer(row['stage_request_ordinal'], 1, gap.MAX_REQUESTS)
        require(not groups[-1] or request > groups[-1][-1][0],
                'Checkpoint request ordinals must be increasing within each stage')
        groups[-1].append((request, packet, expected))
    require(len(groups) == stage_count, 'Exact checkpoint stage population required')
    return packets[:original_count], groups


def _coverage_identity(value, cover, plan, prefix):
    require(value[prefix+'_coverage_sha256'] == cover[coverage.PIN]
            and value[prefix+'_gap_requests_sha256'] == plan[gap.PIN]
            and cover['branch_analysis_review_selection_membership_tables_query_sha256'] ==
            value['full_query_sha256'],
            'Exact checkpoint coverage, gap roster and original query identity differ')


def _stage(current, before, plan, group, target, stage_ordinal):
    ordinals = [ordinal for ordinal, _, _ in group]
    chosen = batch._selected(plan, current, ordinals)
    fulfilled = batch._request_cells(chosen)
    missing_before = batch._missing_cells(plan)
    require(bool(fulfilled) and fulfilled <= missing_before,
            'Each stage must fulfill exact previously missing scopes')
    for request, (_, packet, pin) in zip(chosen, group):
        require(canonical(packet['selected_population_ids']) == canonical(request['population_ids'])
                and canonical(packet['selected_query_ordinals']) == canonical(request['query_ordinals'])
                and packet['maximum_packet_bytes'] == request['maximum_compact_packet_bytes'],
                'Checkpoint packet does not match exact stage-local request scope or budget')
    accumulated = [*current, *((packet, pin) for _, packet, pin in group)]
    after = coverage.project(accumulated)
    remaining = selected_verification._plan(after, target)
    missing_after = batch._missing_cells(remaining)
    require(missing_after == missing_before-fulfilled,
            'Checkpoint stage must conserve exact target scope population')
    row = {
        'stage_ordinal': stage_ordinal,
        'input_gap_requests_sha256': plan[gap.PIN],
        'output_gap_requests_sha256': remaining[gap.PIN],
        'input_coverage_sha256': before[coverage.PIN],
        'output_coverage_sha256': after[coverage.PIN],
        'selected_stage_request_ordinals': ordinals,
        'previous_packet_count': len(current),
        'new_packet_count': len(group),
        'updated_packet_count': len(accumulated),
        'new_packet_sha256s': [pin for _, _, pin in group],
        'previous_target_missing_scope_count': len(missing_before),
        'newly_fulfilled_scope_count': len(fulfilled),
        'remaining_target_missing_scope_count': len(missing_after),
        'fulfilled_scopes': chain._scope_rows(fulfilled),
    }
    return accumulated, after, remaining, row


def _check_appended(value, original, reconstructed, ordinal):
    matrix.exact(original, (*STAGE_FIELDS, *APPENDED_ASSERTION_FIELDS))
    expected = dict(reconstructed, stage_ordinal=ordinal)
    require(canonical({key: original[key] for key in STAGE_FIELDS}) == canonical(expected),
            'Appended stage scope and coverage arithmetic do not reproduce')
    require(original['batch_sha256'] == value['appended_stage_sha256s'][ordinal-1]
            and matrix.pin(original['standalone_verification_sha256']),
            'Exact asserted appended stage identity required')
    matrix.integer(original['package_file_count'], expected['new_packet_count']+3,
                   expected['new_packet_count']+3)
    # Byte count is an assertion here: the original package was not
    # supplied. Bound it and reconcile asserted totals but do not
    # claim to independently measure it.
    matrix.integer(original['package_byte_count'], 1, batch.MAX_BYTES)


def _replay(value, prior, groups):
    original = coverage.project(prior)
    initial_plan = selected_verification._plan(original, value['target'])
    _coverage_identity(value, original, initial_plan, 'original')
    original_missing = batch._missing_cells(initial_plan)
    current, before, plan = list(prior), original, initial_plan
    rows = []
    selected_cover = selected_plan = None
    selected_count = value['selected_stage_count']
    for i, group in enumerate(groups, 1):
        current, before, plan, row = _stage(current, before, plan, group, value['target'], i)
        if i > selected_count:
            index = i-selected_count
            _check_appended(value, value['appended_stages'][index-1], row, index)
        elif i == selected_count:
            selected_cover, selected_plan = before, plan
            _coverage_identity(value, selected_cover, selected_plan, 'selected')
            require([pin for _, pin in current] == value['selected_packet_sha256s'],
                    'Exact selected boundary packet population differs')
        rows.append(row)
    require(selected_cover is not None and selected_plan is not None,
            'Exact selected boundary required')
    _coverage_identity(value, before, plan, 'final')
    require([pin for _, pin in current] == value['final_packet_sha256s'],
            'Exact final checkpoint packet population differs')
    selected_missing = batch._missing_cells(selected_plan)
    final_missing = batch._missing_cells(plan)
    require(final_missing <= selected_missing <= original_missing,
            'Exact original, selected and final scope subset relation required')
    counts = {
        'initial_target_missing_scope_count': len(original_missing),
        'selected_fulfilled_target_scope_count': len(original_missing-selected_missing),
        'appended_fulfilled_target_scope_count': len(selected_missing-final_missing),
        'remaining_target_missing_scope_count': len(final_missing),
    }
    for key, count in counts.items():
        matrix.integer(value[key], count, count)
    require(value['explicit_target_fully_supplied'] is (not final_missing)
            and value['packet_capacity_exhausted_with_target_gaps'] is (
                len(current) == coverage.MAX_PACKETS and bool(final_missing))
            and canonical(value['coverage_measurement_delta_from_original']) ==
            canonical(batch._coverage_delta(original, before))
            and canonical(value['coverage_measurement_delta_from_selection']) ==
            canonical(batch._coverage_delta(selected_cover, before)),
            'Exact checkpoint coverage denominators or terminal status differ')
    require(sum(row['package_byte_count'] for row in value['appended_stages']) ==
            value['appended_input_byte_count'], 'Asserted appended package byte totals differ')
    return before, plan, rows


def verify_files(files, expected):
    require(type(files) is dict and checkpoint.RECEIPT in files
            and all(type(raw) is bytes for raw in files.values()),
            'Exact private checkpoint files required')
    value = _receipt(files[checkpoint.RECEIPT], expected)
    _manifest(files, value)
    prior, groups = _packets(files, value)
    final, remaining, rows = _replay(value, prior, groups)
    require(files[checkpoint.COVERAGE] == canonical(final)
            and files[checkpoint.REMAINING] == canonical(remaining),
            'Exact final checkpoint coverage and remaining roster bytes differ')
    result = {
        'format': FORMAT,
        'checkpoint_sha256': expected,
        'checkpoint_receipt_bytes_sha256': digest(value),
        'package_file_count': len(files), 'package_byte_count': sum(map(len, files.values())),
        'files': handoff._manifest(files),
        **{key: value[key] for key in (
            'full_query_sha256', 'target', 'original_packet_sha256s', 'selected_packet_sha256s',
            'final_packet_sha256s', 'original_coverage_sha256', 'selected_coverage_sha256',
            'final_coverage_sha256', 'original_gap_requests_sha256', 'selected_gap_requests_sha256',
            'final_gap_requests_sha256', 'initial_target_missing_scope_count',
            'selected_fulfilled_target_scope_count', 'appended_fulfilled_target_scope_count',
            'remaining_target_missing_scope_count', 'remaining_packet_capacity',
            'explicit_target_fully_supplied', 'packet_capacity_exhausted_with_target_gaps',
        )},
        'reconstructed_stage_scopes': rows,
        'asserted_selected_package_sha256': value['selected_package_sha256'],
        'asserted_selected_package_verification_sha256': value['selected_package_verification_sha256'],
        'asserted_original_comparison_sha256': value['asserted_original_comparison_sha256'],
        'asserted_original_selected_chain_verification_sha256':
            value['asserted_original_selected_chain_verification_sha256'],
        'asserted_original_selected_stage_sha256s': value['asserted_original_selected_stage_sha256s'],
        'asserted_appended_stage_sha256s': value['appended_stage_sha256s'],
        'asserted_appended_chain_verification_sha256': value['appended_chain_verification_sha256'],
        'asserted_original_input_byte_count': value['aggregate_input_byte_count'],
        'independent_exact_checkpoint_receipt_digest_checked': True,
        'exact_fixed_checkpoint_files_and_manifest_checked': True,
        'all_packet_bytes_independently_structurally_verified': True,
        'original_selected_and_final_coverage_and_gap_rosters_reproduced': True,
        'stage_local_request_scopes_independently_reconstructed': True,
        'original_package_lineage_and_input_byte_counts_remain_assertions': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_RECEIPT_BYTES,
            'Private standalone checkpoint verification exceeds byte budget')
    return result


@replay.unchanged_sources
def _material(root, expected, *, confirmed=False, extras=()):
    require(confirmed is True, 'Explicit local standalone checkpoint verification required')
    root = single.clientop._root(Path(root), verify=True)
    single.operator._separate([root, *map(single.review._path, extras)])
    raw = single.storage._private_bytes(root/checkpoint.RECEIPT, checkpoint.MAX_RECEIPT_BYTES)
    value = _receipt(raw, expected)
    limits = checkpoint._limits(value['final_packet_count'])
    single.clientop.ws.exact_names(root, tuple(limits))
    files = {checkpoint.RECEIPT: raw}
    total = len(raw)
    for name, maximum in limits.items():
        if name == checkpoint.RECEIPT:
            continue
        allowance = min(maximum, value['maximum_output_bytes']-total)
        require(allowance > 0, 'Retained checkpoint exceeds original output byte budget')
        files[name] = single.storage._private_bytes(root/name, allowance)
        total += len(files[name])
    result = verify_files(files, expected)

    def recheck():
        single.clientop.ws.exact_names(root, tuple(limits))
        for name, content in files.items():
            single.reviewop._repeat(root/name, content, limits[name])
        single.clientop.ws.exact_names(root, tuple(limits))

    recheck()
    return files, value, result, recheck


def preview(root, expected, *, confirmed=False, extras=()):
    return _material(root, expected, confirmed=confirmed, extras=extras)[2]


def retain(root, expected, *, target, verification_pin, confirmed=False, verify_existing=False):
    require(confirmed is True and matrix.pin(verification_pin),
            'Explicit checkpoint verification retention and independent preview digest required')
    target = single.review._path(target)
    result = preview(root, expected, confirmed=True, extras=[target])
    require(result[PIN] == verification_pin, 'Original exact checkpoint verification preview changed')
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
        p.add_argument('--retained-gap-checkpoint', type=Path, required=True)
        p.add_argument('--gap-checkpoint-sha256', required=True)
        p.add_argument('--confirm-local-gap-checkpoint-verification', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.retained_gap_checkpoint, a.gap_checkpoint_sha256)
        result = (preview(*args, confirmed=True) if a.operation == 'preview' else retain(
            *args, target=a.output, verification_pin=a.expected_sha256, confirmed=True,
            verify_existing=a.operation == 'verify'))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private checkpoint verification refused; inspect exact checkpoint bytes, pins and scope.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
