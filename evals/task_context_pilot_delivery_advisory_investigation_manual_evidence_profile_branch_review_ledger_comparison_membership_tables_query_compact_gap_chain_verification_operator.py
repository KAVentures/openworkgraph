"""Verify an explicit chain of successive private compact gap batches.

Every batch is independently pinned and reproduced from the accumulated
ordered packet population. The next batch must consume precisely the
preceding remaining roster, not just another internally consistent roster
from the same full query. Request ordinals are local to each roster.
No full query, table package, original source, or provider is opened.
This proves structural continuity only, not source truth or authorization.
"""
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_batch_verification_operator as single
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_batch_operator as batch
from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_requests_operator as gap

coverage = single.coverage
compact = single.compact
matrix = single.matrix
verifier = single.verifier
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest
FORMAT = batch.PREFIX + '-chain-verification.v1'
PIN = 'branch_analysis_review_selection_membership_tables_query_compact_gap_chain_sha256'
MAX_STAGES = coverage.MAX_PACKETS - 2
MAX_INPUT_BYTES = MAX_STAGES * batch.MAX_BYTES + coverage.MAX_PACKETS * compact.MAX_BYTES
MAX_RECEIPT_BYTES = 512 * 1024
FALSE_FIELDS = tuple(dict.fromkeys((*single.FALSE_FIELDS,
    'chronology_independently_verified',
    'receipt_signer_identity_verified',
    'remaining_gap_roster_is_automatic_execution_instruction',
    'distinct_request_ordinals_across_stages_inferred',
    'source_truth_verified',
    'all_original_measurements_available_inferred_from_target_completion',
)))


def _check_roster_shape(stages, prior, maximum):
    matrix.integer(maximum, 1, MAX_INPUT_BYTES)
    require(isinstance(prior, (list, tuple))
            and 2 <= len(prior) < coverage.MAX_PACKETS,
            'Explicit original ordered compact packet population required')
    require(isinstance(stages, (list, tuple))
            and 1 <= len(stages) <= coverage.MAX_PACKETS-len(prior),
            'Explicit bounded ordered batch stages required')
    pins = []
    for item in stages:
        require(isinstance(item, (list, tuple)) and len(item) == 2
                and matrix.pin(item[1]), 'Independently pinned batch stage required')
        pins.append(item[1])
    require(len(set(pins)) == len(pins), 'Duplicate batch receipt identity refused')


def _target(plan):
    return {key: plan[key] for key in (
        'target_mode', 'target_population_ids', 'target_query_ordinals',
        'target_measurement_scope_count', 'max_populations_per_request',
        'maximum_request_count', 'maximum_compact_packet_bytes')}


def _scope_rows(cells):
    return [{'population_id': population, 'query_ordinals': list(ordinals)}
            for population, ordinals in sorted(cells)]


def _initial_budget(prior, maximum):
    total = sum(len(canonical(packet)) for packet, _ in prior)
    require(total <= maximum, 'Original packets exceed chain input byte budget')
    return total


