"""Coordinator intake of independently pinned standalone reviewer returns.

Missing returns remain explicitly absent. We never synthesize reviewer
feedback for a missing package, and never resolve original delivery gates.
All checks are local, read-only, and tied to the exact original queue.
"""
import argparse
from collections import Counter
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_action_feedback as feedback
from . import task_context_pilot_delivery_action_queue as queue
from . import task_context_pilot_delivery_brief as brief
from . import task_context_pilot_delivery_feedback_return as returned
from . import task_context_pilot_gate as gate
from . import task_context_pilot_handoff as handoff
from . import task_context_pilot_input_lineage as lineage
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output
from . import task_context_pilot_replay as replay

SPEC = 'openworkgraph.task-context-feedback-intake-index.v1'
FORMAT = 'openworkgraph.task-context-feedback-intake-review.v1'
FIELDS = ('declared_reviewer_id', 'packet_dir', 'packet_sha256',
          'return_dir', 'return_sha256')
STATES = ('return_absent', *feedback.STATES)
require = ab.require


def _template(original, pin):
    packets = feedback._packets(original, pin)
    return {
        'format': SPEC, 'delivery_action_queue_sha256': pin,
        'reviewers': [{
            'declared_reviewer_id': reviewer, 'packet_dir': None,
            'packet_sha256': packet['reviewer_packet_sha256'],
            'return_dir': None, 'return_sha256': None,
        } for reviewer, packet in packets.items()],
    }


def template(*args, queue_options, queue_pin, confirmed=False):
    require(confirmed is True, 'Explicit private intake inspection required')
    original = feedback._queue(args, queue_options, queue_pin)
    return _template(original, queue_pin)


def _path(value):
    require(isinstance(value, str) and 0 < len(value) <= 4096,
            'Retained custody requires explicit bounded absolute path')
    path = Path(value)
    require(path.is_absolute() and str(path.resolve()) == value,
            'Retained custody path must be canonical absolute path')
    return ws.private_dir(path)


def _index(original, pin, specification, specification_pin):
    gate.exact(specification, ('format', 'delivery_action_queue_sha256', 'reviewers'),
               'intake index')
    require(specification['format'] == SPEC
            and specification['delivery_action_queue_sha256'] == pin
            and ab.pin(specification_pin) and ab.digest(specification) == specification_pin,
            'Original intake index or independent digest changed')
    packets = feedback._packets(original, pin)
    rows = specification['reviewers']
    require(isinstance(rows, list) and len(rows) == len(packets),
            'Every original submitted reviewer requires exactly one explicit intake row')
    entries = {}
    for row in rows:
        gate.exact(row, FIELDS, 'reviewer intake row')
        reviewer = row['declared_reviewer_id']
        require(reviewer in packets and reviewer not in entries
                and row['packet_sha256'] == packets[reviewer]['reviewer_packet_sha256'],
                'Unknown or duplicate reviewer or changed packet digest')
        require((row['return_dir'] is None) == (row['return_sha256'] is None),
                'Return directory and independent return digest must be supplied together')
        require(row['return_sha256'] is None or ab.pin(row['return_sha256']),
                'Invalid independent return digest')
        require(row['packet_dir'] is not None or row['return_dir'] is None,
                'A return requires original retained assigned packet custody')
        entries[reviewer] = row
    require(set(entries) == set(packets), 'Incomplete original assigned reviewer population')
    return packets, entries


