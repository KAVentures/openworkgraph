"""Independently replay all checkpoint packet projections against one full query.

Structural checkpoint verification is necessary but does not establish
that retained compact measurements reproduce from the original full
query. This separate operator replays that query from the independently
pinned table package and query specification, then reproduces every
checkpoint packet at its exact original scope and byte budget.

It does not replay the authoritative original source evidence or open
the original comparison or batch directories. It does not collect more
data, dispatch a request, grant permission or authenticate the operator.
"""
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_checkpoint_verification_operator as structural

checkpoint = structural.checkpoint
single = checkpoint.single
batch = checkpoint.batch
coverage = checkpoint.coverage
compact = checkpoint.compact
gap = checkpoint.gap
query = batch.query
fulfillment = batch.fulfillment
matrix = checkpoint.matrix
canonical = checkpoint.canonical
digest = checkpoint.digest
require = checkpoint.require
verifier = checkpoint.verifier

FORMAT = checkpoint.FORMAT + '-full-query-replay.v1'
PIN = 'branch_analysis_review_selection_membership_tables_query_compact_gap_checkpoint_full_query_replay_sha256'
MAX_RECEIPT_BYTES = 512 * 1024
# A full-query replay now opens the original query/table package in
# the filesystem entry point. Do not copy upstream denial fields
# concerning exactly that action into this new verification receipt.
QUERY_REPLAY_FIELDS = frozenset((
    'original_query_report_opened',
    'original_table_package_opened',
    'original_query_specification_opened',
    'original_full_query_opened',
    'original_full_query_independently_replayed',
    'original_prior_packets_reproduced_from_full_query',
    'new_packets_reexecuted_against_full_query',
    'additional_batch_full_query_replay_independently_reproduced',
    'selected_predicates_reexecuted_against_original_membership',
    'original_snapshot_membership_groups_reconstructed',
    'original_membership_group_counts_independently_reproduced',
    'omitted_population_arithmetic_verified',
    'omitted_predicate_arithmetic_verified',
))
FALSE_FIELDS = tuple(dict.fromkeys((
    *(field for field in structural.FALSE_FIELDS if field not in QUERY_REPLAY_FIELDS),
    'authoritative_original_source_evidence_replayed',
    'original_batch_replay_chronology_verified',
    'original_query_operator_authenticated',
    'original_source_truth_verified',
    'new_gap_requests_executed',
    'query_scope_enlarged',
    'independent_source_authorization_verified',
)))


def _inputs(files, expected, structural_pin):
    require(matrix.pin(expected) and matrix.pin(structural_pin),
            'Independent checkpoint and structural verification digests required')
    checked = structural.verify_files(files, expected)
    require(checked[structural.PIN] == structural_pin,
            'Exact standalone checkpoint verification digest differs')
    value = structural._receipt(files[checkpoint.RECEIPT], expected)
    return value, checked


def _projection_rows(files, value, full, full_pin):
    rows = []
    reproduced = []
    byte_count = 0
    for ordinal, expected in enumerate(value['final_packet_sha256s'], 1):
        name = checkpoint._packet_name(ordinal)
        raw = files[name]
        packet = verifier._json(raw, compact.MAX_BYTES)
        actual = fulfillment._reproduce_prior(full, full_pin, packet, expected)
        require(canonical(actual) == raw and actual[compact.PIN] == expected,
                'Checkpoint packet does not reproduce from exact supplied full query')
        byte_count += len(raw)
        reproduced.append((actual, expected))
        rows.append({
            'packet_ordinal': ordinal,
            'origin': value['packets'][ordinal-1]['origin'],
            'stage_ordinal': value['packets'][ordinal-1]['stage_ordinal'],
            'stage_request_ordinal': value['packets'][ordinal-1]['stage_request_ordinal'],
            'compact_packet_sha256': expected,
            'compact_packet_bytes_sha256': digest(actual),
            'selected_population_ids': actual['selected_population_ids'],
            'selected_query_ordinals': actual['selected_query_ordinals'],
            'maximum_packet_bytes': actual['maximum_packet_bytes'],
            'byte_count': len(raw),
        })
    require(len(rows) == value['final_packet_count']
            and [pin for _, pin in reproduced] == value['final_packet_sha256s'],
            'Exact reproduced checkpoint packet population required')
    return rows, reproduced, byte_count


