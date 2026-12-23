"""Private reviewer-scoped delivery action feedback.

Packets contain only one declared reviewer's submitted action population.
The coordinator reopens the original delivery queue before every operation.
Feedback is a declaration about a submission, not resolution of any original
gate. No provider invocation, external sharing or deployment authorization.
"""
import argparse
from collections import Counter
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_delivery_brief as brief
from . import task_context_pilot_gate as gate
from . import task_context_pilot_handoff as handoff
from . import task_context_pilot_input_lineage as lineage
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output
from . import task_context_pilot_replay as replay

PACKET = 'openworkgraph.task-context-action-feedback-packet.v1'
FEEDBACK = 'openworkgraph.task-context-action-feedback-declarations.v1'
FORMAT = 'openworkgraph.task-context-action-feedback-review.v1'
INDEX = 'openworkgraph.task-context-action-feedback-index.v1'
STATES = ('pending', 'needs_changes', 'declared_supported', 'declared_blocked')
FIELDS = ('action_id', 'state', 'review_date', 'note_sha256')
PACKET_FILES = ('packet.json', 'feedback-template.json', 'submissions')
MAX_REVIEWERS = 128
require = ab.require


def _check(value, field, pin, fmt):
    require(isinstance(value, dict) and value.get('format') == fmt
            and ab.pin(pin) and value.get(field) == pin
            and ab.digest({k: v for k, v in value.items() if k != field}) == pin,
            'Original artifact or independent digest changed')


def _packets(original, original_pin):
    _check(original, 'delivery_action_queue_sha256', original_pin, queue.FORMAT)
    require(original['original_reviews_recomputed'] is True
            and original['original_decisions_overridden'] is False
            and original['execution_authorized'] is False
            and original['resolved_original_action_count'] == 0,
            'Original queue must retain every original gate')
    groups, seen, folded = {}, set(), {}
    for row in original['actions']:
        aid = row['action_id']
        require(ab.pin(aid) and aid not in seen and row['status'] in queue.STATUSES,
                'Invalid original action population')
        seen.add(aid)
        if row['status'] != 'review_submitted':
            continue
        reviewer, owner = row['reviewer_id'], row['responsible_owner_id']
        require(handoff._identifier(reviewer) and handoff._identifier(owner)
                and owner.casefold() != reviewer.casefold()
                and ab.pin(row['submission_sha256'])
                and row['submission_bytes_checked'] is True
                and row['original_action_resolved'] is False,
                'Invalid original submitted action')
        require(folded.setdefault(reviewer.casefold(), reviewer) == reviewer,
                'Ambiguous case-insensitive reviewer identity')
        groups.setdefault(reviewer, []).append({
            'action_id': aid, 'action_type': row['original_action']['action'],
            'priority': row['priority'], 'responsible_owner_id': owner,
            'declared_due_date': row['due_date'], 'declared_submitted_date': row['submitted_date'],
            'submission_sha256': row['submission_sha256'],
        })
    require(len(groups) <= MAX_REVIEWERS and len(seen) == original['original_action_count']
            and sum(map(len, groups.values())) == original['submitted_for_review_count'],
            'Original submitted reviewer population differs or exceeds limit')
    inventory = {r['sha256']: r['bytes'] for r in original['retained_submission_inventory']}
    selected = [r['submission_sha256'] for rows in groups.values() for r in rows]
    require(len(selected) == len(set(selected)) == len(inventory)
            and set(selected) == set(inventory)
            and all(type(v) is int and v > 0 for v in inventory.values()),
            'Original submission inventory does not reconcile')
    result = {}
    for reviewer, rows in sorted(groups.items()):
        for row in rows:
            row['submission_bytes'] = inventory[row['submission_sha256']]
        rows.sort(key=lambda r: r['action_id'])
        result[reviewer] = queue._digest({
            'format': PACKET, 'delivery_action_queue_sha256': original_pin,
            'declared_reviewer_id': reviewer, 'original_queue_as_of': original['declared_as_of_date'],
            'actions': rows, 'execution_authorized': False,
            'interpretation': 'Assigned submissions only. Review does not close an original gate.',
        }, 'reviewer_packet_sha256')
    return result


def feedback_template(packet):
    _check(packet, 'reviewer_packet_sha256', packet['reviewer_packet_sha256'], PACKET)
    return {
        'format': FEEDBACK, 'reviewer_packet_sha256': packet['reviewer_packet_sha256'],
        'declared_reviewer_id': packet['declared_reviewer_id'],
        'rows': [{'action_id': r['action_id'], 'state': 'pending',
                  'review_date': None, 'note_sha256': None} for r in packet['actions']],
    }


