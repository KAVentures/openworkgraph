"""Partition a frozen single-review packet among declared independent reviewers.

Coordinator-only inputs remain local. Every returned judgment is validated
against its exact assigned subset and rejoined in original packet order.
Dual-review and adjudication roster requirements are deliberately unchanged.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_blinded_review as blind
from . import task_context_collector as collector
from . import task_context_pilot_gate as gate
from . import task_context_pilot_review_assembly as assembly
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output
from . import task_context_reviewer_package as pkg

SPEC = 'openworkgraph.task-context-review-partition-spec.v1'
PLAN = 'openworkgraph.task-context-review-partition-plan.v1'
RESULT = 'openworkgraph.task-context-review-partition-result.v1'
MAX_REVIEWERS = 128
require = ab.require


def _context(root, workspace_pin, packet, key, key_pin, session, session_pin):
    manifest, artifacts, _ = output.verify_session(root, workspace_pin, packet, key,
                                                    key_pin, session, session_pin)
    require(session['review_mode'] == 'single' and packet['format'] == blind.FORMAT,
            'Partitioning applies only to original single-review sessions')
    pkg.validate_packet(packet, session['packet_sha256'])
    require(bool(packet['entries']), 'Use the original empty review for a packet with no entries')
    slots = {s['slot_id']: s for s in artifacts['plan']['slots']}
    forbidden = {}
    for entry in packet['entries']:
        rid = entry['review_id']
        slot = slots[key['mapping'][rid]['slot_id']]
        forbidden[rid] = artifacts['materials'][slot['case_id']]['ground_truth_reviewer_id'].casefold()
    return manifest, forbidden


def template(root, workspace_pin, packet, key, key_pin, session, session_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private coordinator review required')
    _context(root, workspace_pin, packet, key, key_pin, session, session_pin)
    return {
        'format': SPEC, 'workspace_sha256': workspace_pin, 'session_sha256': session_pin,
        'packet_sha256': session['packet_sha256'],
        'assignments': [{'review_id': e['review_id'], 'reviewer_id': None}
                        for e in packet['entries']],
    }


def _normalize(specification, expected, forbidden):
    gate.exact(specification, ('format', 'workspace_sha256', 'session_sha256',
                               'packet_sha256', 'assignments'), 'review partition specification')
    require(all(specification[k] == expected[k] for k in expected if k != 'assignments'),
            'Partition specification belongs to a different frozen review')
    rows = specification['assignments']
    ids = [r['review_id'] for r in expected['assignments']]
    require(isinstance(rows, list) and len(rows) == len(ids),
            'Assign every original opaque entry exactly once')
    assigned, reviewers = {}, {}
    for row in rows:
        gate.exact(row, ('review_id', 'reviewer_id'), 'partition assignment')
        rid, reviewer = row['review_id'], row['reviewer_id']
        require(isinstance(rid, str) and rid in forbidden and rid not in assigned
                and ws.safe_case_id(reviewer) and ab.ID.fullmatch(reviewer)
                and reviewer.casefold() != forbidden[rid],
                'Invalid assignment or overlap with the declared ground-truth reviewer')
        canonical = reviewer.casefold()
        require(reviewers.setdefault(canonical, reviewer) == reviewer,
                'Reviewer IDs must be case-insensitively distinct')
        assigned[rid] = reviewer
    require(set(assigned) == set(ids) and 1 <= len(reviewers) <= MAX_REVIEWERS,
            'Invalid complete assignment or reviewer count')
    return {**expected, 'assignments': [{'review_id': rid, 'reviewer_id': assigned[rid]}
                                        for rid in ids]}


def _partition(packet, spec):
    groups = {}
    for row, entry in zip(spec['assignments'], packet['entries']):
        require(row['review_id'] == entry['review_id'], 'Original packet order changed')
        groups.setdefault(row['reviewer_id'], []).append(entry)
    result = {}
    for reviewer, entries in groups.items():
        subset = {**packet, 'entries': entries}
        pin = ab.digest(subset)
        pkg.validate_packet(subset, pin)
        result[reviewer] = (subset, pin)
    return result


def freeze(root, workspace_pin, packet, key, key_pin, session, session_pin, specification, *,
           confirmed=False):
    require(confirmed is True, 'Explicit partition and reviewer approval required')
    manifest, forbidden = _context(root, workspace_pin, packet, key, key_pin, session, session_pin)
    expected = template(root, workspace_pin, packet, key, key_pin, session, session_pin,
                        confirmed=True)
    spec = _normalize(specification, expected, forbidden)
    subsets = _partition(packet, spec)
    body = {
        'format': PLAN, 'workspace_sha256': workspace_pin, 'session_sha256': session_pin,
        'packet_sha256': session['packet_sha256'], 'private_key_sha256': key_pin,
        'retained_inventory_sha256': session['external_inventory_sha256'],
        'specification': spec, 'entry_count': len(packet['entries']),
        'reviewers': [{'reviewer_id': reviewer, 'packet_sha256': pin,
                       'entry_count': len(subset['entries'])}
                      for reviewer, (subset, pin) in subsets.items()],
        'criteria_sha256': manifest['criteria_sha256'],
        'reviewer_independence_verified': False, 'execution_authorized': False,
    }
    result = {**body, 'partition_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def verify(root, workspace_pin, packet, key, key_pin, session, session_pin, plan, plan_pin):
    require(isinstance(plan, dict) and ab.pin(plan_pin) and plan.get('partition_sha256') == plan_pin
            and ab.digest({k: v for k, v in plan.items() if k != 'partition_sha256'}) == plan_pin,
            'Partition plan or independently retained digest changed')
    expected = freeze(root, workspace_pin, packet, key, key_pin, session, session_pin,
                      plan['specification'], confirmed=True)
    require(ws.same_json(expected, plan), 'Partition plan does not reproduce from original review')
    return _partition(packet, plan['specification'])


def _new_directory(path, protected):
    path = Path(path)
    ws.private_dir(path.parent)
    require(not path.exists() and not path.is_symlink(),
            'Use a new exclusive private output directory')
    output.disjoint_outputs([path], protected)
    return path


def export_packages(root, workspace_pin, packet, key, key_pin, session, session_pin,
                    plan, plan_pin, destination, *, confirmed=False):
    """Create distinct approved reviewer-only ZIPs; keep the coordinator receipt private."""
    require(confirmed is True, 'Explicit approval to package each assigned subset required')
    destination = _new_directory(destination, [root])
    subsets = verify(root, workspace_pin, packet, key, key_pin, session, session_pin, plan, plan_pin)
    destination.mkdir(mode=0o700)
    receipts = []
    for reviewer, (subset, pin) in subsets.items():
        path = destination / (reviewer + '.zip')
        receipt = pkg.build(subset, pin, path, confirmed=True)
        require(pkg.verify(path, pin, receipt['package_sha256'], confirmed=True) == receipt,
                'New reviewer package did not verify')
        receipts.append({'reviewer_id': reviewer, **receipt})
    verify(root, workspace_pin, packet, key, key_pin, session, session_pin, plan, plan_pin)
    ws.exact_names(destination, [r['reviewer_id'] + '.zip' for r in receipts])
    body = {'format': RESULT, 'partition_sha256': plan_pin, 'packages': receipts,
            'distribution_performed': False, 'reviewer_identity_verified': False,
            'execution_authorized': False}
    return {**body, 'package_inventory_sha256': ab.digest(body)}


def _read_submissions(subsets, directory):
    directory = ws.private_dir(directory)
    ws.exact_names(directory, [reviewer + '.json' for reviewer in subsets])
    result = {}
    for reviewer in subsets:
        path = directory / (reviewer + '.json')
        raw = assembly._private_file(path)
        result[reviewer] = (collector.sha(raw), collector.decode(raw))
    return result


def merge(root, workspace_pin, packet, key, key_pin, session, session_pin, plan, plan_pin,
          submissions, submission_pins, *, confirmed=False):
    """Validate all exact reviewer returns; produce the original single-review list."""
    require(confirmed is True, 'Explicit private coordinator merge required')
    output.disjoint_outputs([submissions], [root])
    subsets = verify(root, workspace_pin, packet, key, key_pin, session, session_pin, plan, plan_pin)
    require(isinstance(submission_pins, dict) and set(submission_pins) == set(subsets)
            and all(ab.pin(pin) for pin in submission_pins.values()),
            'Retain exact independent file digest for each returned submission')
    received = _read_submissions(subsets, submissions)
    rows, receipts = {}, []
    for reviewer, (subset, pin) in subsets.items():
        file_pin, returned = received[reviewer]
        require(file_pin == submission_pins[reviewer], 'Returned submission bytes changed')
        receipt = pkg.validate_submission(subset, pin, returned, reviewer)
        for row in returned:
            require(row['review_id'] not in rows, 'Duplicate merged review ID')
            rows[row['review_id']] = dict(row)
        receipts.append({'reviewer_id': reviewer, 'file_sha256': file_pin,
                         'submission_sha256': receipt['submission_sha256'],
                         'entry_count': receipt['entry_count']})
    order = [e['review_id'] for e in packet['entries']]
    require(set(rows) == set(order), 'Merged review coverage differs from original packet')
    merged = [rows[rid] for rid in order]
    ws.json_bytes(merged)
    require(_read_submissions(subsets, submissions) == received, 'Returned files changed during merge')
    verify(root, workspace_pin, packet, key, key_pin, session, session_pin, plan, plan_pin)
    body = {
        'format': RESULT, 'partition_sha256': plan_pin,
        'packet_sha256': session['packet_sha256'], 'entry_count': len(merged),
        'submissions': receipts, 'merged_submission_sha256': ab.digest(merged),
        'reviewer_identity_verified': False, 'reviewer_independence_verified': False,
        'outcome_verification_performed': False, 'execution_authorized': False,
    }
    return merged, {**body, 'merge_receipt_sha256': ab.digest(body)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('template', 'freeze', 'export-packages', 'merge'):
        p = sub.add_parser(name)
        for flag in ('workspace', 'packet', 'key', 'session'):
            p.add_argument('--' + flag, type=Path, required=True)
        for flag in ('workspace-sha256', 'key-sha256', 'session-sha256'):
            p.add_argument('--' + flag, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--output', type=Path, required=True)
        if name == 'freeze':
            p.add_argument('--specification', type=Path, required=True)
        if name in ('export-packages', 'merge'):
            p.add_argument('--receipt', type=Path, required=True)
            p.add_argument('--partition', type=Path, required=True)
            p.add_argument('--partition-sha256', required=True)
        if name == 'merge':
            p.add_argument('--submissions', type=Path, required=True)
            p.add_argument('--submission-pins', type=Path, required=True)
    a = parser.parse_args(argv)
    try:
        protected = [a.workspace, a.packet, a.key, a.session]
        output.disjoint_outputs([a.output], protected)
        base = (a.workspace, a.workspace_sha256, ws.load_json(a.packet), ws.load_json(a.key),
                a.key_sha256, ws.load_json(a.session), a.session_sha256)
        if a.command == 'template':
            result = template(*base, confirmed=True)
            pin = ab.digest(result)
        elif a.command == 'freeze':
            output.disjoint_outputs([a.output], [a.specification])
            result = freeze(*base, ws.load_json(a.specification), confirmed=True)
            pin = result['partition_sha256']
        else:
            plan = ws.load_json(a.partition)
            output.disjoint_outputs([a.output, a.receipt], [a.partition, *protected])
            output.disjoint_outputs([a.output], [a.receipt])
            require(not a.receipt.exists() and not a.receipt.is_symlink(), 'Use a new private receipt file')
            ws.private_dir(a.receipt.parent)
            if a.command == 'export-packages':
                receipt = export_packages(*base, plan, a.partition_sha256, a.output, confirmed=True)
                collector.save(a.receipt, ws.json_bytes(receipt))
                print(receipt['package_inventory_sha256'])
                return 0
            output.disjoint_outputs([a.output, a.receipt], [a.submissions, a.submission_pins])
            require(not a.output.exists() and not a.output.is_symlink(), 'Use a new exclusive merged output')
            ws.private_dir(a.output.parent)
            result, receipt = merge(*base, plan, a.partition_sha256, a.submissions,
                                    ws.load_json(a.submission_pins), confirmed=True)
            pin = receipt['merged_submission_sha256']
        require(not a.output.exists() and not a.output.is_symlink(), 'Use a new exclusive private output')
        ws.private_dir(a.output.parent)
        collector.save(a.output, ws.json_bytes(result))
        if a.command == 'merge':
            collector.save(a.receipt, ws.json_bytes(receipt))
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Review partition refused; inspect original session, exact assignments and independently retained pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