def _project(files, value, checked, full, full_pin):
    require(matrix.pin(full_pin) and full_pin == value['full_query_sha256'],
            'Exact independently retained original full query required')
    query._check(full, full_pin, query.PIN, query.FORMAT, query.MAX_BYTES)
    rows, reproduced, size = _projection_rows(files, value, full, full_pin)
    states = []
    for name, count in (
            ('original', value['original_packet_count']),
            ('selected', value['selected_packet_count']),
            ('final', value['final_packet_count'])):
        cover = coverage.project(reproduced[:count])
        plan = checkpoint.selected_verification._plan(cover, value['target'])
        structural._coverage_identity(value, cover, plan, name)
        states.append({
            'boundary': name,
            'packet_count': count,
            'coverage_sha256': cover[coverage.PIN],
            'gap_requests_sha256': plan[gap.PIN],
            'target_missing_scope_count': len(batch._missing_cells(plan)),
        })
        if name == 'final':
            require(canonical(cover) == files[checkpoint.COVERAGE]
                    and canonical(plan) == files[checkpoint.REMAINING],
                    'Final checkpoint reports do not reproduce after full-query projection')
    original_missing, selected_missing, final_missing = [
        state['target_missing_scope_count'] for state in states]
    require(original_missing == value['initial_target_missing_scope_count']
            and original_missing-selected_missing == value['selected_fulfilled_target_scope_count']
            and selected_missing-final_missing == value['appended_fulfilled_target_scope_count']
            and final_missing == value['remaining_target_missing_scope_count'],
            'Exact checkpoint missing-scope partition must reproduce from full query')
    result = {
        'format': FORMAT,
        'checkpoint_sha256': value[checkpoint.PIN],
        'checkpoint_structural_verification_sha256': checked[structural.PIN],
        'full_query_sha256': full_pin,
        'full_query_bytes_sha256': digest(full),
        'full_query_byte_count': len(canonical(full)),
        'target': value['target'],
        'packet_count': len(rows),
        'reproduced_packet_byte_count': size,
        'reproduced_packets': rows,
        'boundary_states': states,
        'reconstructed_stage_scopes': checked['reconstructed_stage_scopes'],
        'initial_target_missing_scope_count': original_missing,
        'selected_fulfilled_target_scope_count': original_missing-selected_missing,
        'appended_fulfilled_target_scope_count': selected_missing-final_missing,
        'remaining_target_missing_scope_count': final_missing,
        'remaining_packet_capacity': value['remaining_packet_capacity'],
        'explicit_target_fully_supplied': value['explicit_target_fully_supplied'],
        'packet_capacity_exhausted_with_target_gaps': value['packet_capacity_exhausted_with_target_gaps'],
        'asserted_original_comparison_sha256': value['asserted_original_comparison_sha256'],
        'asserted_original_selected_stage_sha256s': value['asserted_original_selected_stage_sha256s'],
        'asserted_appended_stage_sha256s': value['appended_stage_sha256s'],
        'exact_checkpoint_structurally_reverified': True,
        'supplied_original_full_query_identity_checked': True,
        'all_checkpoint_packet_projections_independently_reproduced_from_supplied_full_query': True,
        'all_three_boundary_coverage_and_gap_rosters_reproduced_from_replayed_packets': True,
        'original_historical_batch_and_comparison_digests_remain_assertions': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    # The pure projector checks a supplied full query. A caller must
    # not infer filesystem or table replay merely from this receipt.
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_RECEIPT_BYTES,
            'Private checkpoint full-query replay receipt exceeds byte budget')
    return result


def project(files, expected, structural_pin, full, full_pin):
    """Pure check of all packet projections against a pinned full-query value."""
    value, checked = _inputs(files, expected, structural_pin)
    return _project(files, value, checked, full, full_pin)


