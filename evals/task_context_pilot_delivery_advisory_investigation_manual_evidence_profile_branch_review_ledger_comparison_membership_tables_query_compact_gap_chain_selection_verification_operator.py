"""Verify the exact retained files of a selected compact gap chain package.

This downstream check uses an independently pinned selection receipt
and actual packet bytes. It reconstructs the original and final
coverage, initial and remaining gap rosters, and per-stage request
scopes from the ordered packet population and explicit target.

It does not reopen the original comparison, batch directories, full
query or source. Original batch receipt digests, comparison replay
and exclusions involving unselected alternatives remain assertions,
not independently reproduced facts. No further retrieval is executed.
"""
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_chain_selection_operator as selection
from . import task_context_pilot_replay as replay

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

FORMAT = selection.FORMAT + '-standalone-verification.v1'
PIN = 'branch_analysis_review_selection_membership_tables_query_compact_gap_chain_selected_verification_sha256'
MAX_RECEIPT_BYTES = 256 * 1024
FALSE_FIELDS = tuple(dict.fromkeys((*selection.FALSE_FIELDS,
    'original_comparison_replayed',
    'original_batch_packages_replayed',
    'original_batch_receipt_digests_independently_reproduced',
    'original_chain_verification_digest_independently_reproduced',
    'unselected_branch_exclusions_independently_reproduced',
    'original_selection_made_by_authenticated_human_verified',
    'original_receipt_freshness_verified',
)))
TARGET_FIELDS = (
    'target_mode', 'target_population_ids', 'target_query_ordinals',
    'target_measurement_scope_count', 'max_populations_per_request',
    'maximum_request_count', 'maximum_compact_packet_bytes',
)
PACKET_FIELDS = (
    'packet_ordinal', 'origin', 'selected_stage_ordinal',
    'selected_stage_request_ordinal', 'compact_packet_sha256',
    'name', 'byte_count', 'compact_packet_bytes_sha256',
)
PINS = (
    'comparison_sha256', 'comparison_bytes_sha256', 'full_query_sha256',
    'initial_gap_requests_sha256', 'initial_coverage_sha256',
    'selected_chain_verification_sha256', 'selected_final_coverage_sha256',
    'selected_final_gap_requests_sha256',
)
TRUE_FIELDS = (
    'all_compared_branches_independently_structurally_verified',
    'selected_branch_independently_structurally_verified',
    'only_explicitly_selected_branch_packets_retained',
    'original_packet_prefix_preserved_exactly',
    'final_coverage_and_remaining_roster_reproduced',
    'original_full_query_replay_assertions_not_independently_reproduced',
    'authoritative_original_source_replay_still_required',
)
RECEIPT_FIELDS = (
    'format', *PINS, 'initial_packet_sha256s', 'compared_branch_count',
    'selected_branch_ordinal', 'selected_stage_sha256s', 'selected_stage_count',
    'unselected_branch_count', 'unselected_only_new_packet_identity_count',
    'selected_new_packet_count', 'selected_packet_count', 'selected_final_packet_sha256s',
    'selected_remaining_packet_capacity', 'target', 'initial_target_missing_scope_count',
    'selected_fulfilled_target_scope_count', 'selected_remaining_target_missing_scope_count',
    'selected_explicit_target_fully_supplied',
    'selected_packet_capacity_exhausted_with_target_gaps',
    'selected_coverage_measurement_delta', 'packets', 'maximum_package_bytes',
    'files', *TRUE_FIELDS, *selection.FALSE_FIELDS, selection.PIN,
)