def project(stages, prior, maximum):
    """Pure verification of explicitly ordered (files, pin) batch stages.

    Inputs include exact package bytes and independently recorded pins.
    Neither an implicit stage nor a replacement packet may be introduced.
    The receipt retains scopes and counts, never original source text.
    """
    _check_roster_shape(stages, prior, maximum)
    accumulated = list(prior)
    total_bytes = _initial_budget(prior, maximum)
    initial = coverage.project(accumulated)
    previous = initial
    remaining_pin = None
    original_plan = None
    original_missing = None
    remaining_missing = None
    target = None
    all_fulfilled = set()
    rows = []
    for index, (files, expected) in enumerate(stages, 1):
        require(type(files) is dict and all(type(raw) is bytes for raw in files.values()),
                'Exact retained stage bytes required')
        size = sum(map(len, files.values()))
        total_bytes += size
        require(total_bytes <= maximum, 'Chain input exceeds exact aggregate byte budget')
        # Reproduce all derivable data independently before consuming any
        # new packet or accepting any lineage or measurement assertion.
        checked = single.verify_files(files, expected, accumulated)
        receipt = single._receipt(files[batch.RECEIPT], expected)
        remaining = verifier._json(files[batch.REMAINING], gap.MAX_BYTES)
        before, plan = single._original_plan(receipt, accumulated, remaining)
        require(before[coverage.PIN] == previous[coverage.PIN],
                'Stage does not consume exact previous coverage')
        if remaining_pin is not None:
            require(plan[gap.PIN] == remaining_pin,
                    'Stage must consume exact preceding remaining gap roster')
            require(canonical(_target(plan)) == canonical(target),
                    'Chain must preserve original target and budget controls')
        else:
            original_plan = plan[gap.PIN]
            target = _target(plan)
            original_missing = batch._missing_cells(plan)
            remaining_missing = set(original_missing)
        missing_before = batch._missing_cells(plan)
        require(missing_before == remaining_missing,
                'Stage missing scopes differ from preceding remaining scopes')
        selected = batch._selected(plan, accumulated, receipt['selected_original_request_ordinals'])
        fulfilled = batch._request_cells(selected)
        require(bool(fulfilled) and fulfilled <= missing_before
                and not (fulfilled & all_fulfilled),
                'Every stage must fulfill distinct previously missing exact scopes')
        new_missing = batch._missing_cells(remaining)
        require(new_missing == missing_before-fulfilled,
                'Stage must conserve exact target scope population')
        packets = single._new_packets(files, receipt)
        previous_packet_count = len(accumulated)
        accumulated.extend((packet, packet[compact.PIN]) for packet in packets)
        after = coverage.project(accumulated)
        require(after[coverage.PIN] == checked['updated_compact_coverage_sha256']
                and [pin for _, pin in accumulated] == checked['updated_compact_packet_sha256s'],
                'Stage does not reproduce exact ordered cumulative packet population')
        remaining_pin = remaining[gap.PIN]
        remaining_missing = new_missing
        all_fulfilled.update(fulfilled)
        rows.append({
            'stage_ordinal': index,
            'batch_sha256': expected,
            'standalone_verification_sha256': checked[single.PIN],
            'input_gap_requests_sha256': plan[gap.PIN],
            'output_gap_requests_sha256': remaining_pin,
            'input_coverage_sha256': before[coverage.PIN],
            'output_coverage_sha256': after[coverage.PIN],
            'selected_stage_request_ordinals': receipt['selected_original_request_ordinals'],
            'previous_packet_count': previous_packet_count,
            'new_packet_count': len(packets),
            'updated_packet_count': len(accumulated),
            'new_packet_sha256s': [packet[compact.PIN] for packet in packets],
            'previous_target_missing_scope_count': len(missing_before),
            'newly_fulfilled_scope_count': len(fulfilled),
            'remaining_target_missing_scope_count': len(new_missing),
            'fulfilled_scopes': _scope_rows(fulfilled),
            'package_file_count': len(files),
            'package_byte_count': size,
        })
        previous = after
    require(all_fulfilled.isdisjoint(remaining_missing)
            and all_fulfilled | remaining_missing == original_missing,
            'Initial missing scope population must partition exactly')
    result = {
        'format': FORMAT,
        'stage_count': len(rows),
        'stages': rows,
        'full_query_sha256': initial['branch_analysis_review_selection_membership_tables_query_sha256'],
        'initial_gap_requests_sha256': original_plan,
        'final_gap_requests_sha256': remaining_pin,
        'initial_coverage_sha256': initial[coverage.PIN],
        'final_coverage_sha256': previous[coverage.PIN],
        'initial_packet_sha256s': [pin for _, pin in prior],
        'final_packet_sha256s': [pin for _, pin in accumulated],
        'initial_packet_count': len(prior),
        'new_packet_count': len(accumulated)-len(prior),
        'final_packet_count': len(accumulated),
        'remaining_packet_capacity': coverage.MAX_PACKETS-len(accumulated),
        'target': target,
        'initial_target_missing_scope_count': len(original_missing),
        'newly_fulfilled_target_scope_count': len(all_fulfilled),
        'remaining_target_missing_scope_count': len(remaining_missing),
        'remaining_target_scopes': _scope_rows(remaining_missing),
        'explicit_target_fully_supplied': not remaining_missing,
        'packet_capacity_exhausted_with_target_gaps': (
            len(accumulated) == coverage.MAX_PACKETS and bool(remaining_missing)),
        'coverage_measurement_delta': batch._coverage_delta(initial, previous),
        'aggregate_input_byte_count': total_bytes,
        'maximum_input_bytes': maximum,
        'all_stages_independently_structurally_verified': True,
        'each_stage_consumes_exact_preceding_remaining_roster': True,
        'original_target_scope_partition_reconciled': True,
        'original_full_query_replay_assertions_not_independently_reproduced': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_RECEIPT_BYTES,
            'Private chain verification receipt exceeds byte budget')
    return result


