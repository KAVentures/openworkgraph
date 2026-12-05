"""Compare two independently verified private advisory workbench snapshots.

The caller supplies chronology, not an inferred timestamp or proof of historical
completeness. No review, delivery or execution authority is inferred.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_delivery_advisory_workbench_status as status
from . import task_context_pilot_workspace as ws

FORMAT = 'openworkgraph.delivery-advisory-status-continuity.v1'
PIN = 'advisory_status_continuity_sha256'
MEMBER_STATES = ('returned', 'not_received', 'declared_failed')
ROUND_CHANGES = ('unchanged', 'appended', 'truncated', 'replaced', 'not_selected')


def _delta_counts(before, after):
    """Missing observations are not zero observations."""
    if before is None or after is None:
        return None
    ab.require(set(before) == set(after), 'Status categories differ')
    return {key: after[key] - before[key] for key in before}


def _round_change(before, after, selected):
    if not selected:
        return 'not_selected'
    if before == after:
        return 'unchanged'
    if len(after) > len(before) and after[:len(before)] == before:
        return 'appended'
    if len(after) < len(before) and before[:len(after)] == after:
        return 'truncated'
    return 'replaced'


def _round_pins(rows):
    return [row['intake_bundle_sha256'] for row in rows]


def _prefix_length(before, after):
    for index, (left, right) in enumerate(zip(before, after)):
        if left != right:
            return index
    return min(len(before), len(after))


def _project(before, after, before_pin, after_pin):
    """Project only reports produced by verified status operations."""
    for field in ('format', 'workbench_sha256', 'packet_plan_sha256',
                  'original_action_count', 'packet_count', 'selected_packet_count',
                  'outside_plan_action_count'):
        ab.require(before[field] == after[field], 'Status snapshots have different original scope')
    ab.require(before['format'] == status.FORMAT, 'Unexpected status report format')
    old_rows, new_rows = before['packets'], after['packets']
    ab.require(len(old_rows) == len(new_rows) == before['packet_count'],
               'Status packet population differs')
    counts = dict.fromkeys(ROUND_CHANGES, 0)
    rows = []
    for old, new in zip(old_rows, new_rows):
        for field in ('packet_number', 'item_count', 'workbench_selected', 'prompt_bytes'):
            ab.require(old[field] == new[field], 'Status packet scope differs')
        selected = old['workbench_selected']
        old_rounds, new_rounds = old['retained_rounds'], new['retained_rounds']
        change = _round_change(old_rounds, new_rounds, selected)
        prefix = _prefix_length(old_rounds, new_rounds)
        old_pins, new_pins = _round_pins(old_rounds), _round_pins(new_rounds)
        counts[change] += 1
        rows.append({
            'packet_number': old['packet_number'],
            'item_count': old['item_count'],
            'workbench_selected': selected,
            'round_change': change,
            'common_retained_round_prefix_count': prefix if selected else None,
            'before_retained_round_count': old['retained_intake_round_count'],
            'after_retained_round_count': new['retained_intake_round_count'],
            'before_only_round_pins': [pin for pin in old_pins if pin not in new_pins],
            'after_only_round_pins': [pin for pin in new_pins if pin not in old_pins],
            'before_portfolio_state': old['portfolio_state'],
            'after_portfolio_state': new['portfolio_state'],
            'before_chain_state': old['chain_state'],
            'after_chain_state': new['chain_state'],
            'declared_human_review_count_delta': (
                new['declared_human_review_count'] - old['declared_human_review_count']),
            'before_latest_member_counts': old['latest_declared_member_state_counts'],
            'after_latest_member_counts': new['latest_declared_member_state_counts'],
            'latest_member_count_delta': _delta_counts(
                old['latest_declared_member_state_counts'],
                new['latest_declared_member_state_counts']),
            'before_suggested_local_operation': old['suggested_local_operation'],
            'after_suggested_local_operation': new['suggested_local_operation'],
        })
    return queue._digest({
        'format': FORMAT,
        'workbench_sha256': before['workbench_sha256'],
        'packet_plan_sha256': before['packet_plan_sha256'],
        'before_status_bundle_sha256': before_pin,
        'after_status_bundle_sha256': after_pin,
        'before_status_report_sha256': before[status.REPORT_PIN],
        'after_status_report_sha256': after[status.REPORT_PIN],
        'packet_count': len(rows),
        'round_change_counts': counts,
        'retained_round_observation_delta': (
            after['retained_intake_round_observation_count']
            - before['retained_intake_round_observation_count']),
        'action_state_count_delta': _delta_counts(
            before['action_state_counts'], after['action_state_counts']),
        'suggested_operation_count_delta': _delta_counts(
            before['suggested_local_operation_counts'],
            after['suggested_local_operation_counts']),
        'portfolio_state_changed_packet_count': sum(
            row['before_portfolio_state'] != row['after_portfolio_state'] for row in rows),
        'chain_state_changed_packet_count': sum(
            row['before_chain_state'] != row['after_chain_state'] for row in rows),
        'declared_round_prefix_preserved': not (counts['truncated'] or counts['replaced']),
        'packets': rows,
        'chronology_independently_verified': False,
        'historical_completeness_verified': False,
        'provider_delivery_verified': False,
        'semantic_advice_verified': False,
        'external_distribution_authorized': False,
        'execution_authorized': False,
        'resolved_original_action_count': 0,
        'interpretation': (
            'Comparison of two caller-ordered retained local snapshots. '
            'Append-only declarations do not establish completeness. A removed '
            'or replaced declaration does not establish misconduct or provider failure. '
            'A changed portfolio state does not establish resolution or permission.'),
    }, PIN)


def _read(common, snapshot):
    portfolio, portfolio_pin, index, index_pin, bundle, bundle_pin = snapshot
    args = (*common, portfolio, portfolio_pin, index, index_pin)
    receipt = status.verify(*args, bundle, bundle_pin, confirmed=True)
    raw = batch._private_bytes(Path(bundle) / status.FILES[0], ws.MAX_JSON)
    ab.require(collector.sha(raw) == receipt['files'][status.FILES[0]],
               'Verified report bytes changed during comparison')
    report = collector.decode(raw)
    ab.require(ws.json_bytes(report) == raw
               and report[status.REPORT_PIN] == receipt[status.REPORT_PIN],
               'Verified report digest differs')
    ab.require(status.verify(*args, bundle, bundle_pin, confirmed=True) == receipt,
               'Status bundle changed during comparison')
    return report


def compare(common, before, after, *, confirmed=False):
    """Recompute both snapshots from original evidence; return private data only.

    Common is the status command's shared plan/batch/workbench tuple.
    Each snapshot is (portfolio path, pin, status index path, pin, bundle, pin).
    No files are created or modified by this operation.
    """
    ab.require(confirmed is True, 'Explicit private status comparison required')
    left, right = _read(common, before), _read(common, after)
    result = _project(left, right, before[-1], after[-1])
    ab.require(_read(common, before) == left and _read(common, after) == right,
               'Original status snapshots changed during comparison')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--descriptor', type=Path, action='append', required=True)
    parser.add_argument('--descriptor-sha256', action='append', required=True)
    for name in ('source', 'plan', 'batch', 'workbench'):
        parser.add_argument('--' + name, type=Path, required=True)
        parser.add_argument('--' + name + '-sha256', required=True)
    for side in ('before', 'after'):
        for name in ('portfolio-index', 'status-index', 'bundle'):
            parser.add_argument('--' + side + '-' + name, type=Path, required=True)
            parser.add_argument('--' + side + '-' + name + '-sha256', required=True)
    parser.add_argument('--confirm-local', action='store_true', required=True)
    parser.add_argument('--show-private-json', action='store_true',
                        help='Print categorical private report instead of only its digest')
    args = parser.parse_args(argv)
    common = ((args.descriptor, args.descriptor_sha256, args.source, args.source_sha256,
               args.plan, args.plan_sha256), args.batch, args.batch_sha256,
              args.workbench, args.workbench_sha256)

    def snapshot(side):
        return tuple(getattr(args, side + '_' + name) for name in (
            'portfolio_index', 'portfolio_index_sha256', 'status_index',
            'status_index_sha256', 'bundle', 'bundle_sha256'))

    try:
        result = compare(common, snapshot('before'), snapshot('after'), confirmed=True)
        if args.show_private_json:
            print(ws.json_bytes(result).decode('utf-8'), end='')
        else:
            print(result[PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Status continuity refused; inspect both original snapshots and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