def _receipt(raw, expected):
    value = verifier._json(raw, selection.MAX_RECEIPT_BYTES)
    matrix.exact(value, RECEIPT_FIELDS)
    require(matrix.pin(expected) and value[selection.PIN] == expected
            and digest({key: item for key, item in value.items() if key != selection.PIN}) == expected
            and value['format'] == selection.FORMAT
            and all(matrix.pin(value[key]) for key in PINS)
            and all(value[key] is True for key in TRUE_FIELDS)
            and all(value[key] is False for key in selection.FALSE_FIELDS),
            'Exact independently pinned nonauthorizing selection receipt required')
    count = matrix.integer(value['selected_packet_count'], 3, coverage.MAX_PACKETS)
    new = matrix.integer(value['selected_new_packet_count'], 1, count-2)
    stage_count = matrix.integer(value['selected_stage_count'], 1, new)
    branch_count = matrix.integer(value['compared_branch_count'], 2, selection.comparison.MAX_BRANCHES)
    matrix.integer(value['selected_branch_ordinal'], 1, branch_count)
    matrix.integer(value['unselected_branch_count'], branch_count-1, branch_count-1)
    matrix.integer(value['unselected_only_new_packet_identity_count'], 0,
                   (branch_count-1)*(coverage.MAX_PACKETS-(count-new)))
    matrix.integer(value['selected_remaining_packet_capacity'],
                   coverage.MAX_PACKETS-count, coverage.MAX_PACKETS-count)
    matrix.integer(value['maximum_package_bytes'], 1, selection.MAX_PACKAGE_BYTES)
    for field, expected_count in (
            ('initial_packet_sha256s', count-new), ('selected_stage_sha256s', stage_count),
            ('selected_final_packet_sha256s', count)):
        pins = value[field]
        require(type(pins) is list and len(pins) == expected_count
                and all(matrix.pin(pin) for pin in pins)
                and len(set(pins)) == expected_count,
                'Exact ordered distinct retained receipt digest population required')
    require(value['selected_final_packet_sha256s'][:count-new] == value['initial_packet_sha256s'],
            'Exact original packet prefix required')
    matrix.exact(value['target'], TARGET_FIELDS)
    require(type(value['packets']) is list and len(value['packets']) == count,
            'Exact packet receipt population required')
    return value


def _manifest(files, receipt):
    limits = selection._limits(receipt['selected_packet_count'])
    handoff._bounded(files, limits, receipt['maximum_package_bytes'])
    require(set(files) == set(limits), 'Exact fixed selected package file roster required')
    manifest = handoff._manifest({name: raw for name, raw in files.items() if name != selection.RECEIPT})
    require(canonical(receipt['files']) == canonical(manifest),
            'Exact selected package manifest differs')


def _packets(files, receipt):
    prior_count = len(receipt['initial_packet_sha256s'])
    result, groups = [], []
    for i, row in enumerate(receipt['packets'], 1):
        matrix.exact(row, PACKET_FIELDS)
        matrix.integer(row['packet_ordinal'], i, i)
        name = selection._packet_name(i)
        pin = receipt['selected_final_packet_sha256s'][i-1]
        raw = files[name]
        packet = verifier._json(raw, compact.MAX_BYTES)
        single.verify.project(packet, pin)
        require(row['name'] == name and row['compact_packet_sha256'] == pin
                and row['compact_packet_bytes_sha256'] == digest(packet),
                'Exact retained packet filename and independent digest required')
        matrix.integer(row['byte_count'], len(raw), len(raw))
        result.append((packet, pin))
        if i <= prior_count:
            require(row['origin'] == 'original'
                    and row['selected_stage_ordinal'] is None
                    and row['selected_stage_request_ordinal'] is None,
                    'Original packet cannot carry invented selected-stage lineage')
        else:
            require(row['origin'] == 'selected_stage', 'Exact selected packet origin required')
            stage = matrix.integer(row['selected_stage_ordinal'], 1, receipt['selected_stage_count'])
            require(len(groups) <= stage <= len(groups)+1,
                    'Selected packet stage ordinals must be contiguous and ordered')
            if stage == len(groups)+1:
                groups.append([])
            request = matrix.integer(row['selected_stage_request_ordinal'], 1, gap.MAX_REQUESTS)
            require(not groups[-1] or request > groups[-1][-1][0],
                    'Selected request ordinals must be increasing within each stage')
            groups[-1].append((request, packet, pin))
    require(len(groups) == receipt['selected_stage_count'], 'Exact selected stage population required')
    return result[:prior_count], groups


def _plan(value, target):
    result = gap.project(value, value[coverage.PIN], target['target_population_ids'],
                         target['target_query_ordinals'], target['target_mode'],
                         target['max_populations_per_request'], target['maximum_request_count'],
                         target['maximum_compact_packet_bytes'])
    require(canonical(chain._target(result)) == canonical(target), 'Exact retained target contract differs')
    return result