def _queue(args, queue_options, queue_pin):
    require(ab.pin(queue_pin), 'Independent original queue digest required')
    result = queue.review(*args, **queue_options, confirmed=True)
    require(result['delivery_action_queue_sha256'] == queue_pin,
            'Original queue differs from independently retained digest')
    return result


def _protected(args, opts):
    return [*brief._protected(args, opts.get('source_data')), opts['submission_dir']]


def _packet_bytes(packet, submission_dir):
    directory = ws.private_dir(submission_dir)
    result = {}
    for row in packet['actions']:
        pin = row['submission_sha256']
        raw = batch._private_bytes(directory / (pin + '.bin'), handoff.MAX_EVIDENCE_BYTES)
        require(len(raw) == row['submission_bytes'] and collector.sha(raw) == pin,
                'Original assigned submission bytes changed')
        result[pin + '.bin'] = raw
    return result


def export(*args, queue_options, queue_pin, reviewer_id, destination, confirmed=False):
    """Export one explicitly selected reviewer's exact assigned submissions."""
    require(confirmed is True and handoff._identifier(reviewer_id),
            'Explicit local packet export and declared reviewer required')
    target = Path(destination)
    ws.private_dir(target.parent)
    output.disjoint_outputs([target], _protected(args, queue_options))
    require(not target.exists() and not target.is_symlink(),
            'Use a new exclusive reviewer packet directory')
    original = _queue(args, queue_options, queue_pin)
    packets = _packets(original, queue_pin)
    require(reviewer_id in packets, 'Reviewer has no original submitted actions')
    packet = packets[reviewer_id]
    documents = _packet_bytes(packet, queue_options['submission_dir'])
    target.mkdir(mode=0o700)
    folder = target / 'submissions'
    folder.mkdir(mode=0o700)
    collector.save(target / 'packet.json', ws.json_bytes(packet))
    collector.save(target / 'feedback-template.json', ws.json_bytes(feedback_template(packet)))
    for name, raw in documents.items():
        collector.save(folder / name, raw)
    _verify_packet(target, packet, queue_options['submission_dir'])
    require(_queue(args, queue_options, queue_pin) == original,
            'Original queue changed during packet export')
    return packet


def _verify_packet(directory, packet, submission_dir):
    directory = ws.private_dir(directory)
    ws.exact_names(directory, PACKET_FILES)
    require(batch._private_bytes(directory / 'packet.json', ws.MAX_JSON) == ws.json_bytes(packet)
            and batch._private_bytes(directory / 'feedback-template.json', ws.MAX_JSON)
            == ws.json_bytes(feedback_template(packet)), 'Original reviewer packet changed')
    expected = _packet_bytes(packet, submission_dir)
    folder = ws.private_dir(directory / 'submissions')
    ws.exact_names(folder, list(expected))
    for name, raw in expected.items():
        require(batch._private_bytes(folder / name, handoff.MAX_EVIDENCE_BYTES) == raw,
                'Retained reviewer submission differs from original bytes')


def verify_packet(*args, queue_options, queue_pin, reviewer_id, directory, packet_pin,
                  confirmed=False):
    require(confirmed is True and ab.pin(packet_pin), 'Explicit independent reviewer packet digest required')
    output.disjoint_outputs([directory], _protected(args, queue_options))
    original = _queue(args, queue_options, queue_pin)
    packet = _packets(original, queue_pin).get(reviewer_id)
    require(packet is not None and packet['reviewer_packet_sha256'] == packet_pin,
            'Original reviewer packet differs from independently retained digest')
    _verify_packet(directory, packet, queue_options['submission_dir'])
    require(_queue(args, queue_options, queue_pin) == original,
            'Original queue changed during packet verification')
    return packet


