"""Private implementation review worklist over the original action population.

Recompute the original delivery queue and current intake or retained history.
Every original action remains open for its original independent review.
The static board uses ordinal references rather than raw identities or notes.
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
from . import task_context_pilot_delivery_feedback_history as history
from . import task_context_pilot_delivery_feedback_intake as intake
from . import task_context_pilot_gate as gate
from . import task_context_pilot_handoff as handoff
from . import task_context_pilot_input_lineage as lineage
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output
from . import task_context_pilot_replay as replay

FORMAT = 'openworkgraph.task-context-delivery-review-worklist.v1'
BUNDLE = 'openworkgraph.task-context-delivery-review-worklist-bundle.v1'
FILES = ('worklist.json', 'worklist.html', 'worklist-receipt.json')
SOURCES = ('shared_relevance', 'member_operational', 'member_receipt_custody')
NEXT = (
    'independently_review_retained_adverse_feedback',
    'investigate_withdrawn_or_missing_return',
    'investigate_declared_date_reversal',
    'assign_owner_reviewer_and_due_date',
    'prepare_original_review_evidence',
    'continue_original_review_evidence',
    'obtain_actual_return',
    'obtain_declared_feedback',
    'retain_for_original_independent_review',
)
FEEDBACK_STATES = ('not_submitted', *intake.STATES)
DUE = ('not_assigned', 'future', 'today', 'passed')
require = ab.require


def _counts(keys, rows, key):
    counts = dict.fromkeys(keys, 0)
    for row in rows:
        require(row[key] in counts, 'Unknown original worklist state')
        counts[row[key]] += 1
    return counts


def _check_base(original, pin, report, report_pin, field, fmt):
    feedback._check(original, 'delivery_action_queue_sha256', pin, queue.FORMAT)
    feedback._check(report, field, report_pin, fmt)
    require(original['original_reviews_recomputed'] is True
            and original['original_decisions_overridden'] is False
            and report['original_decisions_overridden'] is False
            and original['execution_authorized'] is False
            and report['execution_authorized'] is False
            and original['resolved_original_action_count'] == report['resolved_original_action_count'] == 0,
            'Original decisions must remain unchanged')
    require(report['delivery_action_queue_sha256'] == pin
            and all(report[k] == original[k] for k in (
                'delivery_handoff_review_sha256', 'original_delivery_disposition',
                'original_action_count'))
            and report['submitted_action_count'] == original['submitted_for_review_count']
            and report['unsubmitted_action_count'] + report['submitted_action_count']
            == original['original_action_count'], 'Original review populations differ')


def _feedback_rows(original, pin, report, report_pin, mode):
    if mode == 'intake':
        _check_base(original, pin, report, report_pin, 'feedback_intake_sha256', intake.FORMAT)
        source_rows = history._report_rows(report, pin)
        as_of = report['declared_as_of_date']
        rows = {}
        for aid, r in source_rows.items():
            state = r['state']
            rows[aid] = {
                'basis': history._basis(r), 'current_state': state,
                'current_review_date': r['review_date'], 'current_note_sha256': r['note_sha256'],
                'packet_retained': r['packet_retained'], 'return_present': r['return_present'],
                'historical_adverse_feedback_present': state in history.ADVERSE,
                'historical_blocked_feedback_present': state == 'declared_blocked',
                'adverse_feedback_no_longer_current': False,
                'historical_return_withdrawal_present': False,
                'declared_date_reversal_present': False,
            }
        expected = report['feedback_state_counts']
    else:
        require(mode == 'history', 'Explicit original feedback basis required')
        _check_base(original, pin, report, report_pin,
                    'feedback_intake_history_sha256', history.FORMAT)
        as_of = report['snapshots'][-1]['as_of']
        rows = {}
        for r in report['action_histories']:
            aid = r['action_id']
            require(aid not in rows and bool(r['observations'])
                    and r['original_action_resolved'] is False,
                    'Original history action population differs')
            current = r['observations'][-1]
            require(current['state'] == r['current_state'] and current['as_of'] == as_of,
                    'Original current history observation differs')
            rows[aid] = {
                'basis': history._basis(r), 'current_state': current['state'],
                'current_review_date': current['review_date'],
                'current_note_sha256': current['note_sha256'],
                'packet_retained': current['packet_retained'], 'return_present': current['return_present'],
                **{k: r[k] for k in (
                    'historical_adverse_feedback_present', 'historical_blocked_feedback_present',
                    'adverse_feedback_no_longer_current', 'historical_return_withdrawal_present',
                    'declared_date_reversal_present')},
            }
        expected = report['current_feedback_state_counts']
    require(_counts(intake.STATES, rows.values(), 'current_state') == expected
            and len(rows) == original['submitted_for_review_count'],
            'Original feedback population differs')
    return as_of, rows


def _original_basis(r, inventory):
    return {
        'action_id': r['action_id'], 'action_type': r['original_action']['action'],
        'priority': r['priority'], 'responsible_owner_id': r['responsible_owner_id'],
        'declared_due_date': r['due_date'], 'declared_submitted_date': r['submitted_date'],
        'submission_sha256': r['submission_sha256'],
        'submission_bytes': inventory[r['submission_sha256']],
        'declared_reviewer_id': r['reviewer_id'],
    }


def _next(row):
    actions = []
    for field, action in (
        ('historical_adverse_feedback_present', NEXT[0]),
        ('historical_return_withdrawal_present', NEXT[1]),
        ('declared_date_reversal_present', NEXT[2]),
    ):
        if row[field]:
            actions.append(action)
    status = row['assignment_status']
    if status != 'review_submitted':
        actions.append(dict(zip(queue.STATUSES[:3], NEXT[3:6]))[status])
    elif row['feedback_state'] in ('return_absent', 'pending', 'declared_supported'):
        actions.append(dict(zip(('return_absent', 'pending', 'declared_supported'), NEXT[6:]))[
            row['feedback_state']])
    require(bool(actions), 'Every original open action requires a review step')
    return actions


def _project(original, pin, report, report_pin, mode):
    as_of, feedback_rows = _feedback_rows(original, pin, report, report_pin, mode)
    current = handoff._date(as_of)
    require(current >= handoff._date(original['declared_as_of_date']),
            'Worklist date predates original queue')
    inventory = {r['sha256']: r['bytes'] for r in original['retained_submission_inventory']}
    require(len(inventory) == len(original['retained_submission_inventory']),
            'Original submitted byte population differs')
    rows, seen = [], set()
    for r in original['actions']:
        aid = r['action_id']
        require(ab.pin(aid) and aid not in seen and r['status'] in queue.STATUSES
                and r['source'] in SOURCES and r['priority'] == queue._priority(r['original_action']['action'])
                and r['original_action_resolved'] is False and r['review_only'] is True,
                'Original review action population differs')
        seen.add(aid)
        state = feedback_rows.get(aid)
        submitted = r['status'] == 'review_submitted'
        require(submitted == (state is not None), 'Original submitted action coverage differs')
        if submitted:
            require(ws.same_json(state['basis'], _original_basis(r, inventory)),
                    'Original feedback does not match assigned action and submission')
        else:
            state = {
                'current_state': 'not_submitted', 'current_review_date': None,
                'current_note_sha256': None, 'packet_retained': False, 'return_present': False,
                **dict.fromkeys(('historical_adverse_feedback_present',
                                 'historical_blocked_feedback_present',
                                 'adverse_feedback_no_longer_current',
                                 'historical_return_withdrawal_present',
                                 'declared_date_reversal_present'), False),
            }
        days = None if r['due_date'] is None else (handoff._date(r['due_date']) - current).days
        due = 'not_assigned' if days is None else 'passed' if days < 0 else 'today' if days == 0 else 'future'
        row = {
            'action_id': aid, 'member_id': r['member_id'], 'source': r['source'],
            'original_action': r['original_action'], 'priority': r['priority'],
            'responsible_owner_id': r['responsible_owner_id'], 'reviewer_id': r['reviewer_id'],
            'assignment_status': r['status'], 'declared_due_date': r['due_date'],
            'declared_submitted_date': r['submitted_date'], 'submission_sha256': r['submission_sha256'],
            'days_until_declared_due': days, 'due_state': due,
            'feedback_state': state['current_state'],
            **{k: v for k, v in state.items() if k not in ('basis', 'current_state')},
            'original_action_resolved': False, 'execution_authorized': False,
        }
        row['next_review_actions'] = _next(row)
        rows.append(row)
    require(len(rows) == original['original_action_count'] and set(feedback_rows) <= seen
            and _counts(queue.STATUSES, rows, 'assignment_status') == original['assignment_status_counts'],
            'Original assignment counts differ')
    type_counts = dict.fromkeys(queue.ACTIONS, 0)
    for r in rows:
        type_counts[r['original_action']['action']] += 1
    require(type_counts == original['original_action_counts'], 'Original action types differ')
    # Review order is explicit and deterministic; no inferred business severity.
    rows.sort(key=lambda r: (
        not r['historical_blocked_feedback_present'],
        not r['historical_adverse_feedback_present'],
        queue.PRIORITIES.index(r['priority']),
        r['due_state'] != 'passed',
        r['declared_due_date'] or '9999-12-31', r['action_id']))
    for i, row in enumerate(rows, 1):
        row['ordinal'] = i
    next_counts = dict.fromkeys(NEXT, 0)
    next_counts.update(Counter(a for r in rows for a in r['next_review_actions']))
    return queue._digest({
        'format': FORMAT, 'delivery_action_queue_sha256': pin,
        'feedback_basis': mode, 'feedback_basis_sha256': report_pin,
        'delivery_handoff_review_sha256': original['delivery_handoff_review_sha256'],
        'original_delivery_disposition': original['original_delivery_disposition'],
        'declared_as_of_date': as_of, 'original_action_count': len(rows),
        'assignment_status_counts': original['assignment_status_counts'],
        'source_counts': _counts(SOURCES, rows, 'source'),
        'priority_counts': _counts(queue.PRIORITIES, rows, 'priority'),
        'feedback_state_counts': _counts(FEEDBACK_STATES, rows, 'feedback_state'),
        'due_state_counts': _counts(DUE, rows, 'due_state'),
        'next_review_action_counts': next_counts,
        'historical_adverse_action_count': sum(r['historical_adverse_feedback_present'] for r in rows),
        'historical_blocked_action_count': sum(r['historical_blocked_feedback_present'] for r in rows),
        'historical_adverse_no_longer_current_count': sum(r['adverse_feedback_no_longer_current'] for r in rows),
        'actions': rows, 'resolved_original_action_count': 0,
        'original_decisions_overridden': False, 'reviewer_identity_verified': False,
        'feedback_content_verified': False, 'trusted_chronology_verified': False,
        'business_outcomes_verified': False, 'deployment_readiness_verified': False,
        'execution_authorized': False,
        'interpretation': 'Private worklist over the retained original review population. '
                          'Ordering is a review convention, not a severity or ROI estimate. '
                          'All original actions remain open; no implementation is authorized.',
    }, 'delivery_review_worklist_sha256')


@replay.unchanged_sources
def review(*args, queue_options, queue_pin, mode, basis, basis_pin, confirmed=False):
    require(confirmed is True and ab.pin(basis_pin), 'Explicit independent feedback basis required')
    original = feedback._queue(args, queue_options, queue_pin)
    common = {'queue_options': queue_options, 'queue_pin': queue_pin, 'confirmed': True}
    if mode == 'intake':
        gate.exact(basis, ('specification', 'specification_pin', 'as_of'), 'intake basis')
        report = intake.review(*args, **common, **basis)
    else:
        require(mode == 'history', 'Explicit original feedback basis required')
        gate.exact(basis, ('snapshots', 'spec', 'spec_pin'), 'history basis')
        report = history.review(*args, **common, **basis)
    require(feedback._queue(args, queue_options, queue_pin) == original,
            'Original queue changed during worklist review')
    return _project(original, queue_pin, report, basis_pin, mode)


def render_html(report):
    """Private static view; no raw identifiers, note digests or evidence."""
    from html import escape
    feedback._check(report, 'delivery_review_worklist_sha256',
                    report['delivery_review_worklist_sha256'], FORMAT)
    table, label = brief._table, brief._label
    summaries = []
    for heading, key in (
        ('Original action sources', 'source_counts'), ('Assignment status', 'assignment_status_counts'),
        ('Current feedback', 'feedback_state_counts'), ('Declared deadlines', 'due_state_counts'),
        ('Next review steps (may overlap)', 'next_review_action_counts'),
    ):
        summaries.append('<h2>' + heading + '</h2>' + table(('Category', 'Count'),
                         [(label(k), v) for k, v in report[key].items()]))
    rows = []
    for r in report['actions']:
        rows.append((r['ordinal'], label(r['source']), label(r['original_action']['action']),
                     label(r['assignment_status']), label(r['feedback_state']), label(r['due_state']),
                     'Yes' if r['historical_blocked_feedback_present'] else 'No',
                     ', '.join(label(a) for a in r['next_review_actions'])))
    raw = ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
           '<meta name="viewport" content="width=device-width, initial-scale=1">'
           '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
           '<title>Implementation review worklist</title><style>'
           'body{font:16px/1.5 system-ui,sans-serif;max-width:84rem;margin:2rem auto;padding:0 1rem}'
           'table{border-collapse:collapse;width:100%;margin-bottom:1.2rem}'
           'td,th{text-align:left;padding:.45rem;border-bottom:1px solid #c5cdd3;vertical-align:top}'
           'th{background:#edf1f4}.scroll{overflow-x:auto}'
           '@media print{tr{break-inside:avoid}h2{break-after:avoid}}'
           '</style></head><body><main><h1>Implementation review worklist</h1><p>Original delivery: '
           + escape(label(report['original_delivery_disposition'])) + '. Declared inspection: '
           + escape(report['declared_as_of_date']) + '.</p><p>All original actions remain open. '
           'Earlier adverse feedback is retained when using the history basis. Current-intake-only '
           'inspection does not establish historical completeness. No deployment approval.</p>'
           + ''.join(summaries) + '<h2>Review queue (ordinal references)</h2><div class="scroll">'
           + table(('Action', 'Source', 'Review type', 'Assignment', 'Feedback', 'Deadline',
                    'Retained block', 'Next review steps'), rows)
           + '</div><p>Private operational counts and ordinal rows are not anonymous. '
           'Do not distribute without separate authorization.</p></main></body></html>\n').encode()
    require(len(raw) <= ws.MAX_JSON, 'Worklist HTML exceeds private byte budget')
    return raw


def _values(report):
    raw, html = ws.json_bytes(report), render_html(report)
    receipt = queue._digest({
        'format': BUNDLE, 'delivery_review_worklist_sha256': report['delivery_review_worklist_sha256'],
        'json_sha256': collector.sha(raw), 'html_sha256': collector.sha(html),
        'execution_authorized': False,
    }, 'delivery_review_worklist_bundle_sha256')
    return raw, html, ws.json_bytes(receipt), receipt


def _protected(args, opts, mode, basis):
    specs = [basis['specification']] if mode == 'intake' else [
        r['specification'] for r in basis['snapshots']]
    return [*feedback._protected(args, opts), *(p for spec in specs for p in intake._index_paths(spec))]


def export(*args, queue_options, queue_pin, mode, basis, basis_pin, destination, confirmed=False):
    require(confirmed is True, 'Explicit private worklist export required')
    target = Path(destination)
    ws.private_dir(target.parent)
    output.disjoint_outputs([target], _protected(args, queue_options, mode, basis))
    require(not target.exists() and not target.is_symlink(), 'Use a new exclusive worklist directory')
    values = _values(review(*args, queue_options=queue_options, queue_pin=queue_pin,
                            mode=mode, basis=basis, basis_pin=basis_pin, confirmed=True))
    target.mkdir(mode=0o700)
    for name, raw in zip(FILES, values[:3]):
        collector.save(target / name, raw)
    ws.exact_names(target, FILES)
    require(all(batch._private_bytes(target / name, ws.MAX_JSON) == raw
                for name, raw in zip(FILES, values[:3])), 'Saved worklist differs from computed bytes')
    return values[-1]


def verify(*args, queue_options, queue_pin, mode, basis, basis_pin, destination, bundle_pin,
           confirmed=False):
    require(confirmed is True and ab.pin(bundle_pin), 'Independent private worklist bundle digest required')
    target = ws.private_dir(destination)
    output.disjoint_outputs([target], _protected(args, queue_options, mode, basis))
    ws.exact_names(target, FILES)
    values = _values(review(*args, queue_options=queue_options, queue_pin=queue_pin,
                            mode=mode, basis=basis, basis_pin=basis_pin, confirmed=True))
    require(values[-1]['delivery_review_worklist_bundle_sha256'] == bundle_pin
            and all(batch._private_bytes(target / name, ws.MAX_JSON) == raw
                    for name, raw in zip(FILES, values[:3])),
            'Saved worklist differs from exact current recomputation')
    return values[-1]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('export', 'verify'):
        p = sub.add_parser(name)
        brief.add_review_arguments(p)
        for flag in ('action-template', 'declarations', 'submissions', 'bundle'):
            p.add_argument('--' + flag, type=Path, required=True)
        for flag in ('action-template', 'declarations', 'queue', 'feedback-basis'):
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--queue-as-of', required=True)
        group = p.add_mutually_exclusive_group(required=True)
        group.add_argument('--intake-index', type=Path)
        group.add_argument('--history-index', type=Path)
        p.add_argument('--intake-index-sha256')
        p.add_argument('--as-of')
        p.add_argument('--history-spec', type=Path)
        p.add_argument('--history-spec-sha256')
        if name == 'verify':
            p.add_argument('--bundle-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args, opts, protected = feedback._cli_queue(a)
        if a.intake_index:
            require(a.as_of and a.intake_index_sha256 and not a.history_spec
                    and not a.history_spec_sha256, 'Supply only original intake arguments')
            mode = 'intake'
            basis = {'specification': lineage._json(a.intake_index),
                     'specification_pin': a.intake_index_sha256, 'as_of': a.as_of}
            paths = [a.intake_index]
        else:
            require(a.history_spec and a.history_spec_sha256 and not a.as_of
                    and not a.intake_index_sha256, 'Supply only original history arguments')
            mode = 'history'
            snapshots, paths = history._load_index(a.history_index)
            paths.append(a.history_spec)
            basis = {'snapshots': snapshots, 'spec': lineage._json(a.history_spec),
                     'spec_pin': a.history_spec_sha256}
        output.disjoint_outputs([a.bundle], [*protected, *paths])
        common = {'queue_options': opts, 'queue_pin': a.queue_sha256,
                  'mode': mode, 'basis': basis, 'basis_pin': a.feedback_basis_sha256,
                  'destination': a.bundle, 'confirmed': True}
        result = export(*args, **common) if a.command == 'export' else verify(
            *args, bundle_pin=a.bundle_sha256, **common)
        print(result['delivery_review_worklist_bundle_sha256'])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Worklist refused; inspect exact original queue and independent feedback basis.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
