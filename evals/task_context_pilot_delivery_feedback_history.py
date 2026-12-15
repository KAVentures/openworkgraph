"""Recompute chronological intake history for one immutable delivery queue.

Keep adverse declarations visible when a later return is absent, pending,
or changed. Dates are declared, not trusted timestamps. Never infer that
a changed feedback note resolves an original delivery action.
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
from . import task_context_pilot_delivery_feedback_intake as intake
from . import task_context_pilot_gate as gate
from . import task_context_pilot_handoff as handoff
from . import task_context_pilot_input_lineage as lineage
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

SPEC = 'openworkgraph.task-context-feedback-intake-history-spec.v1'
FORMAT = 'openworkgraph.task-context-feedback-intake-history.v1'
INDEX = 'openworkgraph.task-context-feedback-intake-history-local-index.v1'
MAX_SNAPSHOTS = 12
ADVERSE = ('needs_changes', 'declared_blocked')
HEADERS = ('snapshot_id', 'as_of', 'intake_index_sha256', 'feedback_intake_sha256')
SNAPSHOT_FIELDS = (*HEADERS, 'specification')
require = ab.require


def specification(queue_pin, snapshots):
    require(ab.pin(queue_pin) and isinstance(snapshots, list)
            and 2 <= len(snapshots) <= MAX_SNAPSHOTS,
            'Retain two to twelve original intake snapshots')
    headers, seen = [], set()
    previous = None
    for row in snapshots:
        gate.exact(row, SNAPSHOT_FIELDS, 'intake history snapshot')
        sid = row['snapshot_id']
        require(ws.safe_case_id(sid) and len(sid) <= 80 and sid.casefold() not in seen,
                'Invalid or duplicate snapshot ID')
        seen.add(sid.casefold())
        current = handoff._date(row['as_of'])
        require(previous is None or current > previous,
                'Declared snapshot dates must increase strictly')
        previous = current
        require(ab.pin(row['intake_index_sha256']) and ab.pin(row['feedback_intake_sha256'])
                and ab.digest(row['specification']) == row['intake_index_sha256'],
                'Every snapshot requires independently retained original index and intake digests')
        require(row['specification']['delivery_action_queue_sha256'] == queue_pin,
                'Original intake queue changed across snapshots')
        headers.append({k: row[k] for k in HEADERS})
    return {'format': SPEC, 'delivery_action_queue_sha256': queue_pin, 'snapshots': headers}


def _verify_spec(queue_pin, snapshots, spec, pin):
    require(ab.pin(pin) and ab.digest(spec) == pin
            and ws.same_json(spec, specification(queue_pin, snapshots)),
            'Original history specification or independent digest changed')


def _report_rows(report, queue_pin):
    feedback._check(report, 'feedback_intake_sha256', report['feedback_intake_sha256'], intake.FORMAT)
    require(report['delivery_action_queue_sha256'] == queue_pin
            and report['execution_authorized'] is False
            and report['original_decisions_overridden'] is False
            and report['resolved_original_action_count'] == 0,
            'Original intake report must preserve all original gates')
    rows = report['feedback_rows']
    result = {}
    counts = dict.fromkeys(intake.STATES, 0)
    for row in rows:
        aid = row['action_id']
        require(ab.pin(aid) and aid not in result and row['state'] in intake.STATES
                and row['original_action_resolved'] is False,
                'Original intake row population differs')
        result[aid] = row
        counts[row['state']] += 1
    require(len(rows) == report['submitted_action_count']
            and counts == report['feedback_state_counts']
            and report['unsubmitted_action_count'] + len(rows) == report['original_action_count'],
            'Original intake counts differ')
    return result


def _basis(row):
    return {k: row[k] for k in (
        'action_id', 'action_type', 'priority', 'responsible_owner_id',
        'declared_due_date', 'declared_submitted_date', 'submission_sha256',
        'submission_bytes', 'declared_reviewer_id')}


def _observation(snapshot, row, reviewer):
    return {
        'snapshot_id': snapshot['snapshot_id'], 'as_of': snapshot['as_of'],
        'state': row['state'], 'review_date': row['review_date'],
        'note_sha256': row['note_sha256'], 'packet_retained': row['packet_retained'],
        'return_present': row['return_present'],
        'feedback_return_sha256': reviewer['feedback_return_sha256'],
    }


def _transition(previous, current):
    if previous is None:
        return 'initial_observation'
    if previous['state'] == current['state'] and all(
            previous[k] == current[k] for k in (
                'review_date', 'note_sha256', 'feedback_return_sha256',
                'packet_retained', 'return_present')):
        return 'unchanged'
    if previous['return_present'] and not current['return_present']:
        return 'return_withdrawn_or_missing'
    if not previous['return_present'] and current['return_present']:
        return 'return_now_retained'
    if previous['state'] != current['state']:
        return 'declared_feedback_changed'
    return 'retained_custody_or_feedback_changed'


def _project(queue_pin, spec, spec_pin, reports):
    require(len(reports) == len(spec['snapshots']), 'Incomplete original intake history')
    initial = None
    timelines = {}
    snapshots = []
    for header, report in zip(spec['snapshots'], reports):
        require(report['feedback_intake_sha256'] == header['feedback_intake_sha256']
                and report['intake_index_sha256'] == header['intake_index_sha256']
                and report['declared_as_of_date'] == header['as_of'],
                'Original intake report differs from independently retained history header')
        rows = _report_rows(report, queue_pin)
        reviewers = {r['declared_reviewer_id']: r for r in report['reviewers']}
        require(len(reviewers) == len(report['reviewers'])
                and set(reviewers) == {r['declared_reviewer_id'] for r in rows.values()},
                'Original reviewer population differs')
        basis = {
            'delivery_handoff_review_sha256': report['delivery_handoff_review_sha256'],
            'original_delivery_disposition': report['original_delivery_disposition'],
            'original_action_count': report['original_action_count'],
            'unsubmitted_action_count': report['unsubmitted_action_count'],
            'actions': {aid: _basis(row) for aid, row in rows.items()},
            'reviewer_packets': {rid: r['reviewer_packet_sha256'] for rid, r in reviewers.items()},
        }
        if initial is None:
            initial = basis
        require(ws.same_json(initial, basis),
                'Immutable original queue population changed')
        for aid, row in rows.items():
            current = _observation(header, row, reviewers[row['declared_reviewer_id']])
            observations = timelines.setdefault(aid, [])
            previous = observations[-1] if observations else None
            if previous is not None and current['review_date'] is not None:
                # A retained old return can legitimately be restored. Do not
                # assert chronology from declared dates; flag reversals.
                prior_dates = [handoff._date(r['review_date']) for r in observations
                               if r['review_date'] is not None]
                reversed_date = bool(prior_dates and handoff._date(current['review_date']) < max(prior_dates))
            else:
                reversed_date = False
            observations.append({**current, 'transition': _transition(previous, current),
                                 'declared_review_date_earlier_than_prior': reversed_date})
        snapshots.append({**header, 'feedback_state_counts': report['feedback_state_counts'],
                          'absent_return_count': report['absent_return_count'],
                          'all_expected_returns_retained': report['all_expected_returns_retained']})
    require(initial is not None, 'Missing original intake population')
    rows, counts = [], dict.fromkeys(intake.STATES, 0)
    for aid, observations in sorted(timelines.items()):
        require(len(observations) == len(snapshots), 'Incomplete original action history')
        current = observations[-1]
        counts[current['state']] += 1
        adverse = [r for r in observations if r['state'] in ADVERSE]
        withdrawals = [r for r in observations if r['transition'] == 'return_withdrawn_or_missing']
        reversals = [r for r in observations if r['declared_review_date_earlier_than_prior']]
        # A later favorable declaration is not independent resolution.
        actions = []
        if adverse:
            actions.append('independently_review_retained_adverse_feedback')
        if withdrawals:
            actions.append('investigate_withdrawn_or_missing_return')
        if reversals:
            actions.append('investigate_declared_date_reversal')
        if current['state'] == 'return_absent':
            actions.append('obtain_actual_return')
        elif current['state'] == 'pending':
            actions.append('obtain_declared_feedback')
        elif current['state'] == 'declared_supported':
            actions.append('retain_for_original_independent_review')
        rows.append({
            **initial['actions'][aid], 'observations': observations,
            'current_state': current['state'],
            'historical_adverse_feedback_present': bool(adverse),
            'historical_blocked_feedback_present': any(r['state'] == 'declared_blocked' for r in adverse),
            'adverse_feedback_no_longer_current': bool(adverse) and current['state'] not in ADVERSE,
            'historical_return_withdrawal_present': bool(withdrawals),
            'declared_date_reversal_present': bool(reversals),
            'review_actions': actions, 'original_action_resolved': False,
        })
    require(counts == snapshots[-1]['feedback_state_counts'], 'Current state totals differ')
    return queue._digest({
        'format': FORMAT, 'delivery_action_queue_sha256': queue_pin,
        'history_specification_sha256': spec_pin,
        'delivery_handoff_review_sha256': initial['delivery_handoff_review_sha256'],
        'original_delivery_disposition': initial['original_delivery_disposition'],
        'original_action_count': initial['original_action_count'],
        'unsubmitted_action_count': initial['unsubmitted_action_count'],
        'submitted_action_count': len(rows), 'snapshots': snapshots,
        'current_feedback_state_counts': counts, 'action_histories': rows,
        'actions_with_retained_adverse_feedback': sum(r['historical_adverse_feedback_present'] for r in rows),
        'actions_with_retained_blocked_feedback': sum(r['historical_blocked_feedback_present'] for r in rows),
        'actions_with_adverse_feedback_no_longer_current': sum(r['adverse_feedback_no_longer_current'] for r in rows),
        'actions_with_return_withdrawal': sum(r['historical_return_withdrawal_present'] for r in rows),
        'actions_with_declared_date_reversal': sum(r['declared_date_reversal_present'] for r in rows),
        'resolved_original_action_count': 0, 'original_decisions_overridden': False,
        'trusted_chronology_verified': False, 'reviewer_identity_verified': False,
        'feedback_content_verified': False, 'business_outcomes_verified': False,
        'execution_authorized': False,
        'interpretation': 'Original intake history for one immutable queue. Earlier adverse '
                          'feedback remains retained even when a later declaration differs. '
                          'No original action is resolved, and no deployment is authorized.',
    }, 'feedback_intake_history_sha256')


def review(*args, queue_options, queue_pin, snapshots, spec, spec_pin, confirmed=False):
    require(confirmed is True, 'Explicit private intake history review required')
    _verify_spec(queue_pin, snapshots, spec, spec_pin)
    original = feedback._queue(args, queue_options, queue_pin)
    reports = []
    for row in snapshots:
        result = intake.review(*args, queue_options=queue_options, queue_pin=queue_pin,
                               specification=row['specification'],
                               specification_pin=row['intake_index_sha256'],
                               as_of=row['as_of'], confirmed=True)
        require(result['feedback_intake_sha256'] == row['feedback_intake_sha256'],
                'Original historical intake differs from independently retained digest')
        reports.append(result)
    require(feedback._queue(args, queue_options, queue_pin) == original,
            'Original queue changed during history review')
    _verify_spec(queue_pin, snapshots, spec, spec_pin)
    return _project(queue_pin, spec, spec_pin, reports)


def _load_index(path):
    value = lineage._json(path)
    gate.exact(value, ('format', 'snapshots'), 'private intake history index')
    require(value['format'] == INDEX and isinstance(value['snapshots'], list)
            and 2 <= len(value['snapshots']) <= MAX_SNAPSHOTS,
            'Invalid original history index')
    snapshots, paths = [], [path]
    for row in value['snapshots']:
        gate.exact(row, SNAPSHOT_FIELDS, 'private history index row')
        require(isinstance(row['specification'], str), 'Original intake index path required')
        p = Path(row['specification'])
        paths.append(p)
        original = lineage._json(p)
        snapshots.append({**row, 'specification': original})
        paths.extend(intake._index_paths(original))
    return snapshots, paths


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('specification', 'review'):
        p = sub.add_parser(name)
        brief.add_review_arguments(p)
        for flag in ('action-template', 'declarations', 'submissions', 'history-index'):
            p.add_argument('--' + flag, type=Path, required=True)
        for flag in ('action-template', 'declarations', 'queue'):
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--queue-as-of', required=True)
        if name == 'specification':
            p.add_argument('--output', type=Path, required=True)
        else:
            p.add_argument('--history-spec', type=Path, required=True)
            p.add_argument('--history-spec-sha256', required=True)
            group = p.add_mutually_exclusive_group(required=True)
            group.add_argument('--output', type=Path)
            group.add_argument('--verify-report', type=Path)
    a = parser.parse_args(argv)
    try:
        args, opts, protected = feedback._cli_queue(a)
        snapshots, paths = _load_index(a.history_index)
        target = a.output or getattr(a, 'verify_report', None)
        output.disjoint_outputs([target], [*protected, *paths,
                               *([] if a.command == 'specification' else [a.history_spec])])
        if a.command == 'specification':
            feedback._queue(args, opts, a.queue_sha256)
            result = specification(a.queue_sha256, snapshots)
            pin = ab.digest(result)
        else:
            result = review(*args, queue_options=opts, queue_pin=a.queue_sha256,
                            snapshots=snapshots, spec=lineage._json(a.history_spec),
                            spec_pin=a.history_spec_sha256, confirmed=True)
            pin = result['feedback_intake_history_sha256']
        raw = ws.json_bytes(result)
        if a.output:
            ws.private_dir(target.parent)
            require(not target.exists() and not target.is_symlink(),
                    'Use a new exclusive intake history artifact')
            collector.save(target, raw)
        else:
            require(batch._private_bytes(target, ws.MAX_JSON) == raw,
                    'Saved history differs from exact current recomputation')
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Feedback history refused; inspect exact original queue and all independently pinned intake reports.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