def _feedback(packet, declared, declared_pin, as_of):
    gate.exact(declared, ('format', 'reviewer_packet_sha256', 'declared_reviewer_id', 'rows'),
               'reviewer feedback declarations')
    require(declared['format'] == FEEDBACK
            and declared['reviewer_packet_sha256'] == packet['reviewer_packet_sha256']
            and declared['declared_reviewer_id'] == packet['declared_reviewer_id']
            and ab.pin(declared_pin) and ab.digest(declared) == declared_pin,
            'Original feedback declaration or independent digest changed')
    current = handoff._date(as_of)
    require(current >= handoff._date(packet['original_queue_as_of']),
            'Feedback inspection predates original queue')
    actions = {r['action_id']: r for r in packet['actions']}
    require(isinstance(declared['rows'], list) and len(declared['rows']) == len(actions),
            'Every submitted action requires an explicit feedback disposition')
    found, pins = {}, set()
    for row in declared['rows']:
        gate.exact(row, FIELDS, 'reviewer feedback row')
        aid, state, pin = row['action_id'], row['state'], row['note_sha256']
        require(aid in actions and aid not in found and state in STATES,
                'Invalid, duplicate or unassigned feedback action')
        if state == 'pending':
            require(row['review_date'] is None and pin is None,
                    'Pending feedback cannot claim a review or note')
        else:
            stamp = handoff._date(row['review_date'])
            require(handoff._date(actions[aid]['declared_submitted_date']) <= stamp <= current
                    and ab.pin(pin) and pin not in pins,
                    'Reviewed feedback requires valid declared date and unique retained note')
            pins.add(pin)
        found[aid] = {**actions[aid], **row, 'declared_reviewer_id': packet['declared_reviewer_id'],
                      'reviewer_identity_verified': False, 'feedback_content_verified': False,
                      'original_action_resolved': False}
    return [found[aid] for aid in sorted(found)], pins


@replay.unchanged_sources
def review(*args, queue_options, queue_pin, entries, as_of, confirmed=False):
    """Reconcile all submitted actions; missing feedback is explicit pending."""
    require(confirmed is True, 'Explicit private feedback reconciliation required')
    original = _queue(args, queue_options, queue_pin)
    packets = _packets(original, queue_pin)
    require(handoff._date(as_of) >= handoff._date(original['declared_as_of_date']),
            'Feedback inspection predates original queue')
    require(isinstance(entries, dict) and set(entries) == set(packets),
            'Every declared reviewer requires an explicit packet and feedback entry')
    protected = _protected(args, queue_options)
    paths, all_notes, rows, reviews = [], set(), [], []
    total_note_bytes = 0
    for reviewer, packet in packets.items():
        entry = entries[reviewer]
        gate.exact(entry, ('packet_dir', 'packet_sha256', 'feedback', 'feedback_sha256', 'notes_dir'),
                   'reviewer feedback custody')
        directory, notes = ws.private_dir(entry['packet_dir']), ws.private_dir(entry['notes_dir'])
        output.disjoint_outputs([directory], [*protected, *paths, notes])
        output.disjoint_outputs([notes], [*protected, *paths])
        paths.extend([directory, notes])
        require(entry['packet_sha256'] == packet['reviewer_packet_sha256'],
                'Independent assigned packet digest differs')
        _verify_packet(directory, packet, queue_options['submission_dir'])
        member_rows, pins = _feedback(packet, entry['feedback'], entry['feedback_sha256'], as_of)
        require(not all_notes.intersection(pins), 'Feedback notes cannot be reused across reviewers')
        all_notes.update(pins)
        inventory = handoff._evidence_inventory(notes, pins)
        total_note_bytes += sum(inventory.values())
        require(all(v > 0 for v in inventory.values()) and total_note_bytes <= handoff.MAX_TOTAL_BYTES,
                'Feedback notes must be nonempty and within the combined byte budget')
        rows.extend(member_rows)
        reviews.append({'declared_reviewer_id': reviewer,
                        'reviewer_packet_sha256': entry['packet_sha256'],
                        'feedback_sha256': entry['feedback_sha256'],
                        'action_count': len(member_rows),
                        'retained_notes': [{'sha256': p, 'bytes': size} for p, size in inventory.items()]})
    require(len(rows) == original['submitted_for_review_count'], 'Original submitted population differs')
    # Repeat custody and original queue verification before emitting a result.
    require(_queue(args, queue_options, queue_pin) == original,
            'Original queue changed during feedback reconciliation')
    for reviewer, saved in zip(packets, reviews):
        packet, entry = packets[reviewer], entries[reviewer]
        _verify_packet(entry['packet_dir'], packet, queue_options['submission_dir'])
        again, pins = _feedback(packet, entry['feedback'], entry['feedback_sha256'], as_of)
        require(again == [r for r in rows if r['declared_reviewer_id'] == reviewer]
                and saved['retained_notes'] == [{'sha256': p, 'bytes': size} for p, size in
                                                handoff._evidence_inventory(entry['notes_dir'], pins).items()],
                'Original feedback changed during reconciliation')
    counts = dict.fromkeys(STATES, 0)
    counts.update(Counter(r['state'] for r in rows))
    return queue._digest({
        'format': FORMAT, 'delivery_action_queue_sha256': queue_pin,
        'delivery_handoff_review_sha256': original['delivery_handoff_review_sha256'],
        'declared_as_of_date': as_of,
        'original_delivery_disposition': original['original_delivery_disposition'],
        'original_action_count': original['original_action_count'],
        'unsubmitted_action_count': original['original_action_count'] - len(rows),
        'submitted_action_count': len(rows), 'feedback_state_counts': counts,
        'reviewers': reviews, 'feedback_rows': rows,
        'resolved_original_action_count': 0, 'original_decisions_overridden': False,
        'reviewer_identity_verified': False, 'reviewer_independence_verified': False,
        'feedback_content_verified': False, 'external_distribution_performed': False,
        'business_outcomes_verified': False, 'execution_authorized': False,
        'interpretation': 'Declared feedback on assigned submission bytes only. Supported feedback '
                          'does not resolve an original gate; blocked feedback requires independent '
                          'investigation. No automatic retry or deployment authorization.',
    }, 'delivery_action_feedback_sha256')


