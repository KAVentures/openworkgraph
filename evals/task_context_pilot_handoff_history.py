"""Recomputed chronological enterprise handoff history and remediation worklist.

Every snapshot is independently pinned and recomputed from its original suite
and operational evidence. A previously declared block survives withdrawal or
missing evidence until a newer, explicit corrective review is retained.
No deployment control, identity attestation or source mutation.
"""
import argparse
from collections import Counter
from datetime import timedelta
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_gate as gate
from . import task_context_pilot_handoff as handoff
from . import task_context_pilot_provider_suite as suite
from . import task_context_pilot_review_assembly as assembly
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

SPEC = 'openworkgraph.task-context-handoff-history-spec.v1'
CHANGES = 'openworkgraph.task-context-handoff-history-changes.v1'
FORMAT = 'openworkgraph.task-context-handoff-history.v1'
INDEX = 'openworkgraph.task-context-handoff-history-local-index.v1'
MAX_SNAPSHOTS = 12
MAX_NOTE_BYTES = 128 * 1024
MAX_NOTES_TOTAL = 32 * 1024 * 1024
MAX_ID = 80
SNAPSHOT_FIELDS = ('snapshot_id', 'roots', 'inputs', 'suite_review_sha256',
                   'declarations', 'declarations_sha256', 'evidence_dir',
                   'as_of', 'handoff_review_sha256', 'source_data')
REASONS = ('initial_review', 'new_block', 'review_withdrawn',
           'block_review_withdrawn', 'repeat_review', 'corrective_action_review')
WORK_ACTIONS = ('resolve_declared_block', 'obtain_missing_review',
                'renew_expired_review', 'schedule_next_review', 'review_original_suite')
require = ab.require


def _snapshot_headers(snapshots):
    require(isinstance(snapshots, list) and 2 <= len(snapshots) <= MAX_SNAPSHOTS,
            'Retain two to twelve chronological handoff snapshots')
    seen = set()
    previous_date = None
    headers = []
    for row in snapshots:
        gate.exact(row, SNAPSHOT_FIELDS, 'handoff history snapshot')
        sid = row['snapshot_id']
        require(ws.safe_case_id(sid) and len(sid) <= MAX_ID and sid.casefold() not in seen,
                'Invalid or duplicate snapshot ID')
        seen.add(sid.casefold())
        current = handoff._date(row['as_of'])
        require(previous_date is None or current > previous_date,
                'Snapshot as-of dates must be strictly increasing')
        previous_date = current
        require(all(ab.pin(row[k]) for k in ('suite_review_sha256', 'declarations_sha256',
                                             'handoff_review_sha256')),
                'Every snapshot requires independently retained result and declaration digests')
        headers.append({'snapshot_id': sid, 'as_of': row['as_of'],
                        'suite_review_sha256': row['suite_review_sha256'],
                        'declarations_sha256': row['declarations_sha256'],
                        'handoff_review_sha256': row['handoff_review_sha256']})
    return headers


def specification(suite_pin, plan_pin, snapshots):
    require(ab.pin(suite_pin) and ab.pin(plan_pin), 'Exact suite and handoff digests required')
    return {'format': SPEC, 'suite_sha256': suite_pin, 'handoff_sha256': plan_pin,
            'snapshots': _snapshot_headers(snapshots)}


def _verify_spec(suite_pin, plan_pin, snapshots, spec, spec_pin):
    require(ab.pin(spec_pin) and ab.digest(spec) == spec_pin
            and ws.same_json(spec, specification(suite_pin, plan_pin, snapshots)),
            'History specification or independent digest changed')


def _snapshot_review(frozen_suite, suite_pin, plan, plan_pin, snapshot, options, reconcile):
    report = handoff.review(
        snapshot['roots'], frozen_suite, suite_pin, plan, plan_pin, snapshot['inputs'],
        snapshot['suite_review_sha256'], snapshot['declarations'], snapshot['declarations_sha256'],
        snapshot['evidence_dir'], snapshot['as_of'], source_data=snapshot['source_data'],
        options=options, reconcile=reconcile, confirmed=True)
    require(report['handoff_review_sha256'] == snapshot['handoff_review_sha256']
            and report['execution_authorized'] is False
            and report['deployment_readiness_verified'] is False,
            'Historical or current handoff no longer reproduces')
    return report


def _decl_index(snapshot):
    rows = snapshot['declarations']['rows']
    return {(r['member_id'], r['obligation']): r for r in rows}