def _collect(original, pin, specification, specification_pin, submission_dir,
             protected, as_of):
    packets, entries = _index(original, pin, specification, specification_pin)
    current = handoff._date(as_of)
    require(current >= handoff._date(original['declared_as_of_date']),
            'Intake inspection predates original queue')
    paths, notes, reviewers, actions = [], set(), [], []
    total_bytes = 0
    original_entries = {}
    for reviewer, packet in packets.items():
        row = entries[reviewer]
        packet_dir = None if row['packet_dir'] is None else _path(row['packet_dir'])
        return_dir = None if row['return_dir'] is None else _path(row['return_dir'])
        if packet_dir is not None:
            output.disjoint_outputs([packet_dir], [*protected, *paths])
            paths.append(packet_dir)
            feedback._verify_packet(packet_dir, packet, submission_dir)
        receipt = None
        note_inventory = []
        if return_dir is not None:
            output.disjoint_outputs([return_dir], [*protected, *paths])
            paths.append(return_dir)
            receipt = returned.verify(packet_dir, row['packet_sha256'], return_dir,
                                      row['return_sha256'], confirmed=True)
            require(handoff._date(receipt['declared_as_of_date']) <= current,
                    'Returned package declared date exceeds intake inspection date')
            declared = returned._json(return_dir / 'feedback.json')
            returned_rows, pins = feedback._feedback(
                packet, declared, receipt['feedback_sha256'], as_of)
            require(not notes.intersection(pins), 'Review notes reused across returned packages')
            notes.update(pins)
            inventory = handoff._evidence_inventory(return_dir / 'notes', pins)
            total_bytes += sum(inventory.values())
            require(all(v > 0 for v in inventory.values())
                    and total_bytes <= handoff.MAX_TOTAL_BYTES,
                    'Combined returned note byte budget exceeded')
            note_inventory = [{'sha256': p, 'bytes': size} for p, size in inventory.items()]
            actions.extend({**r, 'return_present': True, 'packet_retained': True}
                           for r in returned_rows)
            original_entries[reviewer] = {
                'packet_dir': packet_dir, 'packet_sha256': row['packet_sha256'],
                'feedback': declared, 'feedback_sha256': receipt['feedback_sha256'],
                'notes_dir': return_dir / 'notes',
            }
        else:
            actions.extend({
                **r, 'declared_reviewer_id': reviewer, 'state': 'return_absent',
                'review_date': None, 'note_sha256': None,
                'return_present': False, 'packet_retained': packet_dir is not None,
                'reviewer_identity_verified': False, 'feedback_content_verified': False,
                'original_action_resolved': False,
            } for r in packet['actions'])
        reviewers.append({
            'declared_reviewer_id': reviewer,
            'reviewer_packet_sha256': row['packet_sha256'],
            'packet_retained': packet_dir is not None, 'return_present': receipt is not None,
            'feedback_return_sha256': row['return_sha256'],
            'feedback_sha256': None if receipt is None else receipt['feedback_sha256'],
            'declared_return_date': None if receipt is None else receipt['declared_as_of_date'],
            'assigned_submission_count': len(packet['actions']),
            'retained_notes': note_inventory,
        })
    require(len(actions) == original['submitted_for_review_count']
            and len({r['action_id'] for r in actions}) == len(actions),
            'Original submitted action population differs')
    return reviewers, actions, original_entries


