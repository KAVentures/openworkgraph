"""Extend a verified private status timeline without rewriting retained history.

The new snapshot roster is explicitly ordered. An optional conservative
append-only declaration gate refuses truncated or replaced local rounds;
it does not infer a provider outcome or enforce business policy.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_delivery_advisory_intake as intake
from . import task_context_pilot_delivery_advisory_status_continuity as continuity
from . import task_context_pilot_delivery_advisory_status_timeline as timeline
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

FORMAT = 'openworkgraph.delivery-advisory-status-timeline-extension.v1'
PIN = 'advisory_status_timeline_extension_sha256'
POLICIES = ('report_all_changes', 'require_round_prefix')
require = ab.require


def _extension_rows(original, additions):
    require(isinstance(additions, list) and 1 <= len(additions) < timeline.MAX_SNAPSHOTS,
            'Explicit nonempty snapshot additions required')
    rows = timeline._entries([*original, *additions])
    require(rows[:len(original)] == original
            and len(rows) == len(original) + len(additions),
            'Retained timeline prefix differs')
    return rows


def _read_original(common, original, target):
    require(len(common) == 5 and len(original) == 4 and ab.pin(common[-1]),
            'Original workbench and exact verified timeline required')
    index, index_pin, bundle, bundle_pin = original
    receipt = timeline.verify(common, index, index_pin, bundle, bundle_pin, confirmed=True)
    raw, rows = timeline._index(index, index_pin, common[-1])
    report_raw = batch._private_bytes(Path(bundle) / timeline.FILES[0], ws.MAX_JSON)
    require(collector.sha(report_raw) == receipt['files'][timeline.FILES[0]],
            'Original timeline report bytes changed')
    report = collector.decode(report_raw)
    require(ws.json_bytes(report) == report_raw
            and report[timeline.REPORT_PIN] == receipt[timeline.REPORT_PIN]
            and report['index_bytes_sha256'] == index_pin,
            'Original timeline report digest differs')
    if target is not None:
        output.disjoint_outputs([target], [index, bundle])
        timeline._values(common, index, index_pin, target=target)
    require(timeline.verify(common, index, index_pin, bundle, bundle_pin,
                            confirmed=True) == receipt,
            'Original timeline changed during extension')
    return raw, rows, report


def _check_preservation(original, extended, count):
    """Compare exact snapshot/transition header prefixes, not just totals."""
    require(original['snapshot_count'] == count
            and extended['snapshot_count'] > count,
            'Original timeline snapshot population differs')
    for key in ('workbench_sha256', 'packet_plan_sha256', 'packet_count',
                'selected_packet_count', 'original_action_count'):
        require(original[key] == extended[key], 'Original timeline scope differs')
    require(extended['snapshots'][:count] == original['snapshots'],
            'Original verified timeline snapshot prefix differs')
    require(extended['transitions'][:count - 1] == original['transitions'],
            'Original verified timeline transition prefix differs')
    series_fields = ('portfolio_states', 'chain_states', 'suggested_local_operations',
                     'declared_human_review_counts', 'retained_round_counts',
                     'latest_declared_member_counts')
    transition_fields = ('adjacent_round_changes', 'removed_round_observation_counts',
                         'reappearing_round_observation_counts',
                         'newly_observed_round_pin_counts')
    require(len(original['packets']) == len(extended['packets']),
            'Original timeline packet population differs')
    for before, after in zip(original['packets'], extended['packets']):
        for key in ('packet_number', 'item_count', 'workbench_selected'):
            require(before[key] == after[key], 'Original packet scope differs')
        for field in series_fields:
            require(after[field][:count] == before[field],
                    'Original packet snapshot observations differ')
        for field in transition_fields:
            left, right = before[field], after[field]
            if left is None:
                require(right is None, 'Unselected packet transition observations differ')
            else:
                require(right[:count - 1] == left,
                        'Original packet transition observations differ')


def _new_transitions(original, extended, policy):
    start = original['snapshot_count'] - 1
    transitions = extended['transitions'][start:]
    counts = dict.fromkeys(continuity.ROUND_CHANGES, 0)
    for row in transitions:
        for key, amount in row['round_change_counts'].items():
            counts[key] += amount
    prefix = all(row['declared_round_prefix_preserved'] for row in transitions)
    if policy == 'require_round_prefix':
        require(prefix, 'New transition truncates or replaces a retained round declaration')
    return transitions, counts, prefix


def _packet_summary(original, extended):
    start = original['snapshot_count'] - 1
    result = []
    for before, after in zip(original['packets'], extended['packets']):
        selected = before['workbench_selected']
        changes = after['adjacent_round_changes'][start:]
        result.append({
            'packet_number': before['packet_number'],
            'workbench_selected': selected,
            'original_last_round_count': before['retained_round_counts'][-1],
            'extended_last_round_count': after['retained_round_counts'][-1],
            'new_adjacent_round_changes': changes,
            'removed_round_observations': sum(
                after['removed_round_observation_counts'][start:]) if selected else None,
            'reappearing_round_observations': sum(
                after['reappearing_round_observation_counts'][start:]) if selected else None,
            'newly_observed_round_pins': sum(
                after['newly_observed_round_pin_counts'][start:]) if selected else None,
            'new_declared_round_prefix_preserved': (
                not any(change in ('truncated', 'replaced') for change in changes)
                if selected else None),
            'original_last_portfolio_state': before['portfolio_states'][-1],
            'extended_last_portfolio_state': after['portfolio_states'][-1],
        })
    return result


def _values(common, original, additions, policy, target=None):
    require(policy in POLICIES, 'Explicit local declaration extension policy required')
    base_raw, base_rows, base_report = _read_original(common, original, target)
    rows = _extension_rows(base_rows, additions)
    if target is not None:
        output.disjoint_outputs([target], [*timeline._paths(rows), original[0], original[2]])
    # Validate that the original index and bundle cannot be reused as new artifacts.
    output.disjoint_outputs([original[0], original[2]], timeline._paths(rows))
    reports = timeline._validated(common, rows, target)
    value = {'format': timeline.INDEX, 'workbench_sha256': common[-1], 'snapshots': rows}
    raw = ws.json_bytes(value)
    require(len(raw) <= timeline.MAX_INDEX, 'Extended timeline index exceeds private byte budget')
    digest = collector.sha(raw)
    extended = timeline._projection(common, rows, reports, digest)
    _check_preservation(base_report, extended, len(base_rows))
    transitions, counts, prefix = _new_transitions(base_report, extended, policy)
    require(len(transitions) == len(additions)
            and sum(counts.values()) == len(additions) * extended['packet_count'],
            'New timeline transition population differs')
    packets = _packet_summary(base_report, extended)
    result = queue._digest({
        'format': FORMAT,
        'workbench_sha256': common[-1],
        'original_timeline_index_bytes_sha256': original[1],
        'original_timeline_bundle_sha256': original[3],
        'original_timeline_report_sha256': base_report[timeline.REPORT_PIN],
        'extended_timeline_index_bytes_sha256': digest,
        'extended_timeline_report_sha256': extended[timeline.REPORT_PIN],
        'extension_policy': policy,
        'original_snapshot_count': len(base_rows),
        'extended_snapshot_count': len(rows),
        'appended_snapshot_count': len(additions),
        'original_snapshot_prefix_preserved': True,
        'original_transition_prefix_preserved': True,
        'new_adjacent_round_change_counts': counts,
        'new_declared_round_prefix_preserved': prefix,
        'entire_declared_round_prefix_preserved': extended['adjacent_prefix_preserved'],
        'new_transitions': transitions,
        'packets': packets,
        'chronology_independently_verified': False,
        'historical_completeness_verified': False,
        'provider_delivery_verified': False,
        'semantic_advice_verified': False,
        'external_distribution_authorized': False,
        'execution_authorized': False,
        'resolved_original_action_count': 0,
        'interpretation': (
            'Explicitly retained local snapshot extension. The selected gate '
            'only concerns the new transitions in declared intake history. '
            'It is not a business policy, proof of chronology, or authorization.'),
    }, PIN)
    require(_read_original(common, original, target) == (base_raw, base_rows, base_report)
            and timeline._validated(common, rows, target) == reports,
            'Original retained timeline or added snapshots changed during extension')
    return raw, result, rows


def preview(common, original, additions, policy, *, confirmed=False):
    require(confirmed is True, 'Explicit private timeline extension required')
    return _values(common, original, additions, policy)[1]


def export(common, original, additions, policy, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent extension preview required')
    raw, result, rows = _values(common, original, additions, policy, target)
    require(result[PIN] == expected, 'Original timeline extension preview changed')
    digest = intake._save(target, raw, [original[0], original[2], *timeline._paths(rows)],
                          timeline.MAX_INDEX)
    require(digest == result['extended_timeline_index_bytes_sha256']
            and timeline._index(target, digest, common[-1])[0] == raw,
            'Extended index cannot be consumed by timeline command')
    return result


def verify(common, original, additions, policy, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent extension pin required')
    raw, result, _ = _values(common, original, additions, policy, target)
    require(result[PIN] == expected and batch._private_bytes(target, timeline.MAX_INDEX) == raw,
            'Saved extended timeline index differs from original recomputation')
    return result


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name)
        p.add_argument('--descriptor', type=Path, action='append', required=True)
        p.add_argument('--descriptor-sha256', action='append', required=True)
        for flag in ('source', 'plan', 'batch', 'workbench', 'timeline-index', 'timeline-bundle'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--append-snapshot', nargs=7, action='append', required=True,
                       help='ID and portfolio index, status index, bundle paths and pins')
        p.add_argument('--policy', choices=POLICIES, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--extension-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    common = ((a.descriptor, a.descriptor_sha256, a.source, a.source_sha256,
               a.plan, a.plan_sha256), a.batch, a.batch_sha256,
              a.workbench, a.workbench_sha256)
    original = (a.timeline_index, a.timeline_index_sha256,
                a.timeline_bundle, a.timeline_bundle_sha256)
    try:
        additions = [timeline.snapshot_entry(*entry) for entry in a.append_snapshot]
        if a.command == 'preview':
            result = preview(common, original, additions, a.policy, confirmed=True)
            print(result[PIN])
        else:
            operation = export if a.command == 'export' else verify
            result = operation(common, original, additions, a.policy, a.output,
                               a.extension_sha256, confirmed=True)
            print(result['extended_timeline_index_bytes_sha256'])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Timeline extension refused; inspect original timeline and added snapshot pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