def _key_rows(plan):
    return [(m['member_id'], c['obligation']) for m in plan['specification']['members']
            for c in m['obligations']]


def _initial_blocks(snapshot):
    return {key: {'snapshot_id': snapshot['snapshot_id'], 'review_date': r['review_date'],
                  'evidence_sha256': r['evidence_sha256']}
            for key, r in _decl_index(snapshot).items() if r['disposition'] == 'declared_blocked'}


def _transition_reason(previous, current, carried):
    """Derive the required declaration-change reason without interpreting evidence."""
    if ws.same_json(previous, current):
        return None
    a, b = previous['disposition'], current['disposition']
    if b == 'pending':
        return 'block_review_withdrawn' if carried is not None else 'review_withdrawn'
    if a != 'pending':
        old_date = handoff._date(previous['review_date'])
        new_date = handoff._date(current['review_date'])
        require(new_date >= old_date, 'Reviewed declaration date cannot move backwards')
        require(previous['evidence_sha256'] != current['evidence_sha256'],
                'Changed reviewed declaration needs new retained review evidence')
        if a == b:
            require(new_date > old_date, 'Repeat review needs a later review date')
    if b == 'declared_blocked':
        return 'repeat_review' if a == b else 'new_block'
    require(b == 'declared_satisfied', 'Unknown reviewed disposition')
    if carried is not None:
        require(handoff._date(current['review_date']) > handoff._date(carried['review_date'])
                and current['evidence_sha256'] != carried['evidence_sha256'],
                'Corrective review must postdate the unresolved block and retain new evidence')
        return 'corrective_action_review'
    return 'initial_review' if a == 'pending' else 'repeat_review'


def _change_rows(plan, previous, current, blocks):
    old, new = _decl_index(previous), _decl_index(current)
    keys = _key_rows(plan)
    require(set(old) == set(new) == set(keys), 'History obligation population changed')
    expected = []
    for key in keys:
        a, b = old[key], new[key]
        reason = _transition_reason(a, b, blocks.get(key))
        if reason is None:
            continue
        expected.append({
            'member_id': key[0], 'obligation': key[1],
            'previous_declaration_sha256': ab.digest(a),
            'current_declaration_sha256': ab.digest(b),
            'required_reason': reason,
        })
    return expected


def _advance_blocks(blocks, snapshot, expected):
    reasons = {(r['member_id'], r['obligation']): r['required_reason'] for r in expected}
    result = dict(blocks)
    for key, row in _decl_index(snapshot).items():
        if row['disposition'] == 'declared_blocked':
            # Do not relabel an unchanged original block as newly observed.
            if key not in result or key in reasons:
                result[key] = {'snapshot_id': snapshot['snapshot_id'], 'review_date': row['review_date'],
                               'evidence_sha256': row['evidence_sha256']}
        elif reasons.get(key) == 'corrective_action_review':
            require(key in result, 'Corrective review requires a retained unresolved block')
            del result[key]
        # Pending/withdrawn declarations intentionally cannot clear a block.
    return result


def _change_template(spec, spec_pin, snapshots, plan):
    require(ab.pin(spec_pin) and ab.digest(spec) == spec_pin,
            'Exact history specification required')
    blocks = _initial_blocks(snapshots[0])
    transitions = []
    for previous, current in zip(snapshots, snapshots[1:]):
        expected = _change_rows(plan, previous, current, blocks)
        transitions.append({
            'previous_snapshot_id': previous['snapshot_id'],
            'current_snapshot_id': current['snapshot_id'],
            'previous_handoff_review_sha256': previous['handoff_review_sha256'],
            'current_handoff_review_sha256': current['handoff_review_sha256'],
            'changes': [{**r, 'remediation_note_sha256': None} for r in expected],
        })
        blocks = _advance_blocks(blocks, current, expected)
    return {'format': CHANGES, 'history_spec_sha256': spec_pin, 'transitions': transitions}


def _recompute(frozen_suite, suite_pin, plan, plan_pin, snapshots, options, reconcile):
    return [_snapshot_review(frozen_suite, suite_pin, plan, plan_pin, row, options, reconcile)
            for row in snapshots]


def prepare_changes(frozen_suite, suite_pin, plan, plan_pin, snapshots, spec, spec_pin, *,
                    options=None, reconcile=None, confirmed=False):
    """Prepare exact change population only after reproducing every original review."""
    require(confirmed is True, 'Explicit local historical review confirmation required')
    _verify_spec(suite_pin, plan_pin, snapshots, spec, spec_pin)
    _recompute(frozen_suite, suite_pin, plan, plan_pin, snapshots, options, reconcile)
    result = _change_template(spec, spec_pin, snapshots, plan)
    ws.json_bytes(result)
    return result