def _replay(receipt, prior, groups):
    current = list(prior)
    initial = coverage.project(current)
    require(initial[coverage.PIN] == receipt['initial_coverage_sha256']
            and initial['branch_analysis_review_selection_membership_tables_query_sha256'] ==
            receipt['full_query_sha256'], 'Exact initial coverage and original query identity differ')
    plan = _plan(initial, receipt['target'])
    require(plan[gap.PIN] == receipt['initial_gap_requests_sha256'],
            'Original gap roster does not reproduce from initial packets')
    initial_missing = batch._missing_cells(plan)
    remaining = set(initial_missing)
    rows = []
    for i, group in enumerate(groups, 1):
        ordinals = [ordinal for ordinal, _, _ in group]
        selected = batch._selected(plan, current, ordinals)
        fulfilled = batch._request_cells(selected)
        require(bool(fulfilled) and fulfilled <= remaining,
                'Every selected stage must fulfill exact distinct previously missing scopes')
        before = len(current)
        for request, (_, packet, pin) in zip(selected, group):
            require(canonical(packet['selected_population_ids']) == canonical(request['population_ids'])
                    and canonical(packet['selected_query_ordinals']) == canonical(request['query_ordinals'])
                    and packet['maximum_packet_bytes'] == request['maximum_compact_packet_bytes'],
                    'Selected packet differs from exact stage-local request scope or budget')
            current.append((packet, pin))
        after = coverage.project(current)
        next_plan = _plan(after, receipt['target'])
        next_missing = batch._missing_cells(next_plan)
        require(next_missing == remaining-fulfilled, 'Stage must conserve exact target scope population')
        rows.append({
            'stage_ordinal': i,
            'input_gap_requests_sha256': plan[gap.PIN],
            'output_gap_requests_sha256': next_plan[gap.PIN],
            'selected_request_ordinals': ordinals,
            'previous_packet_count': before, 'updated_packet_count': len(current),
            'fulfilled_scope_count': len(fulfilled),
            'remaining_scope_count': len(next_missing),
        })
        remaining = next_missing
        plan = next_plan
    require([pin for _, pin in current] == receipt['selected_final_packet_sha256s']
            and after[coverage.PIN] == receipt['selected_final_coverage_sha256']
            and plan[gap.PIN] == receipt['selected_final_gap_requests_sha256'],
            'Exact selected final packet, coverage and gap identities differ')
    for key, expected in (
        ('initial_target_missing_scope_count', len(initial_missing)),
        ('selected_fulfilled_target_scope_count', len(initial_missing-remaining)),
        ('selected_remaining_target_missing_scope_count', len(remaining)),
    ):
        matrix.integer(receipt[key], expected, expected)
    require(receipt['selected_explicit_target_fully_supplied'] is (not remaining)
            and receipt['selected_packet_capacity_exhausted_with_target_gaps'] is (
                len(current) == coverage.MAX_PACKETS and bool(remaining))
            and canonical(receipt['selected_coverage_measurement_delta']) ==
            canonical(batch._coverage_delta(initial, after)),
            'Exact selected final coverage denominators differ')
    return after, plan, rows


