"""Compare explicitly retained alternatives for one exact compact gap target.

The inputs are complete independently pinned batch chains sharing the same
original ordered compact packets and initial gap roster. A shared scope,
packet digest, or retained stage is not proof of reviewer agreement, source
truth, equivalent evidence, chronology, or authorization. The comparison
never joins separate branches into a new executable packet population.
"""
from collections import defaultdict
from itertools import combinations
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_manual_evidence_profile_branch_review_ledger_comparison_membership_tables_query_compact_gap_chain_verification_operator as chain
from . import task_context_pilot_replay as replay

single = chain.single
batch = chain.batch
gap = chain.gap
coverage = chain.coverage
compact = chain.compact
matrix = chain.matrix
canonical = chain.canonical
digest = chain.digest
require = chain.require

FORMAT = batch.PREFIX + '-chain-comparison.v1'
PIN = 'branch_analysis_review_selection_membership_tables_query_compact_gap_chain_comparison_sha256'
MAX_BRANCHES = 6
MAX_INPUT_BYTES = 64 * 1024 * 1024
MAX_RECEIPT_BYTES = 1024 * 1024
FALSE_FIELDS = tuple(dict.fromkeys((*chain.FALSE_FIELDS,
    'branches_merged_or_executed',
    'shared_scope_implies_equal_measurement_values',
    'equal_packet_counts_imply_equal_packet_identity',
    'shared_receipt_implies_independent_review',
    'unobserved_joint_measurement_inferred_across_branches',
    'branch_preference_inferred',
    'branch_chronology_inferred',
)))


def _branch_sequences(branches, prior, maximum):
    matrix.integer(maximum, 1, MAX_INPUT_BYTES)
    require(isinstance(branches, (list, tuple))
            and 2 <= len(branches) <= MAX_BRANCHES,
            'Explicit bounded population of alternative chains required')
    sequences = []
    for stages in branches:
        chain._check_roster_shape(stages, prior, chain.MAX_INPUT_BYTES)
        sequences.append(tuple(expected for _, expected in stages))
    require(len(set(sequences)) == len(sequences),
            'Duplicate exact stage sequence is not an alternative branch')
    return sequences


def _prefix(sequences):
    require(bool(sequences), 'At least one sequence required')
    result = []
    for values in zip(*sequences):
        if len(set(values)) != 1:
            break
        result.append(values[0])
    return result


def _scope_set(rows):
    items = [(row['population_id'], tuple(row['query_ordinals'])) for row in rows]
    require(len(items) == len(set(items)), 'Exact distinct measurement scopes required')
    return set(items)


def _partition(left, right):
    return {
        'left_count': len(left), 'right_count': len(right),
        'shared_count': len(left & right), 'left_only_count': len(left-right),
        'right_only_count': len(right-left), 'union_count': len(left | right),
    }


def _membership(populations, universe):
    """Count and enumerate exact membership, including the empty subset."""
    require(bool(populations) and all(items <= universe for items in populations),
            'Membership populations must be subsets of their original universe')
    groups = defaultdict(set)
    for identity in universe:
        ordinals = tuple(i for i, items in enumerate(populations, 1) if identity in items)
        groups[ordinals].add(identity)
    require(sum(map(len, groups.values())) == len(universe),
            'Membership must conserve exact universe denominator')
    for index, items in enumerate(populations, 1):
        projected = set().union(*(group for members, group in groups.items() if index in members))
        require(projected == items, 'Membership must reproduce each branch population')
    return groups


def _membership_counts(groups):
    return [{'branch_ordinals': list(members), 'count': len(items)}
            for members, items in sorted(groups.items())]


def _stage_catalog(branches, prior, maximum):
    """Bound the physical input set and reject conflicting copies of a pin.

    The same explicitly supplied retained stage may occur in multiple
    branches; it is counted once in distinct input bytes. Membership
    counts retain every occurrence. Receipt pins never substitute for
    checking exact bytes or replaying a stage in each branch's context.
    """
    distinct = {}
    memberships = defaultdict(list)
    initial_bytes = chain._initial_budget(prior, maximum)
    physical = initial_bytes
    logical = 0
    for branch_ordinal, stages in enumerate(branches, 1):
        logical += initial_bytes
        for stage_ordinal, (files, pin) in enumerate(stages, 1):
            require(type(files) is dict and batch.RECEIPT in files
                    and all(type(raw) is bytes for raw in files.values()),
                    'Exact retained batch file bytes required')
            size = sum(map(len, files.values()))
            logical += size
            if pin in distinct:
                require(files == distinct[pin],
                        'Shared retained batch pin must bind identical file bytes')
            else:
                physical += size
                require(physical <= maximum, 'Distinct input bytes exceed comparison budget')
                distinct[pin] = files
            memberships[pin].append({'branch_ordinal': branch_ordinal,
                                     'stage_ordinal': stage_ordinal})
    return distinct, memberships, initial_bytes, physical, logical


