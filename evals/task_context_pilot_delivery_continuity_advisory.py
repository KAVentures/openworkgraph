"""Minimized, explicitly selected external-AI advisory review of delivery concerns.

Local operators retain the source mapping. External advice is untrusted data,
not evidence, reviewer feedback, assignment, approval, or execution authority.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_delivery_registered_continuity as registered
from . import task_context_pilot_delivery_review_continuity as continuity
from . import task_context_pilot_delivery_review_worklist as worklist
from . import task_context_pilot_gate as gate
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output
from . import task_context_pilot_replay as replay

PACKET = 'openworkgraph.delivery-continuity-advisory-packet.v1'
CUSTODY = 'openworkgraph.delivery-continuity-advisory-custody.v1'
RETURN = 'openworkgraph.delivery-continuity-advisory-return.v1'
REPORT = 'openworkgraph.delivery-continuity-advisory-review.v1'
FILES = ('advisory-packet.json', 'private-custody.json')
PIN = 'advisory_custody_sha256'
MAX_SELECTED = 100
MAX_PACKET = 256 * 1024
MAX_RETURN = 512 * 1024
FLAGS = ('present_in_current_review', 'reappeared_after_absence',
         'retained_original_failure_present', 'retained_adverse_feedback_present',
         'retained_blocked_feedback_present', 'retained_withdrawal_present',
         'retained_date_reversal_present')
ADVICE_STATES = ('suggest_review_step', 'insufficient_context')
INSTRUCTIONS = (
    'These are selected categorical facts about unresolved review actions, not the full population. '
    'Suggest a review order and one of the listed review steps for each item, or explicitly say '
    'insufficient_context. Do not infer business meaning, missing facts, permission, completion, '
    'identity, risk severity or savings. Return only the declared JSON response shape. '
    'All advice is subject to independent human review and cannot close any original action.'
)
require = ab.require


def _integer(value):
    return type(value) is int


def _selection(ordinals, report):
    require(isinstance(ordinals, (list, tuple)) and 1 <= len(ordinals) <= MAX_SELECTED
            and all(_integer(i) and i > 0 for i in ordinals)
            and len(set(ordinals)) == len(ordinals),
            'Explicit unique positive action ordinals required')
    rows = report['actions']
    require(len(rows) == report['distinct_exact_action_payload_count']
            and all(r['ordinal'] == i for i, r in enumerate(rows, 1))
            and max(ordinals) <= len(rows), 'Original continuity action inventory differs')
    return [rows[i - 1] for i in ordinals]


def _category(row, packet_id):
    require(row['source'] in worklist.SOURCES and row['continuity_state'] in continuity.STATES
            and row['original_action']['action'] in queue.ACTIONS
            and row['execution_authorized'] is False
            and row['original_action_resolved'] is False
            and all(type(row[k]) is bool for k in FLAGS),
            'Expected unresolved original categorical action')
    steps = row['continuity_review_actions']
    require(isinstance(steps, list) and bool(steps) and len(steps) == len(set(steps))
            and all(s in continuity.CONTINUITY_ACTIONS for s in steps),
            'Original continuity review steps differ')
    history = []
    for item in row['observations']:
        state = item['transition']
        require(state in continuity.TRANSITIONS and type(item['present']) is bool,
                'Invalid original categorical transition')
        original = item['original_action']
        if item['present']:
            require(original['assignment_status'] in queue.STATUSES
                    and original['feedback_state'] in worklist.FEEDBACK_STATES,
                    'Invalid original categorical observation')
            assignment, feedback = original['assignment_status'], original['feedback_state']
        else:
            require(original is None, 'Absent observation may not contain original action')
            assignment, feedback = None, None
        history.append({'transition': state, 'present': item['present'],
                        'assignment_status': assignment, 'feedback_state': feedback})
    require(2 <= len(history) <= continuity.MAX_SNAPSHOTS,
            'Invalid original observation population')
    return {'item': packet_id, 'source': row['source'],
            'action_type': row['original_action']['action'],
            'continuity_state': row['continuity_state'],
            'flags': {k: row[k] for k in FLAGS},
            'observations': history, 'allowed_review_steps': list(steps)}


def _project(report, source_pin, ordinals):
    require(ab.pin(source_pin) and report['format'] == continuity.FORMAT
            and report['execution_authorized'] is False
            and report['original_decisions_overridden'] is False
            and report['resolved_original_action_count'] == 0,
            'Expected unresolved verified continuity report')
    rows = _selection(ordinals, report)
    items = [_category(row, i) for i, row in enumerate(rows, 1)]
    packet = {
        'format': PACKET, 'instructions': INSTRUCTIONS,
        'selected_items_only': True,
        'historical_completeness_verified': False,
        'execution_authorized': False,
        'items': items,
        'response_shape': {
            'format': RETURN, 'packet_sha256': 'SHA-256 of exact canonical packet bytes',
            'items': [{'item': 'integer', 'review_order': 'integer permutation starting at 1',
                       'state': list(ADVICE_STATES),
                       'suggested_step': 'listed review step or null',
                       'rationale': 'nonempty text, at most 1000 characters',
                       'uncertainty': 'nonempty text, at most 1000 characters'}],
        },
    }
    raw = ws.json_bytes(packet)
    require(len(raw) <= MAX_PACKET, 'Selected packet exceeds byte budget')
    mapping = []
    for i, row in enumerate(rows, 1):
        require(ab.pin(row['exact_action_payload_sha256']), 'Invalid original action digest')
        mapping.append({'item': i, 'original_ordinal': row['ordinal'],
                        'exact_action_payload_sha256': row['exact_action_payload_sha256']})
    custody = queue._digest({
        'format': CUSTODY, 'registered_continuity_bundle_sha256': source_pin,
        'packet_sha256': collector.sha(raw),
        'original_action_count': report['distinct_exact_action_payload_count'],
        'selected_action_count': len(rows), 'mapping': mapping,
        'execution_authorized': False, 'external_distribution_authorized': False,
    }, PIN)
    return (raw, ws.json_bytes(custody)), custody


def _source(paths, pins, source, source_pin, ordinals, target=None):
    require(ab.pin(source_pin), 'Independent registered continuity pin required')
    source = ws.private_dir(source)
    if target is not None:
        output.disjoint_outputs([target], [source])
    payloads, receipt = registered._compute(paths, pins, target=target or source)
    require(receipt[registered.PIN] == source_pin, 'Original registered continuity changed')
    registered._verify_files(source, payloads)
    report = collector.decode(payloads[registered.FILES.index('continuity.json')])
    return _project(report, source_pin, ordinals)


def preview(paths, pins, source, source_pin, ordinals, *, confirmed=False):
    require(confirmed is True, 'Explicit local packet preparation required')
    return _source(paths, pins, source, source_pin, ordinals)[1]


def _saved(target, payloads):
    ws.exact_names(target, FILES)
    require(all(batch._private_bytes(target / name, ws.MAX_JSON) == raw
                for name, raw in zip(FILES, payloads)), 'Saved advisory packet or custody changed')


def export(paths, pins, source, source_pin, ordinals, destination, expected_pin, *, confirmed=False):
    require(confirmed is True and ab.pin(expected_pin),
            'Explicit preparation and independent preview pin required')
    target = Path(destination)
    ws.private_dir(target.parent)
    require(not target.exists() and not target.is_symlink(), 'Use a new exclusive packet directory')
    payloads, custody = _source(paths, pins, source, source_pin, ordinals, target)
    require(custody[PIN] == expected_pin, 'Advisory packet preview changed')
    target.mkdir(mode=0o700)
    for name, raw in zip(FILES, payloads):
        collector.save(target / name, raw)
    _saved(target, payloads)
    return custody


def _text(value):
    require(isinstance(value, str) and 0 < len(value) <= 1000 and bool(value.strip())
            and all(ord(c) >= 32 or c in '\n\t' for c in value),
            'Bounded nonempty advisory text required')
    return value


def validate_response(packet, packet_pin, response, response_pin):
    """Shared structural response validation; no semantic or identity claims."""
    gate.exact(response, ('format', 'packet_sha256', 'items'), 'advisory response')
    require(ab.pin(response_pin) and ab.digest(response) == response_pin
            and response['format'] == RETURN
            and ab.pin(packet_pin) and response['packet_sha256'] == packet_pin,
            'Independent advisory response and exact packet binding required')
    items = response['items']
    expected = packet['items']
    require(isinstance(items, list) and len(items) == len(expected),
            'Every selected item requires explicit advice or insufficient context')
    advice = {}
    orders = set()
    for row in items:
        gate.exact(row, ('item', 'review_order', 'state', 'suggested_step',
                         'rationale', 'uncertainty'), 'advisory response item')
        item, order = row['item'], row['review_order']
        require(_integer(item) and 1 <= item <= len(expected) and item not in advice
                and _integer(order) and 1 <= order <= len(expected) and order not in orders,
                'Response items and review order must be complete unique permutations')
        require(row['state'] in ADVICE_STATES, 'Unknown advisory state')
        if row['state'] == 'insufficient_context':
            require(row['suggested_step'] is None, 'Insufficient context cannot suggest a step')
        else:
            require(row['suggested_step'] in expected[item - 1]['allowed_review_steps'],
                    'Suggested step must be an existing original review action')
        _text(row['rationale'])
        _text(row['uncertainty'])
        advice[item] = dict(row)
        orders.add(order)
    return advice


@replay.unchanged_sources
def _review(packet, custody, response, response_pin):
    advice = validate_response(packet, custody['packet_sha256'], response, response_pin)
    rows = [{**entry, 'untrusted_advice': advice[entry['item']],
             'original_action_resolved': False, 'execution_authorized': False}
            for entry in custody['mapping']]
    rows.sort(key=lambda r: r['untrusted_advice']['review_order'])
    return queue._digest({
        'format': REPORT, 'advisory_custody_sha256': custody[PIN],
        'advisory_response_sha256': response_pin, 'items': rows,
        'unselected_action_count': custody['original_action_count'] - len(rows),
        'semantic_advice_verified': False, 'reviewer_identity_verified': False,
        'original_decisions_overridden': False, 'resolved_original_action_count': 0,
        'execution_authorized': False,
    }, 'advisory_review_sha256')


def review_return(paths, pins, source, source_pin, ordinals, packet_dir, expected_pin,
                  response_path, response_pin, destination, *, confirmed=False):
    require(confirmed is True and ab.pin(expected_pin) and ab.pin(response_pin),
            'Explicit private review and independent pins required')
    target = Path(destination)
    packet_dir = ws.private_dir(packet_dir)
    ws.private_dir(target.parent)
    output.disjoint_outputs([target], [packet_dir, source, response_path])
    require(not target.exists() and not target.is_symlink(), 'Use a new exclusive review file')
    payloads, custody = _source(paths, pins, source, source_pin, ordinals, target)
    require(custody[PIN] == expected_pin, 'Original advisory custody changed')
    _saved(packet_dir, payloads)
    raw = batch._private_bytes(response_path, MAX_RETURN)
    response = collector.decode(raw)
    report = _review(collector.decode(payloads[0]), custody, response, response_pin)
    require(batch._private_bytes(response_path, MAX_RETURN) == raw,
            'Advisory response changed while reviewing')
    collector.save(target, ws.json_bytes(report))
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'review-return'):
        p = sub.add_parser(name)
        p.add_argument('--descriptor', type=Path, action='append', required=True)
        p.add_argument('--descriptor-sha256', action='append', required=True)
        p.add_argument('--source', type=Path, required=True)
        p.add_argument('--source-sha256', required=True)
        p.add_argument('--ordinal', type=int, action='append', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name != 'preview':
            p.add_argument('--packet-dir', type=Path, required=True)
            p.add_argument('--custody-sha256', required=True)
        if name == 'review-return':
            p.add_argument('--response', type=Path, required=True)
            p.add_argument('--response-sha256', required=True)
            p.add_argument('--output', type=Path, required=True)
    a = parser.parse_args(argv)
    common = (a.descriptor, a.descriptor_sha256, a.source, a.source_sha256, a.ordinal)
    try:
        if a.command == 'preview':
            result = preview(*common, confirmed=True)
            pin = result[PIN]
        elif a.command == 'export':
            result = export(*common, a.packet_dir, a.custody_sha256, confirmed=True)
            pin = result[PIN]
        else:
            result = review_return(*common, a.packet_dir, a.custody_sha256, a.response,
                                   a.response_sha256, a.output, confirmed=True)
            pin = result['advisory_review_sha256']
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Advisory review refused; check selected scope and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