def verify_files(files, expected):
    require(type(files) is dict and selection.RECEIPT in files
            and all(type(raw) is bytes for raw in files.values()),
            'Exact private selected package file bytes required')
    receipt = _receipt(files[selection.RECEIPT], expected)
    _manifest(files, receipt)
    prior, groups = _packets(files, receipt)
    after, remaining, rows = _replay(receipt, prior, groups)
    require(files[selection.COVERAGE] == canonical(after)
            and files[selection.REMAINING] == canonical(remaining),
            'Exact final selected coverage or gap roster bytes differ')
    result = {
        'format': FORMAT,
        'selected_package_sha256': expected,
        'selected_package_receipt_bytes_sha256': digest(receipt),
        'package_file_count': len(files), 'package_byte_count': sum(map(len, files.values())),
        'files': handoff._manifest(files),
        'initial_packet_sha256s': receipt['initial_packet_sha256s'],
        'selected_final_packet_sha256s': receipt['selected_final_packet_sha256s'],
        'initial_coverage_sha256': receipt['initial_coverage_sha256'],
        'initial_gap_requests_sha256': receipt['initial_gap_requests_sha256'],
        'selected_final_coverage_sha256': after[coverage.PIN],
        'selected_final_gap_requests_sha256': remaining[gap.PIN],
        'reconstructed_stage_scopes': rows,
        'initial_target_missing_scope_count': receipt['initial_target_missing_scope_count'],
        'selected_fulfilled_target_scope_count': receipt['selected_fulfilled_target_scope_count'],
        'selected_remaining_target_missing_scope_count': receipt['selected_remaining_target_missing_scope_count'],
        'selected_explicit_target_fully_supplied': receipt['selected_explicit_target_fully_supplied'],
        'selected_packet_capacity_exhausted_with_target_gaps': receipt['selected_packet_capacity_exhausted_with_target_gaps'],
        'asserted_original_comparison_sha256': receipt['comparison_sha256'],
        'asserted_selected_chain_verification_sha256': receipt['selected_chain_verification_sha256'],
        'asserted_selected_stage_sha256s': receipt['selected_stage_sha256s'],
        'asserted_unselected_only_new_packet_identity_count': receipt['unselected_only_new_packet_identity_count'],
        'independent_exact_selected_package_receipt_digest_checked': True,
        'exact_fixed_package_files_and_manifest_checked': True,
        'all_packet_bytes_independently_structurally_verified': True,
        'initial_and_final_coverage_and_gap_rosters_reproduced': True,
        'stage_local_request_scopes_independently_reconstructed': True,
        'original_comparison_and_batch_lineage_remain_receipt_assertions': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_RECEIPT_BYTES,
            'Standalone selected package verification exceeds byte budget')
    return result


@replay.unchanged_sources
def _material(root, expected, *, confirmed=False, extras=()):
    """Return exact verified package files and a repeatable private custody check."""
    require(confirmed is True, 'Explicit local standalone selected package verification required')
    root = single.clientop._root(Path(root), verify=True)
    single.operator._separate([root, *map(single.review._path, extras)])
    raw = single.storage._private_bytes(root/selection.RECEIPT, selection.MAX_RECEIPT_BYTES)
    receipt = _receipt(raw, expected)
    limits = selection._limits(receipt['selected_packet_count'])
    single.clientop.ws.exact_names(root, tuple(limits))
    files = {selection.RECEIPT: raw}
    total = len(raw)
    for name, maximum in limits.items():
        if name == selection.RECEIPT:
            continue
        allowance = min(maximum, receipt['maximum_package_bytes']-total)
        require(allowance > 0, 'Selected package exceeds original byte budget')
        files[name] = single.storage._private_bytes(root/name, allowance)
        total += len(files[name])
    result = verify_files(files, expected)

    def recheck():
        single.clientop.ws.exact_names(root, tuple(limits))
        for name, content in files.items():
            single.reviewop._repeat(root/name, content, limits[name])
        single.clientop.ws.exact_names(root, tuple(limits))

    recheck()
    return files, receipt, result, recheck


def preview(root, expected, *, confirmed=False, extras=()):
    return _material(root, expected, confirmed=confirmed, extras=extras)[2]


def retain(root, expected, *, target, verification_pin, confirmed=False, verify_existing=False):
    require(confirmed is True and matrix.pin(verification_pin),
            'Explicit private verification retention and independently recorded preview digest required')
    target = single.review._path(target)
    result = preview(root, expected, confirmed=True, extras=[target])
    require(result[PIN] == verification_pin, 'Original exact selected package verification preview changed')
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
        p.add_argument('--confirm-local-selected-gap-chain-verification', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.retained_selected_chain, a.selected_chain_package_sha256)
        result = (preview(*args, confirmed=True) if a.operation == 'preview' else retain(
            *args, target=a.output, verification_pin=a.expected_sha256, confirmed=True,
            verify_existing=a.operation == 'verify'))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private selected gap chain verification refused; inspect exact package bytes and receipt.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
