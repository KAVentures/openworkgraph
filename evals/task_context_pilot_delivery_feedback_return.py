"""Standalone local assembly of an assigned reviewer's feedback return.

The reviewer needs only the independently retained assigned packet, explicit
review declarations and note files. The coordinator must still recompute the
original queue. This tool does not send anything or grant implementation.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_action_feedback as feedback
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_gate as gate
from . import task_context_pilot_handoff as handoff
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

SPEC = 'openworkgraph.task-context-action-feedback-return-spec.v1'
FORMAT = 'openworkgraph.task-context-action-feedback-return.v1'
FILES = ('review-specification.json', 'feedback.json', 'return-receipt.json', 'notes')
SPEC_FIELDS = ('format', 'reviewer_packet_sha256', 'declared_reviewer_id', 'rows')
ROW_FIELDS = ('action_id', 'state', 'review_date')
PACKET_FIELDS = ('format', 'delivery_action_queue_sha256', 'declared_reviewer_id',
                 'original_queue_as_of', 'actions', 'execution_authorized', 'interpretation',
                 'reviewer_packet_sha256')
ACTION_FIELDS = ('action_id', 'action_type', 'priority', 'responsible_owner_id',
                 'declared_due_date', 'declared_submitted_date', 'submission_sha256',
                 'submission_bytes')
require = ab.require


def _json(path):
    raw = batch._private_bytes(path, ws.MAX_JSON)
    value = collector.decode(raw)
    require(raw == ws.json_bytes(value), 'Retained JSON must have exact canonical bytes')
    return value


def open_packet(directory, pin):
    """Check all assigned packet bytes locally, without original coordinator data."""
    directory = ws.private_dir(directory)
    ws.exact_names(directory, feedback.PACKET_FILES)
    packet = _json(directory / 'packet.json')
    gate.exact(packet, PACKET_FIELDS, 'assigned reviewer packet')
    feedback._check(packet, 'reviewer_packet_sha256', pin, feedback.PACKET)
    require(packet['execution_authorized'] is False
            and ab.pin(packet['delivery_action_queue_sha256'])
            and handoff._identifier(packet['declared_reviewer_id']),
            'Invalid original reviewer packet identity')
    current = handoff._date(packet['original_queue_as_of'])
    actions = packet['actions']
    require(isinstance(actions, list) and 0 < len(actions) <= queue.MAX_ACTIONS,
            'Invalid assigned action population')
    ids, pins, total = set(), set(), 0
    for row in actions:
        gate.exact(row, ACTION_FIELDS, 'assigned packet action')
        aid, doc = row['action_id'], row['submission_sha256']
        require(ab.pin(aid) and aid not in ids and ab.pin(doc) and doc not in pins
                and row['action_type'] in queue.ACTIONS
                and row['priority'] == queue._priority(row['action_type'])
                and handoff._identifier(row['responsible_owner_id'])
                and row['responsible_owner_id'].casefold() != packet['declared_reviewer_id'].casefold()
                and gate.integer(row['submission_bytes'], 1, handoff.MAX_EVIDENCE_BYTES),
                'Invalid or duplicate assigned action or original submission')
        handoff._date(row['declared_due_date'])
        require(handoff._date(row['declared_submitted_date']) <= current,
                'Original submission date exceeds declared queue date')
        ids.add(aid)
        pins.add(doc)
        total += row['submission_bytes']
        require(total <= handoff.MAX_TOTAL_BYTES, 'Assigned submission byte budget exceeded')
    require([r['action_id'] for r in actions] == sorted(ids),
            'Original packet action order changed')
    template = _json(directory / 'feedback-template.json')
    require(ws.same_json(template, feedback.feedback_template(packet)),
            'Original assigned feedback template changed')
    folder = ws.private_dir(directory / 'submissions')
    ws.exact_names(folder, [p + '.bin' for p in pins])
    for row in actions:
        raw = batch._private_bytes(folder / (row['submission_sha256'] + '.bin'),
                                   handoff.MAX_EVIDENCE_BYTES)
        require(len(raw) == row['submission_bytes'] and collector.sha(raw) == row['submission_sha256'],
                'Assigned submission bytes differ from original packet')
    return packet


def specification(packet):
    return {'format': SPEC, 'reviewer_packet_sha256': packet['reviewer_packet_sha256'],
            'declared_reviewer_id': packet['declared_reviewer_id'],
            'rows': [{'action_id': r['action_id'], 'state': 'pending', 'review_date': None}
                     for r in packet['actions']]}


def _spec(packet, value, as_of):
    gate.exact(value, SPEC_FIELDS, 'review return specification')
    require(value['format'] == SPEC
            and value['reviewer_packet_sha256'] == packet['reviewer_packet_sha256']
            and value['declared_reviewer_id'] == packet['declared_reviewer_id'],
            'Review specification differs from assigned packet')
    current = handoff._date(as_of)
    require(current >= handoff._date(packet['original_queue_as_of']),
            'Declared return inspection predates original queue')
    actions = {r['action_id']: r for r in packet['actions']}
    require(isinstance(value['rows'], list) and len(value['rows']) == len(actions),
            'Every assigned action requires one explicit return row')
    found = {}
    for row in value['rows']:
        gate.exact(row, ROW_FIELDS, 'review return row')
        aid, state = row['action_id'], row['state']
        require(aid in actions and aid not in found and state in feedback.STATES,
                'Invalid, duplicate or unassigned review return action')
        if state == 'pending':
            require(row['review_date'] is None, 'Pending action cannot claim a review date')
        else:
            require(handoff._date(actions[aid]['declared_submitted_date'])
                    <= handoff._date(row['review_date']) <= current,
                    'Review date outside original declared review window')
        found[aid] = dict(row)
    require(set(found) == set(actions), 'Assigned action population changed')
    return {**value, 'rows': [found[aid] for aid in sorted(found)]}


def _derive(packet, spec, notes, as_of):
    """Construct canonical feedback and hash-addressed notes from action files."""
    spec = _spec(packet, spec, as_of)
    expected = {r['action_id'] for r in spec['rows'] if r['state'] != 'pending'}
    require(isinstance(notes, dict) and set(notes) == expected,
            'Every reviewed action needs exactly one note; pending actions need none')
    documents, total = {}, 0
    rows = []
    for row in spec['rows']:
        raw = notes.get(row['action_id'])
        pin = None
        if raw is not None:
            require(isinstance(raw, bytes) and 0 < len(raw) <= handoff.MAX_EVIDENCE_BYTES,
                    'Review note must be nonempty and within the original byte limit')
            pin = collector.sha(raw)
            total += len(raw)
            require(pin not in documents and total <= handoff.MAX_TOTAL_BYTES,
                    'Duplicate review note or combined note byte budget exceeded')
            documents[pin] = raw
        else:
            require(row['state'] == 'pending', 'Reviewed action requires note bytes')
        rows.append({**row, 'note_sha256': pin})
    declared = {**feedback.feedback_template(packet), 'rows': rows}
    declaration_pin = ab.digest(declared)
    _, pins = feedback._feedback(packet, declared, declaration_pin, as_of)
    require(pins == set(documents), 'Original feedback note population differs')
    receipt = queue._digest({
        'format': FORMAT, 'reviewer_packet_sha256': packet['reviewer_packet_sha256'],
        'delivery_action_queue_sha256': packet['delivery_action_queue_sha256'],
        'declared_reviewer_id': packet['declared_reviewer_id'],
        'declared_as_of_date': as_of, 'review_specification_sha256': ab.digest(spec),
        'feedback_sha256': declaration_pin,
        'reviewed_action_count': len(documents), 'pending_action_count': len(rows) - len(documents),
        'retained_notes': [{'sha256': p, 'bytes': len(raw)} for p, raw in sorted(documents.items())],
        'original_queue_recomputed': False, 'reviewer_identity_verified': False,
        'feedback_content_verified': False, 'original_action_resolved': False,
        'external_distribution_performed': False, 'execution_authorized': False,
        'interpretation': 'Local return assembly only. Coordinator must independently recompute '
                          'original queue and reconcile assigned feedback. No original gate is resolved.',
    }, 'feedback_return_sha256')
    return spec, declared, documents, receipt


def _read_action_notes(directory, spec):
    directory = ws.private_dir(directory)
    expected = [r['action_id'] for r in spec['rows'] if r['state'] != 'pending']
    ws.exact_names(directory, [aid + '.bin' for aid in expected])
    result, total = {}, 0
    for aid in expected:
        raw = batch._private_bytes(directory / (aid + '.bin'), handoff.MAX_EVIDENCE_BYTES)
        total += len(raw)
        require(0 < len(raw) and total <= handoff.MAX_TOTAL_BYTES,
                'Review notes empty or exceed original byte budget')
        result[aid] = raw
    return result


def _compute(directory, packet_pin, spec, notes_dir, as_of):
    output.disjoint_outputs([notes_dir], [directory])
    packet = open_packet(directory, packet_pin)
    spec = _spec(packet, spec, as_of)
    notes = _read_action_notes(notes_dir, spec)
    result = _derive(packet, spec, notes, as_of)
    require(open_packet(directory, packet_pin) == packet
            and _read_action_notes(notes_dir, spec) == notes,
            'Original reviewer packet or notes changed during assembly')
    return result


def preview(directory, packet_pin, spec, notes_dir, as_of, *, confirmed=False):
    require(confirmed is True, 'Explicit private local return inspection required')
    return _compute(directory, packet_pin, spec, notes_dir, as_of)[-1]


def build(directory, packet_pin, spec, notes_dir, as_of, preview_pin, destination, *, confirmed=False):
    require(confirmed is True and ab.pin(preview_pin),
            'Explicit local return approval and independently retained preview digest required')
    target = Path(destination)
    ws.private_dir(target.parent)
    output.disjoint_outputs([target], [directory, notes_dir])
    require(not target.exists() and not target.is_symlink(),
            'Use a new exclusive feedback return directory')
    values = _compute(directory, packet_pin, spec, notes_dir, as_of)
    normalized, declared, notes, receipt = values
    require(receipt['feedback_return_sha256'] == preview_pin,
            'Original preview or independently retained digest changed')
    target.mkdir(mode=0o700)
    folder = target / 'notes'
    folder.mkdir(mode=0o700)
    for name, value in zip(FILES[:3], (normalized, declared, receipt)):
        collector.save(target / name, ws.json_bytes(value))
    for pin, raw in notes.items():
        collector.save(folder / (pin + '.bin'), raw)
    require(verify(directory, packet_pin, target, preview_pin, confirmed=True) == receipt,
            'Saved feedback return differs from exact original assembly')
    return receipt


def verify(directory, packet_pin, destination, return_pin, *, confirmed=False):
    require(confirmed is True and ab.pin(return_pin),
            'Explicit independent feedback return digest required')
    packet = open_packet(directory, packet_pin)
    target = ws.private_dir(destination)
    output.disjoint_outputs([target], [directory])
    ws.exact_names(target, FILES)
    spec, declared, saved = (_json(target / name) for name in FILES[:3])
    feedback._check(saved, 'feedback_return_sha256', return_pin, FORMAT)
    as_of = saved['declared_as_of_date']
    normalized = _spec(packet, spec, as_of)
    _, pins = feedback._feedback(packet, declared, ab.digest(declared), as_of)
    folder = ws.private_dir(target / 'notes')
    ws.exact_names(folder, [p + '.bin' for p in pins])
    notes, total = {}, 0
    for row in declared['rows']:
        pin = row['note_sha256']
        if pin is not None:
            raw = batch._private_bytes(folder / (pin + '.bin'), handoff.MAX_EVIDENCE_BYTES)
            total += len(raw)
            require(0 < len(raw) and total <= handoff.MAX_TOTAL_BYTES and collector.sha(raw) == pin,
                    'Retained review note bytes changed or exceed original budget')
            notes[row['action_id']] = raw
    expected_spec, expected_declared, _, expected = _derive(packet, normalized, notes, as_of)
    require(ws.same_json(spec, expected_spec) and ws.same_json(declared, expected_declared)
            and ws.same_json(saved, expected), 'Saved return differs from exact recomputation')
    require(open_packet(directory, packet_pin) == packet,
            'Original reviewer packet changed during verification')
    return expected


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('template', 'preview', 'build', 'verify'):
        p = sub.add_parser(name)
        p.add_argument('--packet', type=Path, required=True)
        p.add_argument('--packet-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name in ('preview', 'build'):
            p.add_argument('--specification', type=Path, required=True)
            p.add_argument('--action-notes', type=Path, required=True)
            p.add_argument('--as-of', required=True)
        if name in ('template', 'preview'):
            p.add_argument('--output', type=Path, required=True)
        else:
            p.add_argument('--return-dir', type=Path, required=True)
        if name == 'build':
            p.add_argument('--preview-sha256', required=True)
        elif name == 'verify':
            p.add_argument('--return-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        if a.command == 'template':
            result = specification(open_packet(a.packet, a.packet_sha256))
            protected = [a.packet]
            pin = ab.digest(result)
        elif a.command == 'preview':
            result = preview(a.packet, a.packet_sha256, ws.load_json(a.specification),
                             a.action_notes, a.as_of, confirmed=True)
            protected = [a.packet, a.specification, a.action_notes]
            pin = result['feedback_return_sha256']
        elif a.command == 'build':
            output.disjoint_outputs([a.return_dir], [a.specification])
            result = build(a.packet, a.packet_sha256, ws.load_json(a.specification),
                           a.action_notes, a.as_of, a.preview_sha256, a.return_dir, confirmed=True)
            print(result['feedback_return_sha256'])
            return 0
        else:
            result = verify(a.packet, a.packet_sha256, a.return_dir, a.return_sha256, confirmed=True)
            print(result['feedback_return_sha256'])
            return 0
        output.disjoint_outputs([a.output], protected)
        ws.private_dir(a.output.parent)
        require(not a.output.exists() and not a.output.is_symlink(), 'Use a new exclusive return artifact')
        collector.save(a.output, ws.json_bytes(result))
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Feedback return refused; inspect exact assigned packet, declared rows and note bytes.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