def _cli_queue(a):
    args, opts, protected = brief.load_review_arguments(a)
    opts.pop('confirmed')
    opts.update(original=lineage._json(a.action_template), original_pin=a.action_template_sha256,
                declarations=lineage._json(a.declarations), declaration_pin=a.declarations_sha256,
                submission_dir=a.submissions, as_of=a.queue_as_of)
    return args, opts, [*protected, a.action_template, a.declarations, a.submissions]


def _load_index(path):
    value = lineage._json(path)
    gate.exact(value, ('format', 'reviewers'), 'private feedback index')
    require(value['format'] == INDEX and isinstance(value['reviewers'], dict),
            'Invalid private reviewer index')
    entries, paths = {}, [path]
    for reviewer, row in value['reviewers'].items():
        gate.exact(row, ('packet_dir', 'packet_sha256', 'feedback', 'feedback_sha256', 'notes_dir'),
                   'private feedback index row')
        paths.extend(Path(row[k]) for k in ('packet_dir', 'feedback', 'notes_dir'))
        entries[reviewer] = {**row, 'feedback': lineage._json(Path(row['feedback']))}
    return entries, paths


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('export', 'verify-packet', 'review'):
        p = sub.add_parser(name)
        brief.add_review_arguments(p)
        for flag in ('action-template', 'declarations', 'submissions'):
            p.add_argument('--' + flag, type=Path, required=True)
        for flag in ('action-template', 'declarations', 'queue'):
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--queue-as-of', required=True)
        if name != 'review':
            p.add_argument('--reviewer-id', required=True)
            p.add_argument('--packet', type=Path, required=True)
            if name == 'verify-packet':
                p.add_argument('--packet-sha256', required=True)
        else:
            p.add_argument('--feedback-index', type=Path, required=True)
            p.add_argument('--as-of', required=True)
            group = p.add_mutually_exclusive_group(required=True)
            group.add_argument('--output', type=Path)
            group.add_argument('--verify-report', type=Path)
    a = parser.parse_args(argv)
    try:
        args, opts, protected = _cli_queue(a)
        common = {'queue_options': opts, 'queue_pin': a.queue_sha256, 'confirmed': True}
        if a.command != 'review':
            output.disjoint_outputs([a.packet], protected)
            result = export(*args, reviewer_id=a.reviewer_id, destination=a.packet, **common) \
                if a.command == 'export' else verify_packet(
                    *args, reviewer_id=a.reviewer_id, directory=a.packet, packet_pin=a.packet_sha256, **common)
            print(result['reviewer_packet_sha256'])
        else:
            entries, paths = _load_index(a.feedback_index)
            target = a.output or a.verify_report
            output.disjoint_outputs([target], [*protected, *paths])
            result = review(*args, entries=entries, as_of=a.as_of, **common)
            raw = ws.json_bytes(result)
            if a.output:
                ws.private_dir(target.parent)
                require(not target.exists() and not target.is_symlink(), 'Use a new exclusive feedback report')
                collector.save(target, raw)
            else:
                require(batch._private_bytes(target, ws.MAX_JSON) == raw,
                        'Saved feedback differs from exact current recomputation')
            print(result['delivery_action_feedback_sha256'])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Action feedback refused; inspect exact original queue, assigned packets and notes.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