def _load_stage(root, expected, remaining_budget):
    raw = single.storage._private_bytes(root/batch.RECEIPT,
                                        min(batch.MAX_RECEIPT_BYTES, remaining_budget))
    receipt = single._receipt(raw, expected)
    limits = single._limits(receipt)
    single.clientop.ws.exact_names(root, tuple(limits))
    files = {batch.RECEIPT: raw}
    total = len(raw)
    for name, limit in limits.items():
        if name == batch.RECEIPT:
            continue
        allowance = min(limit, remaining_budget-total,
                        receipt['maximum_package_bytes']-total)
        require(allowance > 0, 'Stage exceeds remaining chain or package byte budget')
        files[name] = single.storage._private_bytes(root/name, allowance)
        total += len(files[name])
    single._manifest(files, receipt)
    return files, limits, total


def preview(stage_bindings, prior_bindings, maximum, *, confirmed=False, extras=()):
    require(confirmed is True, 'Explicit local private chain verification required')
    _check_roster_shape(stage_bindings, prior_bindings, maximum)
    roots = [(single.clientop._root(Path(path), verify=True), pin)
             for path, pin in stage_bindings]
    prior_paths = []
    for item in prior_bindings:
        require(isinstance(item, (list, tuple)) and len(item) == 2 and matrix.pin(item[1]),
                'Exact original packet path and independent pin required')
        prior_paths.append((single.review._path(item[0]), item[1]))
    single.operator._separate([*[path for path, _ in roots],
                               *[path for path, _ in prior_paths],
                               *map(single.review._path, extras)])
    prior = []
    total = 0
    for path, pin in prior_paths:
        # The existing compact reader checks canonical bytes, custody,
        # exact internal pin and structure before returning the packet.
        require(maximum-total > 0, 'Original packets exceed chain input budget')
        raw = single.storage._private_bytes(path, min(compact.MAX_BYTES, maximum-total))
        packet = verifier._json(raw, compact.MAX_BYTES)
        single.verify.project(packet, pin)
        require(canonical(packet) == raw, 'Exact canonical prior packet bytes required')
        prior.append((packet, pin))
        total += len(raw)
    stages = []
    reread = []
    for root, pin in roots:
        require(maximum-total > 0, 'No remaining chain input byte capacity')
        files, limits, size = _load_stage(root, pin, maximum-total)
        stages.append((files, pin))
        reread.append((root, files, limits))
        total += size
    result = project(stages, prior, maximum)
    require(result['aggregate_input_byte_count'] == total,
            'Exact chain input byte accounting differs')
    for root, files, limits in reread:
        single.clientop.ws.exact_names(root, tuple(limits))
        for name, raw in files.items():
            single.reviewop._repeat(root/name, raw, limits[name])
        single.clientop.ws.exact_names(root, tuple(limits))
    for (path, _), (packet, _) in zip(prior_paths, prior):
        single.reviewop._repeat(path, canonical(packet), compact.MAX_BYTES)
    return result


def retain(stage_bindings, prior_bindings, maximum, *, target, expected,
           confirmed=False, verify_existing=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit retention and independently recorded preview digest required')
    target = single.review._path(target)
    result = preview(stage_bindings, prior_bindings, maximum, confirmed=True, extras=[target])
    require(result[PIN] == expected, 'Original exact chain verification preview changed')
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
        p.add_argument('--batch', nargs=2, action='append', required=True, metavar=('PATH', 'SHA256'))
        p.add_argument('--packet', nargs=2, action='append', required=True, metavar=('PATH', 'SHA256'))
        p.add_argument('--max-chain-input-bytes', type=int, required=True)
        p.add_argument('--confirm-local-gap-chain-verification', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.batch, a.packet, a.max_chain_input_bytes)
        result = (preview(*args, confirmed=True) if a.operation == 'preview' else retain(
            *args, target=a.output, expected=a.expected_sha256, confirmed=True,
            verify_existing=a.operation == 'verify'))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private gap chain refused; inspect exact stage order, pins, scope and budgets.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