def _branch_report(stages, prior, expected_sequence):
    report = chain.project(stages, prior, chain.MAX_INPUT_BYTES)
    require([row['batch_sha256'] for row in report['stages']] == list(expected_sequence),
            'Verified chain stage order differs')
    fulfilled = _scope_set([row for stage in report['stages'] for row in stage['fulfilled_scopes']])
    remaining = _scope_set(report['remaining_target_scopes'])
    require(fulfilled.isdisjoint(remaining)
            and len(fulfilled) == report['newly_fulfilled_target_scope_count']
            and len(remaining) == report['remaining_target_missing_scope_count']
            and len(fulfilled | remaining) == report['initial_target_missing_scope_count'],
            'Exact verified fulfilled and remaining scope partition required')
    return report, fulfilled, remaining


def _branch_row(index, report):
    return {
        'branch_ordinal': index,
        'chain_verification_sha256': report[chain.PIN],
        'stage_sha256s': [row['batch_sha256'] for row in report['stages']],
        'stage_count': report['stage_count'],
        'final_gap_requests_sha256': report['final_gap_requests_sha256'],
        'final_coverage_sha256': report['final_coverage_sha256'],
        'final_packet_sha256s': report['final_packet_sha256s'],
        'new_packet_count': report['new_packet_count'],
        'remaining_packet_capacity': report['remaining_packet_capacity'],
        'newly_fulfilled_target_scope_count': report['newly_fulfilled_target_scope_count'],
        'remaining_target_missing_scope_count': report['remaining_target_missing_scope_count'],
        'explicit_target_fully_supplied': report['explicit_target_fully_supplied'],
        'packet_capacity_exhausted_with_target_gaps': report['packet_capacity_exhausted_with_target_gaps'],
        'coverage_measurement_delta': report['coverage_measurement_delta'],
        'branch_input_byte_count': report['aggregate_input_byte_count'],
    }


def _pair(left, right, reports, sequences, fulfilled, remaining, packets, universe):
    l, r = left-1, right-1
    common = _prefix((sequences[l], sequences[r]))
    first, second = reports[l], reports[r]
    require(fulfilled[l] | remaining[l] == universe
            and fulfilled[r] | remaining[r] == universe,
            'Pair scope population differs from original gap target')
    overlap = _partition(fulfilled[l], fulfilled[r])
    require(overlap['union_count'] + len(remaining[l] & remaining[r]) == len(universe),
            'Pair scope partitions must conserve original denominator')
    return {
        'left_branch_ordinal': left, 'right_branch_ordinal': right,
        'common_stage_prefix_sha256s': common,
        'common_stage_prefix_count': len(common),
        'left_is_exact_stage_prefix_of_right': len(common) == len(sequences[l]),
        'right_is_exact_stage_prefix_of_left': len(common) == len(sequences[r]),
        'exact_shared_stage_identity_count': len(set(sequences[l]) & set(sequences[r])),
        'fulfilled_scope_partition': overlap,
        'remaining_scope_partition': _partition(remaining[l], remaining[r]),
        'new_packet_identity_partition': _partition(packets[l], packets[r]),
        'same_fulfilled_scope_set': fulfilled[l] == fulfilled[r],
        'same_final_packet_identity_set': packets[l] == packets[r],
        'same_final_ordered_packet_population': (
            first['final_packet_sha256s'] == second['final_packet_sha256s']),
        'same_final_coverage_digest': first['final_coverage_sha256'] == second['final_coverage_sha256'],
        'same_final_remaining_roster_digest': (
            first['final_gap_requests_sha256'] == second['final_gap_requests_sha256']),
    }


def _population_rows(universe, fulfilled):
    by_population = defaultdict(set)
    for identity, ordinals in universe:
        by_population[identity].add((identity, ordinals))
    result = []
    for identity, scopes in sorted(by_population.items()):
        groups = _membership([items & scopes for items in fulfilled], scopes)
        result.append({
            'population_id': identity,
            'initial_missing_scope_count': len(scopes),
            'fulfilled_in_no_branch_count': len(groups.get((), ())),
            'fulfilled_in_every_branch_count': len(groups.get(tuple(range(1, len(fulfilled)+1)), ())),
            'branch_membership_counts': _membership_counts(groups),
        })
    return result