def preview(root, expected, structural_pin, retained_structural, query_args,
            full_path, full_pin, *, confirmed=False, extras=()):
    require(confirmed is True and matrix.pin(structural_pin) and matrix.pin(full_pin),
            'Explicit local checkpoint query replay and independent receipt pins required')
    require(isinstance(query_args, (tuple, list)) and len(query_args) == 5,
            'Complete independently pinned original table and query specification required')
    root = single.review._path(root)
    retained_structural = single.review._path(retained_structural)
    full_path = single.review._path(full_path)
    query_root = single.review._path(query_args[0])
    spec = single.review._path(query_args[3])
    output_paths = list(map(single.review._path, extras))
    single.operator._separate([root, retained_structural, full_path,
                               query_root, spec, *output_paths])
    files, value, checked, recheck = structural._material(
        root, expected, confirmed=True,
        extras=[retained_structural, full_path, query_root, spec, *output_paths])
    require(checked[structural.PIN] == structural_pin,
            'Exact independently retained structural verification differs')
    structural_raw = canonical(checked)
    single.reviewop._repeat(retained_structural, structural_raw, structural.MAX_RECEIPT_BYTES)
    require(value['full_query_sha256'] == full_pin, 'Original checkpoint full-query digest differs')
    full = query.preview(*query_args, confirmed=True,
                         extras=[root, retained_structural, full_path, *output_paths])
    require(full[query.PIN] == full_pin, 'Exact original full-query replay differs')
    full_raw = canonical(full)
    single.reviewop._repeat(full_path, full_raw, query.MAX_BYTES)
    result = _project(files, value, checked, full, full_pin)
    # This additional claim is made only by the file-based path after
    # original table and query specification replay, never by project.
    result.pop(PIN)
    result['original_table_and_query_specification_replayed_locally'] = True
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_RECEIPT_BYTES,
            'Private retained checkpoint full-query replay exceeds byte budget')
    recheck()
    single.reviewop._repeat(retained_structural, structural_raw, structural.MAX_RECEIPT_BYTES)
    single.reviewop._repeat(full_path, full_raw, query.MAX_BYTES)
    return result


def retain(*args, target, expected, confirmed=False, verify_existing=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit private full-query replay retention and independent preview digest required')
    target = single.review._path(target)
    result = preview(*args, confirmed=True, extras=[target])
    require(result[PIN] == expected, 'Original exact checkpoint full-query replay preview changed')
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
        p.add_argument('--retained-checkpoint-verification', type=Path, required=True)
        p.add_argument('--checkpoint-verification-sha256', required=True)
        p.add_argument('--retained-selection-membership-tables', type=Path, required=True)
        p.add_argument('--selection-membership-tables-sha256', required=True)
        p.add_argument('--verification-sha256', required=True)
        p.add_argument('--query-specification', type=Path, required=True)
        p.add_argument('--query-specification-sha256', required=True)
        p.add_argument('--retained-query-result', type=Path, required=True)
        p.add_argument('--query-sha256', required=True)
        p.add_argument('--confirm-local-membership-table-verification', action='store_true', required=True)
        p.add_argument('--confirm-local-membership-query', action='store_true', required=True)
        p.add_argument('--confirm-local-gap-checkpoint-full-query-replay', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        query_args = (a.retained_selection_membership_tables, a.selection_membership_tables_sha256,
                      a.verification_sha256, a.query_specification, a.query_specification_sha256)
        args = (a.retained_gap_checkpoint, a.gap_checkpoint_sha256, a.checkpoint_verification_sha256,
                a.retained_checkpoint_verification, query_args, a.retained_query_result, a.query_sha256)
        result = (preview(*args, confirmed=True) if a.operation == 'preview' else retain(
            *args, target=a.output, expected=a.expected_sha256, confirmed=True,
            verify_existing=a.operation == 'verify'))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private checkpoint full-query replay refused; inspect exact checkpoint, table and query bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
