"""Conservative continuity across distinct original delivery worklists.

Recompute each independently pinned worklist for the same frozen suite.
Only exact original action payloads, source and member correspond across
reviews. A disappeared action, new declaration, or changed assignment
never proves resolution. No original review is overridden.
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
from . import task_context_pilot_delivery_review_worklist as worklist
from . import task_context_pilot_gate as gate
from . import task_context_pilot_handoff as handoff
from . import task_context_pilot_history_acceptance as custody
from . import task_context_pilot_input_lineage as lineage
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

SPEC = 'openworkgraph.task-context-delivery-review-continuity-spec.v1'
FORMAT = 'openworkgraph.task-context-delivery-review-continuity.v1'
INDEX = 'openworkgraph.task-context-delivery-review-continuity-local-index.v1'
BUNDLE = 'openworkgraph.task-context-delivery-review-continuity-bundle.v1'
FILES = ('continuity.json', 'continuity.html', 'continuity-receipt.json')
MAX_SNAPSHOTS = 12
MAX_OBSERVATIONS = 96000
SNAPSHOT_FIELDS = ('snapshot_id', 'as_of', 'args', 'queue_options', 'queue_pin',
                   'mode', 'basis', 'basis_pin', 'worklist_pin')
STATES = ('exact_action_still_present', 'earlier_action_not_in_current_review',
          'new_in_current_review')
TRANSITIONS = ('first_seen', 'exact_action_retained', 'not_in_this_review',
               'exact_action_reappeared')
OBSERVATION_FIELDS = (
    'action_id', 'ordinal', 'priority', 'responsible_owner_id', 'reviewer_id',
    'assignment_status', 'declared_due_date', 'declared_submitted_date',
    'submission_sha256', 'feedback_state', 'current_review_date',
    'current_note_sha256', 'packet_retained', 'return_present',
    'historical_adverse_feedback_present', 'historical_blocked_feedback_present',
    'adverse_feedback_no_longer_current', 'historical_return_withdrawal_present',
    'declared_date_reversal_present', 'next_review_actions',
)
ASSIGNMENT_FIELDS = ('responsible_owner_id', 'reviewer_id', 'assignment_status',
                     'declared_due_date', 'declared_submitted_date', 'submission_sha256')
CONTINUITY_ACTIONS = (
    'independently_review_earlier_action_not_in_current_review',
    'independently_review_retained_original_failure',
    'independently_review_retained_adverse_feedback',
    'investigate_retained_return_withdrawal',
    'investigate_retained_declared_date_reversal',
    'review_exact_correspondence_without_transferring_approval',
    'review_changed_assignment_or_submission',
    'review_new_current_action',
)
PATH_FIELDS = (
    'members', 'suite', 'enrollment_spec', 'evidence_spec', 'context_plan',
    'request_plan', 'enrollment_plan', 'pins', *lineage.PATH_FIELDS,
    'policies', 'delivery_plan', 'review_inputs', 'closure_index',
    'operational_evidence', 'action_template', 'declarations', 'submissions',
)
PIN_FIELDS = ('delivery_plan_sha256', 'delivery_review_sha256',
              'action_template_sha256', 'declarations_sha256', 'queue_sha256',
              'feedback_basis_sha256', 'worklist_sha256')
LOCAL_FIELDS = ('snapshot_id', 'as_of', 'mode', 'queue_as_of', *PATH_FIELDS,
                *PIN_FIELDS, 'intake_index', 'intake_index_sha256',
                'history_index', 'history_spec', 'history_spec_sha256')
require = ab.require


def specification(snapshots):
    """Freeze the explicitly declared order and all independently retained pins.

    A snapshot can share unchanged original artifacts with another snapshot.
    If mutable evidence has changed, retain a separately reproducible copy.
    """
    require(isinstance(snapshots, list) and 2 <= len(snapshots) <= MAX_SNAPSHOTS,
            'Retain two to twelve original delivery review snapshots')
    headers, seen, reviews, queues, worklists = [], set(), set(), set(), set()
    frozen_suite = previous_date = None
    for row in snapshots:
        gate.exact(row, SNAPSHOT_FIELDS, 'delivery continuity snapshot')
        sid = row['snapshot_id']
        require(ws.safe_case_id(sid) and len(sid) <= 80 and sid.casefold() not in seen,
                'Invalid or duplicate snapshot ID')
        seen.add(sid.casefold())
        current = handoff._date(row['as_of'])
        # Same-day reviews are possible; order is explicitly declared.
        require(previous_date is None or current >= previous_date,
                'Declared snapshot dates cannot go backwards')
        previous_date = current
        args = row['args']
        require(isinstance(args, (tuple, list)) and len(args) == 11,
                'Expected complete original delivery review arguments')
        frozen = args[1]
        if frozen_suite is None:
            frozen_suite = frozen
        require(ab.pin(frozen['suite_sha256']) and ws.same_json(frozen_suite, frozen)
                and args[4]['suite_sha256'] == frozen['suite_sha256'],
                'Continuity requires the same exact frozen suite')
        require(row['mode'] in ('intake', 'history')
                and all(ab.pin(v) for v in (args[5], args[10], row['queue_pin'],
                                            row['basis_pin'], row['worklist_pin'])),
                'Independent original delivery, queue and worklist digests required')
        require(args[10] not in reviews and row['queue_pin'] not in queues
                and row['worklist_pin'] not in worklists,
                'Use distinct original delivery reviews; same-queue feedback belongs in intake history')
        reviews.add(args[10])
        queues.add(row['queue_pin'])
        worklists.add(row['worklist_pin'])
        headers.append({
            'snapshot_id': sid, 'as_of': row['as_of'],
            'delivery_plan_sha256': args[5], 'delivery_review_sha256': args[10],
            'delivery_action_queue_sha256': row['queue_pin'],
            'feedback_basis': row['mode'], 'feedback_basis_sha256': row['basis_pin'],
            'delivery_review_worklist_sha256': row['worklist_pin'],
        })
    return {'format': SPEC, 'suite_sha256': frozen_suite['suite_sha256'], 'snapshots': headers}


def _verify_spec(snapshots, spec, pin):
    require(ab.pin(pin) and ab.digest(spec) == pin
            and ws.same_json(spec, specification(snapshots)),
            'Original continuity specification or independent digest changed')


def _payload(row):
    return {'member_id': row['member_id'], 'source': row['source'],
            'original_action': row['original_action']}


def _index(report, header, member_ids):
    feedback._check(report, 'delivery_review_worklist_sha256',
                    header['delivery_review_worklist_sha256'], worklist.FORMAT)
    require(report['delivery_action_queue_sha256'] == header['delivery_action_queue_sha256']
            and report['delivery_handoff_review_sha256'] == header['delivery_review_sha256']
            and report['feedback_basis'] == header['feedback_basis']
            and report['feedback_basis_sha256'] == header['feedback_basis_sha256']
            and report['declared_as_of_date'] == header['as_of']
            and report['execution_authorized'] is False
            and report['original_decisions_overridden'] is False
            and report['resolved_original_action_count'] == 0,
            'Original worklist must preserve its independently pinned review')
    rows = report['actions']
    require(isinstance(rows, list) and len(rows) == report['original_action_count']
            and 0 < len(rows) <= queue.MAX_ACTIONS,
            'Original worklist action population differs')
    found, ids = {}, set()
    for i, row in enumerate(rows, 1):
        aid = row['action_id']
        payload = _payload(row)
        key = ab.digest(payload)
        require(ab.pin(aid) and aid not in ids and key not in found
                and aid == ab.digest({'delivery_handoff_review_sha256': header['delivery_review_sha256'],
                                      **payload})
                and row['ordinal'] == i and row['source'] in worklist.SOURCES
                and ((row['source'] == 'shared_relevance' and row['member_id'] is None)
                     or (row['source'] != 'shared_relevance' and row['member_id'] in member_ids))
                and row['priority'] == queue._priority(row['original_action']['action'])
                and row['assignment_status'] in queue.STATUSES
                and row['feedback_state'] in worklist.FEEDBACK_STATES
                and row['original_action_resolved'] is False
                and row['execution_authorized'] is False,
                'Invalid or duplicate exact original action payload')
        require((row['assignment_status'] == 'review_submitted')
                == (row['feedback_state'] != 'not_submitted'),
                'Original submitted feedback coverage differs')
        ids.add(aid)
        found[key] = row
    for keys, name, field in (
        (queue.STATUSES, 'assignment_status_counts', 'assignment_status'),
        (worklist.FEEDBACK_STATES, 'feedback_state_counts', 'feedback_state'),
        (worklist.SOURCES, 'source_counts', 'source'),
        (queue.PRIORITIES, 'priority_counts', 'priority'),
    ):
        require(worklist._counts(keys, rows, field) == report[name],
                'Original worklist counts differ')
    return found


def _observation(row, header, previous, appeared):
    value = {'snapshot_id': header['snapshot_id'], 'as_of': header['as_of'],
             'present': row is not None, 'transition': None}
    if row is None:
        value['transition'] = 'not_in_this_review'
        value['original_action'] = None
    else:
        value['transition'] = ('first_seen' if not appeared else
                               'exact_action_reappeared' if previous is None
                               or not previous['present'] else 'exact_action_retained')
        value['original_action'] = {k: row[k] for k in OBSERVATION_FIELDS}
    return value


def _summary(key, payload, observations):
    present = [o for o in observations if o['present']]
    require(bool(present), 'An exact action requires an original occurrence')
    values = [o['original_action'] for o in present]
    first, last = present[0], present[-1]
    current = observations[-1]['present']
    earlier = len(observations) > 1 and any(o['present'] for o in observations[:-1])
    state = ('exact_action_still_present' if earlier and current else
             'new_in_current_review' if current else 'earlier_action_not_in_current_review')
    previous_failure = any(v['priority'] == 'known_failure_review' for v in values)
    adverse = any(v['historical_adverse_feedback_present'] for v in values)
    blocked = any(v['historical_blocked_feedback_present'] for v in values)
    withdrawn = any(v['historical_return_withdrawal_present'] for v in values)
    reversal = any(v['declared_date_reversal_present'] for v in values)
    changed = [b['snapshot_id'] for a, b in zip(present, present[1:])
               if any(a['original_action'][k] != b['original_action'][k]
                      for k in ASSIGNMENT_FIELDS)]
    steps = []
    if not current:
        steps.append(CONTINUITY_ACTIONS[0])
    if previous_failure:
        steps.append(CONTINUITY_ACTIONS[1])
    if adverse:
        steps.append(CONTINUITY_ACTIONS[2])
    if withdrawn:
        steps.append(CONTINUITY_ACTIONS[3])
    if reversal:
        steps.append(CONTINUITY_ACTIONS[4])
    if current and earlier:
        steps.append(CONTINUITY_ACTIONS[5])
    if changed:
        steps.append(CONTINUITY_ACTIONS[6])
    if current and not earlier:
        steps.append(CONTINUITY_ACTIONS[7])
    current_steps = last['original_action']['next_review_actions'] if current else []
    require(bool(steps), 'Every retained exact action requires continuity review')
    return {
        'exact_action_payload_sha256': key, **payload,
        'continuity_state': state, 'first_present_snapshot': first['snapshot_id'],
        'last_present_snapshot': last['snapshot_id'], 'present_in_current_review': current,
        'previously_present': earlier, 'observations': observations,
        'reappeared_after_absence': any(o['transition'] == 'exact_action_reappeared'
                                       for o in observations),
        'retained_original_failure_present': previous_failure,
        'retained_adverse_feedback_present': adverse,
        'retained_blocked_feedback_present': blocked,
        'retained_withdrawal_present': withdrawn,
        'retained_date_reversal_present': reversal,
        'assignment_or_submission_changed_at_snapshots': changed,
        'continuity_review_actions': steps,
        'current_original_review_actions': current_steps,
        'original_action_resolved': False, 'assignment_transferred': False,
        'feedback_transferred': False, 'execution_authorized': False,
    }


def _project(spec, spec_pin, reports, member_ids):
    require(len(reports) == len(spec['snapshots'])
            and 2 <= len(reports) <= MAX_SNAPSHOTS,
            'Incomplete original worklist population')
    inventories = []
    union = {}
    snapshots = []
    for header, report in zip(spec['snapshots'], reports):
        indexed = _index(report, header, member_ids)
        for key, row in indexed.items():
            payload = _payload(row)
            require(key not in union or ws.same_json(union[key], payload),
                    'Exact action digest collision')
            union[key] = payload
        require(len(union) * len(reports) <= MAX_OBSERVATIONS,
                'Continuity observation budget exceeded')
        inventories.append(indexed)
        snapshots.append({**header, 'original_delivery_disposition': report['original_delivery_disposition'],
                          'original_action_count': report['original_action_count'],
                          'assignment_status_counts': report['assignment_status_counts'],
                          'feedback_state_counts': report['feedback_state_counts']})
    rows = []
    for key, payload in sorted(union.items()):
        observations = []
        appeared = False
        for header, inventory in zip(spec['snapshots'], inventories):
            row = inventory.get(key)
            previous = observations[-1] if observations else None
            observations.append(_observation(row, header, previous, appeared))
            appeared = appeared or row is not None
        rows.append(_summary(key, payload, observations))
    counts = dict.fromkeys(STATES, 0)
    counts.update(Counter(r['continuity_state'] for r in rows))
    require(counts[STATES[0]] + counts[STATES[2]] == snapshots[-1]['original_action_count'],
            'Current original action population does not reconcile')
    for i, report in enumerate(snapshots):
        require(sum(r['observations'][i]['present'] for r in rows) == report['original_action_count'],
                'Historical original action population does not reconcile')
    rows.sort(key=lambda r: (
        not r['retained_blocked_feedback_present'], not r['retained_original_failure_present'],
        not r['retained_adverse_feedback_present'], r['present_in_current_review'],
        r['exact_action_payload_sha256']))
    for i, row in enumerate(rows, 1):
        row['ordinal'] = i
    next_counts = dict.fromkeys(CONTINUITY_ACTIONS, 0)
    next_counts.update(Counter(a for r in rows for a in r['continuity_review_actions']))
    return queue._digest({
        'format': FORMAT, 'suite_sha256': spec['suite_sha256'],
        'continuity_specification_sha256': spec_pin, 'snapshots': snapshots,
        'current_original_delivery_disposition': snapshots[-1]['original_delivery_disposition'],
        'current_original_action_count': snapshots[-1]['original_action_count'],
        'distinct_exact_action_payload_count': len(rows), 'continuity_state_counts': counts,
        'continuity_review_action_counts': next_counts,
        'retained_original_failure_count': sum(r['retained_original_failure_present'] for r in rows),
        'retained_adverse_feedback_count': sum(r['retained_adverse_feedback_present'] for r in rows),
        'retained_blocked_feedback_count': sum(r['retained_blocked_feedback_present'] for r in rows),
        'earlier_only_actions_with_retained_failure_or_adverse': sum(
            not r['present_in_current_review'] and (r['retained_original_failure_present']
                                                    or r['retained_adverse_feedback_present'])
            for r in rows),
        'any_current_intake_only_basis': any(s['feedback_basis'] == 'intake' for s in snapshots),
        'actions': rows, 'resolved_original_action_count': 0,
        'original_decisions_overridden': False, 'semantic_equivalence_inferred': False,
        'assignments_or_feedback_transferred': False, 'historical_completeness_verified': False,
        'trusted_chronology_verified': False, 'reviewer_identity_verified': False,
        'business_outcomes_verified': False, 'deployment_readiness_verified': False,
        'execution_authorized': False,
        'interpretation': 'Exact action payload correspondence only, across declared original review '
                          'snapshots. Earlier-only actions require independent reconciliation. '
                          'Disappearance, changed assignment and favorable later feedback never '
                          'establish original resolution. No implementation is authorized.',
    }, 'delivery_review_continuity_sha256')


def _statuses(snapshots):
    return [custody._statuses(row['args'][0], row['args'][1]) for row in snapshots]


def review(snapshots, spec, spec_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private continuity review required')
    _verify_spec(snapshots, spec, spec_pin)
    before = _statuses(snapshots)
    reports = []
    for row in snapshots:
        result = worklist.review(*row['args'], queue_options=row['queue_options'],
                                 queue_pin=row['queue_pin'], mode=row['mode'],
                                 basis=row['basis'], basis_pin=row['basis_pin'], confirmed=True)
        require(result['delivery_review_worklist_sha256'] == row['worklist_pin'],
                'Original worklist differs from independently retained digest')
        reports.append(result)
    require(_statuses(snapshots) == before,
            'Original attempt inventory changed during continuity review')
    _verify_spec(snapshots, spec, spec_pin)
    members = {m['member_id'] for m in snapshots[0]['args'][1]['members']}
    return _project(spec, spec_pin, reports, members)


def render_html(report):
    """Offline private ordinal-only continuity board."""
    from html import escape
    feedback._check(report, 'delivery_review_continuity_sha256',
                    report['delivery_review_continuity_sha256'], FORMAT)
    table, label = brief._table, brief._label
    summaries = table(('Snapshot', 'Declared date', 'Original delivery', 'Actions'),
                      [(i, s['as_of'], label(s['original_delivery_disposition']),
                        s['original_action_count']) for i, s in enumerate(report['snapshots'], 1)])
    counts = table(('Continuity state', 'Count'),
                   [(label(k), v) for k, v in report['continuity_state_counts'].items()])
    steps = table(('Review step (may overlap)', 'Count'),
                  [(label(k), v) for k, v in report['continuity_review_action_counts'].items()])
    rows = []
    for r in report['actions']:
        rows.append((r['ordinal'], label(r['source']), label(r['original_action']['action']),
                     label(r['continuity_state']),
                     'Yes' if r['retained_original_failure_present'] else 'No',
                     'Yes' if r['retained_blocked_feedback_present'] else 'No',
                     ', '.join(label(v) for v in r['continuity_review_actions'])))
    warning = (' One or more snapshots used current-intake-only evidence.' if
               report['any_current_intake_only_basis'] else '')
    raw = ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
           '<meta name="viewport" content="width=device-width, initial-scale=1">'
           '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
           '<title>Delivery review continuity</title><style>'
           'body{font:16px/1.5 system-ui,sans-serif;max-width:84rem;margin:2rem auto;padding:0 1rem}'
           'table{border-collapse:collapse;width:100%;margin-bottom:1.2rem}'
           'td,th{text-align:left;padding:.45rem;border-bottom:1px solid #c5cdd3;vertical-align:top}'
           'th{background:#edf1f4}.scroll{overflow-x:auto}'
           '@media print{tr{break-inside:avoid}h2{break-after:avoid}}'
           '</style></head><body><main><h1>Delivery review continuity</h1>'
           '<p>Current original delivery: ' + escape(label(report['current_original_delivery_disposition']))
           + '. Earlier concerns remain open for independent reconciliation. Exact matching is not semantic '
           'equivalence or transferred approval.' + escape(warning) + '</p>'
           '<h2>Original review snapshots</h2>' + summaries + '<h2>Exact correspondence</h2>' + counts
           + '<h2>Continuity review steps</h2>' + steps + '<h2>Retained actions</h2><div class="scroll">'
           + table(('Ordinal', 'Source', 'Review type', 'Continuity', 'Retained original failure',
                    'Retained blocked feedback', 'Review steps'), rows)
           + '</div><p>Private counts and ordinals are not anonymous. No gate resolution, '
           'external distribution, or deployment authorization.</p></main></body></html>\n').encode()
    require(len(raw) <= ws.MAX_JSON, 'Continuity HTML exceeds private byte budget')
    return raw


def _values(report):
    raw, html = ws.json_bytes(report), render_html(report)
    receipt = queue._digest({
        'format': BUNDLE, 'delivery_review_continuity_sha256': report['delivery_review_continuity_sha256'],
        'json_sha256': collector.sha(raw), 'html_sha256': collector.sha(html),
        'execution_authorized': False,
    }, 'delivery_review_continuity_bundle_sha256')
    return raw, html, ws.json_bytes(receipt), receipt


def _protected(snapshots):
    return [p for row in snapshots for p in worklist._protected(
        row['args'], row['queue_options'], row['mode'], row['basis'])]


def export(snapshots, spec, spec_pin, destination, *, confirmed=False):
    require(confirmed is True, 'Explicit private continuity export required')
    _verify_spec(snapshots, spec, spec_pin)
    target = Path(destination)
    ws.private_dir(target.parent)
    output.disjoint_outputs([target], _protected(snapshots))
    require(not target.exists() and not target.is_symlink(),
            'Use a new exclusive continuity directory')
    values = _values(review(snapshots, spec, spec_pin, confirmed=True))
    target.mkdir(mode=0o700)
    for name, raw in zip(FILES, values[:3]):
        collector.save(target / name, raw)
    ws.exact_names(target, FILES)
    require(all(batch._private_bytes(target / name, ws.MAX_JSON) == raw
                for name, raw in zip(FILES, values[:3])),
            'Saved continuity differs from computed bytes')
    return values[-1]


def verify(snapshots, spec, spec_pin, destination, bundle_pin, *, confirmed=False):
    require(confirmed is True and ab.pin(bundle_pin),
            'Explicit independent continuity bundle digest required')
    _verify_spec(snapshots, spec, spec_pin)
    target = ws.private_dir(destination)
    output.disjoint_outputs([target], _protected(snapshots))
    ws.exact_names(target, FILES)
    values = _values(review(snapshots, spec, spec_pin, confirmed=True))
    require(values[-1]['delivery_review_continuity_bundle_sha256'] == bundle_pin
            and all(batch._private_bytes(target / name, ws.MAX_JSON) == raw
                    for name, raw in zip(FILES, values[:3])),
            'Saved continuity differs from exact current recomputation')
    return values[-1]


def _path(value):
    require(isinstance(value, str) and 0 < len(value) <= 4096,
            'Explicit canonical local path required')
    p = Path(value)
    require(p.is_absolute() and str(p.resolve()) == value,
            'Use a canonical absolute local path')
    return p


def _load_index(path):
    return _load_index_value(lineage._json(path), protected=[path])


def _load_index_value(value, *, protected=()):
    """Resolve the same exact local index without requiring an intermediate file."""
    gate.exact(value, ('format', 'snapshots'), 'continuity local index')
    require(value['format'] == INDEX and isinstance(value['snapshots'], list)
            and 2 <= len(value['snapshots']) <= MAX_SNAPSHOTS,
            'Invalid original continuity index')
    rows, protected = [], list(protected)
    for r in value['snapshots']:
        gate.exact(r, LOCAL_FIELDS, 'continuity local snapshot')
        require(all(ab.pin(r[k]) for k in PIN_FIELDS), 'Independent original digests required')
        a = argparse.Namespace(**{k: _path(r[k]) for k in PATH_FIELDS},
                               **{k: r[k] for k in PIN_FIELDS},
                               queue_as_of=r['queue_as_of'])
        args, opts, paths = feedback._cli_queue(a)
        protected.extend(paths)
        mode = r['mode']
        if mode == 'intake':
            require(ab.pin(r['intake_index_sha256'])
                    and all(r[k] is None for k in ('history_index', 'history_spec',
                                                  'history_spec_sha256')),
                    'Use only original intake arguments')
            ip = _path(r['intake_index'])
            basis = {'specification': lineage._json(ip),
                     'specification_pin': r['intake_index_sha256'], 'as_of': r['as_of']}
            protected.append(ip)
        else:
            require(mode == 'history' and ab.pin(r['history_spec_sha256'])
                    and r['intake_index'] is None and r['intake_index_sha256'] is None,
                    'Use only original history arguments')
            hp, sp = _path(r['history_index']), _path(r['history_spec'])
            snapshots, paths = history._load_index(hp)
            basis = {'snapshots': snapshots, 'spec': lineage._json(sp),
                     'spec_pin': r['history_spec_sha256']}
            protected.extend([sp, *paths])
        rows.append({'snapshot_id': r['snapshot_id'], 'as_of': r['as_of'],
                     'args': args, 'queue_options': opts, 'queue_pin': r['queue_sha256'],
                     'mode': mode, 'basis': basis, 'basis_pin': r['feedback_basis_sha256'],
                     'worklist_pin': r['worklist_sha256']})
    return rows, protected


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('specification', 'export', 'verify'):
        p = sub.add_parser(name)
        p.add_argument('--snapshot-index', type=Path, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'specification':
            p.add_argument('--output', type=Path, required=True)
        else:
            p.add_argument('--continuity-spec', type=Path, required=True)
            p.add_argument('--continuity-spec-sha256', required=True)
            p.add_argument('--bundle', type=Path, required=True)
        if name == 'verify':
            p.add_argument('--bundle-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        snapshots, paths = _load_index(a.snapshot_index)
        if a.command == 'specification':
            spec = specification(snapshots)
            pin = ab.digest(spec)
            # Refuse a specification whose complete original reviews cannot reproduce.
            review(snapshots, spec, pin, confirmed=True)
            output.disjoint_outputs([a.output], [*paths, *_protected(snapshots)])
            ws.private_dir(a.output.parent)
            require(not a.output.exists() and not a.output.is_symlink(),
                    'Use a new exclusive continuity specification')
            collector.save(a.output, ws.json_bytes(spec))
            print(pin)
        else:
            output.disjoint_outputs([a.bundle], [*paths, a.continuity_spec])
            args = snapshots, lineage._json(a.continuity_spec), a.continuity_spec_sha256, a.bundle
            result = export(*args, confirmed=True) if a.command == 'export' else verify(
                *args, a.bundle_sha256, confirmed=True)
            print(result['delivery_review_continuity_bundle_sha256'])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Continuity refused; inspect exact original review snapshots and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