@replay.unchanged_sources
def review(*args, queue_options, queue_pin, specification, specification_pin, as_of,
           confirmed=False):
    require(confirmed is True, 'Explicit private coordinator intake required')
    original = feedback._queue(args, queue_options, queue_pin)
    protected = feedback._protected(args, queue_options)
    collect_args = (original, queue_pin, specification, specification_pin,
                    queue_options['submission_dir'], protected, as_of)
    reviewers, actions, entries = _collect(*collect_args)
    full = None
    if len(entries) == len(reviewers):
        full = feedback.review(*args, queue_options=queue_options, queue_pin=queue_pin,
                               entries=entries, as_of=as_of, confirmed=True)
        require(full['feedback_rows'] == [
            {k: v for k, v in r.items() if k not in ('return_present', 'packet_retained')}
            for r in actions], 'Original feedback reconciliation differs from intake')
    require(feedback._queue(args, queue_options, queue_pin) == original
            and _collect(*collect_args) == (reviewers, actions, entries),
            'Original queue or returned packages changed during intake')
    counts = dict.fromkeys(STATES, 0)
    counts.update(Counter(r['state'] for r in actions))
    unsubmitted = original['original_action_count'] - len(actions)
    require(unsubmitted >= 0 and sum(counts.values()) == len(actions),
            'Original intake action counts do not reconcile')
    return queue._digest({
        'format': FORMAT, 'delivery_action_queue_sha256': queue_pin,
        'delivery_handoff_review_sha256': original['delivery_handoff_review_sha256'],
        'intake_index_sha256': specification_pin, 'declared_as_of_date': as_of,
        'original_delivery_disposition': original['original_delivery_disposition'],
        'original_action_count': original['original_action_count'],
        'unsubmitted_action_count': unsubmitted,
        'submitted_action_count': len(actions),
        'reviewer_count': len(reviewers),
        'absent_return_count': sum(not r['return_present'] for r in reviewers),
        'feedback_state_counts': counts, 'reviewers': reviewers,
        'feedback_rows': actions,
        'all_expected_returns_retained': len(entries) == len(reviewers),
        'all_submitted_actions_have_nonpending_feedback':
            counts['return_absent'] == counts['pending'] == 0,
        'original_complete_feedback_review_sha256':
            None if full is None else full['delivery_action_feedback_sha256'],
        'original_complete_feedback_review_recomputed': full is not None,
        'resolved_original_action_count': 0, 'original_decisions_overridden': False,
        'reviewer_identity_verified': False, 'reviewer_independence_verified': False,
        'feedback_content_verified': False, 'trusted_chronology_verified': False,
        'external_distribution_performed': False, 'business_outcomes_verified': False,
        'execution_authorized': False,
        'interpretation': 'Private receipt custody and declared reviewer feedback only. Absent '
                          'returns are not pending declarations by a reviewer. Even complete '
                          'supported feedback does not resolve original gates or authorize deployment.',
    }, 'feedback_intake_sha256')


def _index_paths(specification):
    return [Path(row[k]) for row in specification['reviewers']
            for k in ('packet_dir', 'return_dir') if row[k] is not None]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('template', 'review'):
        p = sub.add_parser(name)
        brief.add_review_arguments(p)
        for flag in ('action-template', 'declarations', 'submissions'):
            p.add_argument('--' + flag, type=Path, required=True)
        for flag in ('action-template', 'declarations', 'queue'):
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--queue-as-of', required=True)
        if name == 'template':
            p.add_argument('--output', type=Path, required=True)
        else:
            p.add_argument('--intake-index', type=Path, required=True)
            p.add_argument('--intake-index-sha256', required=True)
            p.add_argument('--as-of', required=True)
            group = p.add_mutually_exclusive_group(required=True)
            group.add_argument('--output', type=Path)
            group.add_argument('--verify-report', type=Path)
    a = parser.parse_args(argv)
    try:
        args, opts, protected = feedback._cli_queue(a)
        common = {'queue_options': opts, 'queue_pin': a.queue_sha256, 'confirmed': True}
        if a.command == 'template':
            target = a.output
            output.disjoint_outputs([target], protected)
            result = template(*args, **common)
            pin = ab.digest(result)
        else:
            spec = lineage._json(a.intake_index)
            target = a.output or a.verify_report
            output.disjoint_outputs([target], [*protected, a.intake_index, *_index_paths(spec)])
            result = review(*args, specification=spec, specification_pin=a.intake_index_sha256,
                            as_of=a.as_of, **common)
            pin = result['feedback_intake_sha256']
        raw = ws.json_bytes(result)
        if a.output:
            ws.private_dir(target.parent)
            require(not target.exists() and not target.is_symlink(),
                    'Use a new exclusive intake artifact')
            collector.save(target, raw)
        else:
            require(batch._private_bytes(target, ws.MAX_JSON) == raw,
                    'Saved intake report differs from exact current recomputation')
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Feedback intake refused; inspect exact original queue, index and returned packages.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