def _changes(expected, actual, actual_pin, snapshots):
    require(ab.pin(actual_pin) and ab.digest(actual) == actual_pin,
            'Change declarations or independent digest changed')
    gate.exact(actual, ('format', 'history_spec_sha256', 'transitions'), 'history changes')
    require(actual['format'] == CHANGES and actual['history_spec_sha256'] == expected['history_spec_sha256'],
            'Change declarations belong to a different history')
    require(isinstance(actual['transitions'], list)
            and len(actual['transitions']) == len(expected['transitions']),
            'Every chronological transition must be declared')
    pins = set()
    evidence_pins = {r['evidence_sha256'] for s in snapshots for r in s['declarations']['rows']
                     if r['evidence_sha256'] is not None}
    result = []
    for declared, template in zip(actual['transitions'], expected['transitions']):
        gate.exact(declared, tuple(template), 'history transition')
        require(all(declared[k] == template[k] for k in template if k != 'changes'),
                'Transition snapshot identities or independent result pins changed')
        expected_rows = template['changes']
        rows = declared['changes']
        require(isinstance(rows, list) and len(rows) == len(expected_rows),
                'Every changed declaration requires an explicit remediation note')
        expected_map = {(r['member_id'], r['obligation']): r for r in expected_rows}
        indexed = {}
        for r in rows:
            gate.exact(r, ('member_id', 'obligation', 'previous_declaration_sha256',
                           'current_declaration_sha256', 'required_reason', 'remediation_note_sha256'),
                       'history change row')
            key = r['member_id'], r['obligation']
            require(key in expected_map and key not in indexed
                    and all(r[k] == expected_map[key][k] for k in r if k != 'remediation_note_sha256')
                    and r['required_reason'] in REASONS,
                    'Unexpected change, reason or declaration fingerprint')
            pin = r['remediation_note_sha256']
            require(ab.pin(pin) and pin not in pins and pin not in evidence_pins,
                    'Each change requires a distinct retained remediation note, not reused review evidence')
            pins.add(pin)
            indexed[key] = dict(r)
        require(set(indexed) == set(expected_map), 'Change row population changed')
        result.append({**{k: template[k] for k in template if k != 'changes'},
                       'changes': [indexed[key] for key in expected_map]})
    return result, pins


def _note_inventory(directory, pins):
    directory = ws.private_dir(directory)
    ws.exact_names(directory, [pin + '.bin' for pin in pins])
    inventory, total = {}, 0
    for pin in sorted(pins):
        raw = assembly._private_file(directory / (pin + '.bin'))
        total += len(raw)
        require(len(raw) <= MAX_NOTE_BYTES and total <= MAX_NOTES_TOTAL and collector.sha(raw) == pin,
                'Remediation note bytes changed or exceed bound')
        inventory[pin] = len(raw)
    return inventory


def _protected(snapshots):
    roots = []
    for s in snapshots:
        roots.extend(s['roots'].values())
        roots.append(s['evidence_dir'])
        if s['source_data'] is not None:
            roots.extend(r['documents_dir'] for r in s['source_data'].values())
    return roots


def _due(reviewed, maximum):
    # Expiry first occurs on the day after the last current day.
    try:
        return (handoff._date(reviewed) + timedelta(days=maximum + 1)).isoformat()
    except OverflowError as exc:
        raise ValueError('Review expiry exceeds calendar range') from exc