def project(branches, prior, maximum):
    """Verify every branch independently; then compare structural metadata."""
    sequences = _branch_sequences(branches, prior, maximum)
    distinct, stage_membership, initial_bytes, physical, logical = _stage_catalog(branches, prior, maximum)
    reports, fulfilled, remaining = [], [], []
    target = initial_gap = initial_coverage = full_query = universe = None
    for stages, sequence in zip(branches, sequences):
        report, yes, no = _branch_report(stages, prior, sequence)
        if not reports:
            target = report['target']
            initial_gap = report['initial_gap_requests_sha256']
            initial_coverage = report['initial_coverage_sha256']
            full_query = report['full_query_sha256']
            universe = yes | no
        else:
            require(report['initial_gap_requests_sha256'] == initial_gap
                    and report['initial_coverage_sha256'] == initial_coverage
                    and report['full_query_sha256'] == full_query
                    and canonical(report['target']) == canonical(target)
                    and yes | no == universe,
                    'Alternative must share the exact original gap target and initial packet population')
        reports.append(report)
        fulfilled.append(yes)
        remaining.append(no)
    original_pins = [pin for _, pin in prior]
    new_packets = []
    for report in reports:
        pins = report['final_packet_sha256s']
        require(pins[:len(original_pins)] == original_pins
                and len(pins) == len(set(pins)), 'Exact original packet prefix required')
        new_packets.append(set(pins[len(original_pins):]))
    groups = _membership(fulfilled, universe)
    all_branches = tuple(range(1, len(branches)+1))
    packet_universe = set().union(*new_packets)
    packet_groups = _membership(new_packets, packet_universe)
    common = _prefix(sequences)
    population_rows = _population_rows(universe, fulfilled)
    require(sum(row['initial_missing_scope_count'] for row in population_rows) == len(universe),
            'Population summaries must reconcile original missing scopes')
    pair_rows = [_pair(a, b, reports, sequences, fulfilled, remaining, new_packets, universe)
                 for a, b in combinations(all_branches, 2)]
    result = {
        'format': FORMAT,
        'branch_count': len(branches),
        'branches': [_branch_row(i, report) for i, report in enumerate(reports, 1)],
        'initial_gap_requests_sha256': initial_gap,
        'initial_coverage_sha256': initial_coverage,
        'full_query_sha256': full_query,
        'initial_packet_sha256s': original_pins,
        'initial_packet_count': len(original_pins),
        'target': target,
        'common_stage_prefix_sha256s': common,
        'common_stage_prefix_count': len(common),
        'distinct_stage_count': len(distinct),
        'stage_membership_count': sum(map(len, stage_membership.values())),
        'stages': [{'batch_sha256': pin, 'occurrences': stage_membership[pin],
                    'package_byte_count': sum(map(len, distinct[pin].values()))}
                   for pin in sorted(distinct)],
        'initial_missing_scope_count': len(universe),
        'fulfilled_in_at_least_one_branch_count': len(universe)-len(groups.get((), ())),
        'fulfilled_in_no_branch_count': len(groups.get((), ())),
        'fulfilled_in_every_branch_count': len(groups.get(all_branches, ())),
        'fulfilled_in_some_but_not_all_branches_count': sum(
            len(items) for members, items in groups.items() if members and members != all_branches),
        'scope_membership_counts': _membership_counts(groups),
        'scope_memberships': [
            {**row, 'fulfilled_in_branch_ordinals': list(members)}
            for members, items in sorted(groups.items()) for row in chain._scope_rows(items)],
        'population_rows': population_rows,
        'distinct_new_packet_identity_count': len(packet_universe),
        'new_packet_identity_membership_count': sum(map(len, new_packets)),
        'new_packet_identity_membership_counts': _membership_counts(packet_groups),
        'new_packet_identities': [
            {'compact_packet_sha256': pin, 'branch_ordinals': list(members)}
            for members, items in sorted(packet_groups.items()) for pin in sorted(items)],
        'pair_count': len(pair_rows), 'pairs': pair_rows,
        'initial_packet_bytes': initial_bytes,
        'distinct_input_byte_count': physical,
        'logical_branch_input_byte_count': logical,
        'repeated_input_byte_membership_count': logical-physical,
        'maximum_distinct_input_bytes': maximum,
        'all_chains_independently_structurally_verified': True,
        'exact_common_initial_gap_roster_verified': True,
        'scope_membership_and_pair_partitions_reconciled': True,
        'branch_order_is_explicit_input_order': True,
        'original_full_query_replay_assertions_not_independently_reproduced': True,
        'authoritative_original_source_replay_still_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    result[PIN] = digest(result)
    require(len(canonical(result)) <= MAX_RECEIPT_BYTES,
            'Private comparison receipt exceeds byte budget')
    return result


def _bindings(branches, prior_bindings, maximum, extras):
    _branch_sequences(branches, prior_bindings, maximum)
    roots = {}
    root_pins = {}
    for stages in branches:
        for path, pin in stages:
            root = single.clientop._root(Path(path), verify=True)
            require(pin not in roots or roots[pin] == root,
                    'Repeated stage digest must use the same explicit directory binding')
            require(root not in root_pins or root_pins[root] == pin,
                    'A retained stage directory cannot bind different receipt pins')
            roots[pin] = root
            root_pins[root] = pin
    paths = []
    for item in prior_bindings:
        require(isinstance(item, (list, tuple)) and len(item) == 2 and matrix.pin(item[1]),
                'Exact original packet path and independent pin required')
        paths.append((single.review._path(item[0]), item[1]))
    single.operator._separate([*roots.values(), *[path for path, _ in paths],
                               *map(single.review._path, extras)])
    return roots, paths


@replay.unchanged_sources
def _material(branches, prior_bindings, maximum, *, confirmed=False, extras=()):
    """Return independently replayed comparison, exact loaded inputs and custody recheck."""
    require(confirmed is True, 'Explicit local private chain comparison required')
    roots, paths = _bindings(branches, prior_bindings, maximum, extras)
    prior = []
    total = 0
    for path, pin in paths:
        require(maximum-total > 0, 'No remaining original packet byte capacity')
        raw = single.storage._private_bytes(path, min(compact.MAX_BYTES, maximum-total))
        packet = single.verifier._json(raw, compact.MAX_BYTES)
        single.verify.project(packet, pin)
        require(canonical(packet) == raw, 'Exact canonical prior packet bytes required')
        prior.append((packet, pin))
        total += len(raw)
    loaded = {}
    for pin, root in roots.items():
        require(maximum-total > 0, 'No remaining distinct stage byte capacity')
        files, limits, size = chain._load_stage(root, pin, maximum-total)
        loaded[pin] = (files, limits)
        total += size
    bound_branches = [[(loaded[pin][0], pin) for _, pin in stages] for stages in branches]
    result = project(bound_branches, prior, maximum)
    require(result['distinct_input_byte_count'] == total,
            'Exact distinct physical input byte accounting differs')

    def recheck():
        for pin, root in roots.items():
            files, limits = loaded[pin]
            single.clientop.ws.exact_names(root, tuple(limits))
            for name, raw in files.items():
                single.reviewop._repeat(root/name, raw, limits[name])
            single.clientop.ws.exact_names(root, tuple(limits))
        for (path, _), (packet, _) in zip(paths, prior):
            single.reviewop._repeat(path, canonical(packet), compact.MAX_BYTES)

    recheck()
    return result, bound_branches, prior, recheck


def preview(branches, prior_bindings, maximum, *, confirmed=False, extras=()):
    return _material(branches, prior_bindings, maximum, confirmed=confirmed, extras=extras)[0]


def retain(branches, prior_bindings, maximum, *, target, expected,
           confirmed=False, verify_existing=False):
    require(confirmed is True and matrix.pin(expected),
            'Explicit private retention and independently recorded preview digest required')
    target = single.review._path(target)
    result = preview(branches, prior_bindings, maximum, confirmed=True, extras=[target])
    require(result[PIN] == expected, 'Original exact chain comparison preview changed')
    raw = canonical(result)
    if not verify_existing:
        single.operator._save(target, raw, MAX_RECEIPT_BYTES)
    single.reviewop._repeat(target, raw, MAX_RECEIPT_BYTES)
    return result


def _cli_branches(entries):
    """Repeated (branch ordinal, directory, pin) in explicit branch order."""
    result = []
    for raw, path, pin in entries:
        require(raw in tuple(str(i) for i in range(1, MAX_BRANCHES+1)),
                'Explicit canonical branch ordinal required')
        index = int(raw)
        require(index <= len(result)+1 and index >= len(result),
                'Branches must be contiguous and in explicit ascending order')
        if index == len(result)+1:
            result.append([])
        result[index-1].append((path, pin))
    return result


def main(argv=None):
    parser = single.profile._Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True, parser_class=single.profile._Parser)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--branch-batch', nargs=3, action='append', required=True,
                       metavar=('BRANCH', 'PATH', 'SHA256'))
        p.add_argument('--packet', nargs=2, action='append', required=True, metavar=('PATH', 'SHA256'))
        p.add_argument('--max-comparison-input-bytes', type=int, required=True)
        p.add_argument('--confirm-local-gap-chain-comparison', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (_cli_branches(a.branch_batch), a.packet, a.max_comparison_input_bytes)
        result = (preview(*args, confirmed=True) if a.operation == 'preview' else retain(
            *args, target=a.output, expected=a.expected_sha256, confirmed=True,
            verify_existing=a.operation == 'verify'))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private gap chain comparison refused; inspect exact branches, pins, scope and budgets.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