def _worklist(plan, report, blocks, snapshot_id):
    current_date = handoff._date(report['declared_as_of_date'])
    rows = []
    members = {r['member_id']: r for r in report['members']}
    for m in plan['specification']['members']:
        mid = m['member_id']
        reviewed = members[mid]
        if reviewed['original_member_decision'] != 'declared_criteria_met_review_required':
            rows.append({
                'member_id': mid, 'obligation': None, 'assigned_owner_id': m['operational_owner_id'],
                'action': 'review_original_suite', 'due_date': current_date.isoformat(),
                'blocking': True, 'prior_unresolved_block': None,
                'current_declared_state': reviewed['original_member_decision'],
            })
        for row in reviewed['obligations']:
            key = mid, row['obligation']
            block = blocks.get(key)
            state = row['state']
            due = current_date.isoformat()
            if block is not None or state == 'declared_blocked':
                action, blocking = 'resolve_declared_block', True
            elif state == 'pending':
                action, blocking = 'obtain_missing_review', True
            elif state == 'declared_satisfied_expired':
                action, blocking = 'renew_expired_review', True
                due = _due(row['review_date'], row['maximum_age_days'])
            else:
                require(state == 'declared_satisfied_current', 'Unknown current obligation state')
                action, blocking = 'schedule_next_review', False
                due = _due(row['review_date'], row['maximum_age_days'])
            rows.append({
                'member_id': mid, 'obligation': row['obligation'],
                'assigned_owner_id': m['operational_owner_id'],
                'action': action, 'due_date': due, 'blocking': blocking,
                'prior_unresolved_block': block, 'current_declared_state': state,
            })
    require(all(r['action'] in WORK_ACTIONS for r in rows), 'Unexpected remediation action')
    rows.sort(key=lambda r: (not r['blocking'], r['due_date'], r['member_id'], r['obligation'] or ''))
    counts = dict.fromkeys(WORK_ACTIONS, 0)
    counts.update(Counter(r['action'] for r in rows))
    return {'snapshot_id': snapshot_id, 'as_of': current_date.isoformat(), 'actions': rows,
            'action_counts': counts, 'blocking_action_count': sum(r['blocking'] for r in rows)}


def review(frozen_suite, suite_pin, plan, plan_pin, snapshots, spec, spec_pin,
           changes, changes_pin, notes_dir, *, options=None, reconcile=None, confirmed=False):
    """Recompute all history and produce a minimized review-only worklist."""
    require(confirmed is True, 'Explicit historical handoff review confirmation required')
    _verify_spec(suite_pin, plan_pin, snapshots, spec, spec_pin)
    output.disjoint_outputs([notes_dir], _protected(snapshots))
    reports = _recompute(frozen_suite, suite_pin, plan, plan_pin, snapshots, options, reconcile)
    expected = _change_template(spec, spec_pin, snapshots, plan)
    transitions, note_pins = _changes(expected, changes, changes_pin, snapshots)
    inventory = _note_inventory(notes_dir, note_pins)
    blocks = _initial_blocks(snapshots[0])
    history = []
    for index, (snapshot, report) in enumerate(zip(snapshots, reports)):
        if index:
            transition = transitions[index - 1]
            blocks = _advance_blocks(blocks, snapshot, transition['changes'])
        history.append({
            'snapshot_id': snapshot['snapshot_id'], 'as_of': snapshot['as_of'],
            'suite_review_sha256': report['suite_review_sha256'],
            'handoff_review_sha256': report['handoff_review_sha256'],
            'original_suite_decision': report['original_suite_decision'],
            'original_handoff_disposition': report['handoff_disposition'],
            'unresolved_declared_blocks': [
                {'member_id': key[0], 'obligation': key[1], **block}
                for key, block in sorted(blocks.items())],
        })
    current = reports[-1]
    disposition = ('blocked' if blocks or current['handoff_disposition'] == 'blocked'
                   else current['handoff_disposition'])
    worklist = _worklist(plan, current, blocks, snapshots[-1]['snapshot_id'])
    # Check all original review artifacts again after note and worklist
    # processing. This is a bounded recheck, not an atomic storage lock.
    require(_recompute(frozen_suite, suite_pin, plan, plan_pin, snapshots, options, reconcile) == reports
            and _note_inventory(notes_dir, note_pins) == inventory,
            'Historical review inputs or remediation notes changed during recomputation')
    _verify_spec(suite_pin, plan_pin, snapshots, spec, spec_pin)
    require(_changes(_change_template(spec, spec_pin, snapshots, plan),
                     changes, changes_pin, snapshots) == (transitions, note_pins),
            'Historical change declaration inventory changed')
    body = {
        'format': FORMAT, 'suite_sha256': suite_pin, 'handoff_sha256': plan_pin,
        'history_spec_sha256': spec_pin, 'changes_sha256': changes_pin,
        'snapshot_count': len(snapshots), 'history': history, 'transitions': transitions,
        'retained_note_inventory': [{'sha256': pin, 'bytes': size} for pin, size in inventory.items()],
        'current_worklist': worklist, 'current_handoff_disposition': disposition,
        'historical_review_bytes_recomputed': True, 'remediation_note_bytes_checked': True,
        'remediation_content_verified': False, 'reviewer_identity_verified': False,
        'historical_dates_attested': False, 'business_outcomes_verified': False,
        'deployment_readiness_verified': False, 'execution_authorized': False,
        'interpretation': 'Chronological retained declaration changes and review-only worklist. '
                          'A prior declared block survives withdrawal until explicit newer corrective review. '
                          'No semantic verification of corrective action, date attestation or deployment grant.',
    }
    result = {**body, 'history_review_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def _path(value):
    require(isinstance(value, str) and 1 <= len(value) <= 4096 and '\x00' not in value,
            'Use an explicit local absolute path')
    path = Path(value)
    require(path.is_absolute() and not path.is_symlink(), 'Use a non-symlink absolute local path')
    return path


def _load_index(index, frozen):
    gate.exact(index, ('format', 'snapshots'), 'local history index')
    require(index['format'] == INDEX and isinstance(index['snapshots'], list)
            and 2 <= len(index['snapshots']) <= MAX_SNAPSHOTS,
            'Invalid local history index')
    snapshots, protected = [], []
    for row in index['snapshots']:
        gate.exact(row, ('snapshot_id', 'members_directory', 'declarations_file',
                         'evidence_directory', 'as_of', 'suite_review_sha256',
                         'declarations_sha256', 'handoff_review_sha256'), 'local snapshot locator')
        members = _path(row['members_directory'])
        declaration_path = _path(row['declarations_file'])
        evidence = _path(row['evidence_directory'])
        protected.extend((members, declaration_path, evidence))
        roots, inputs, sources = suite._load_members(frozen['specification'], members, reviewing=True)
        snapshots.append({
            'snapshot_id': row['snapshot_id'], 'roots': roots, 'inputs': inputs,
            'source_data': sources, 'declarations': collector.decode(assembly._private_file(declaration_path)),
            'evidence_dir': evidence, 'as_of': row['as_of'],
            **{k: row[k] for k in ('suite_review_sha256', 'declarations_sha256',
                                    'handoff_review_sha256')},
        })
    return snapshots, protected


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('specification', 'prepare-changes', 'review'):
        p = sub.add_parser(name)
        for arg in ('index', 'suite', 'handoff'):
            p.add_argument('--' + arg, type=Path, required=True)
        for arg in ('suite-sha256', 'handoff-sha256'):
            p.add_argument('--' + arg, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name != 'specification':
            p.add_argument('--history-spec', type=Path, required=True)
            p.add_argument('--history-spec-sha256', required=True)
        if name == 'review':
            p.add_argument('--changes', type=Path, required=True)
            p.add_argument('--changes-sha256', required=True)
            p.add_argument('--notes', type=Path, required=True)
            dest = p.add_mutually_exclusive_group(required=True)
            dest.add_argument('--output', type=Path)
            dest.add_argument('--verify-report', type=Path)
        else:
            p.add_argument('--output', type=Path, required=True)
    a = parser.parse_args(argv)
    try:
        frozen, plan = ws.load_json(a.suite), ws.load_json(a.handoff)
        index = collector.decode(assembly._private_file(a.index))
        snapshots, protected = _load_index(index, frozen)
        protected.extend((a.index, a.suite, a.handoff))
        options, reconcile = source._local_checkers() if snapshots[0]['source_data'] is not None else (None, None)
        base = (frozen, a.suite_sha256, plan, a.handoff_sha256, snapshots)
        if a.command == 'specification':
            result = specification(a.suite_sha256, a.handoff_sha256, snapshots)
            _recompute(*base, options, reconcile)
            pin = ab.digest(result)
        else:
            protected.append(a.history_spec)
            spec = ws.load_json(a.history_spec)
            args = (*base, spec, a.history_spec_sha256)
            if a.command == 'prepare-changes':
                result = prepare_changes(*args, options=options, reconcile=reconcile, confirmed=True)
                pin = ab.digest(result)
            else:
                protected.extend((a.changes, a.notes))
                result = review(*args, ws.load_json(a.changes), a.changes_sha256, a.notes,
                                options=options, reconcile=reconcile, confirmed=True)
                pin = result['history_review_sha256']
        if a.output:
            output.disjoint_outputs([a.output], protected)
            require(not a.output.exists() and not a.output.is_symlink(), 'Use new exclusive private output')
            ws.private_dir(a.output.parent)
            collector.save(a.output, ws.json_bytes(result))
        else:
            output.disjoint_outputs([a.verify_report], protected)
            require(assembly._private_file(a.verify_report) == ws.json_bytes(result),
                    'Saved history report differs from exact recomputation')
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Handoff history refused; inspect exact chronological snapshots, changes and retained evidence.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
