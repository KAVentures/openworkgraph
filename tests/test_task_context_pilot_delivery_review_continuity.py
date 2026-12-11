"""Continuity across original reviews never transfers a prior approval."""
import copy
from datetime import timedelta

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_action_queue as queue
from evals import task_context_pilot_delivery_feedback_intake as intake
from evals import task_context_pilot_delivery_handoff as delivery
from evals import task_context_pilot_delivery_review_continuity as continuity
from evals import task_context_pilot_delivery_review_worklist as worklist
from evals import task_context_pilot_evidence_handoff as combined
from evals import task_context_pilot_handoff as operational
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_action_queue import actual, opts
from test_task_context_pilot_input_lineage import chain, build
from test_task_context_pilot_context_evidence import approved
from test_task_context_pilot_enrollment import setup


def digest(value, field):
    return queue._digest({k: v for k, v in value.items() if k != field}, field)


def action(name, *, blocked=False, owner='private-owner', status='unassigned', member=None):
    original = {'action': 'review_failed_relevance_gate' if name == 'failure' else
                 'resolve_unknown_relevance_gate', 'gate': name}
    source = 'shared_relevance' if member is None else 'member_operational'
    return {
        'member_id': member, 'source': source, 'original_action': original,
        'priority': queue._priority(original['action']),
        'responsible_owner_id': owner, 'reviewer_id': 'private-reviewer',
        'assignment_status': 'review_submitted' if blocked else status,
        'declared_due_date': None, 'declared_submitted_date': '2026-01-01' if blocked else None,
        'submission_sha256': 'a'*64 if blocked else None,
        'feedback_state': 'declared_blocked' if blocked else 'not_submitted',
        'current_review_date': '2026-01-01' if blocked else None,
        'current_note_sha256': 'b'*64 if blocked else None,
        'packet_retained': blocked, 'return_present': blocked,
        'historical_adverse_feedback_present': blocked,
        'historical_blocked_feedback_present': blocked,
        'adverse_feedback_no_longer_current': False,
        'historical_return_withdrawal_present': False,
        'declared_date_reversal_present': False,
        'next_review_actions': ['independently_review_retained_adverse_feedback'] if blocked
            else ['assign_owner_reviewer_and_due_date'],
        'original_action_resolved': False, 'execution_authorized': False,
    }


def synthetic(sid, date, rows, *, disposition='blocked', mode='intake'):
    review_pin, queue_pin, basis_pin = (ab.digest({'snapshot': sid, 'type': t})
                                        for t in ('review', 'queue', 'basis'))
    frozen = {'suite_sha256': 'd'*64, 'members': [{'member_id': 'member_a'}]}
    args = [None, frozen, None, None, {'suite_sha256': frozen['suite_sha256']},
            'e'*64, None, None, None, None, review_pin]
    for i, r in enumerate(rows, 1):
        r.update(ordinal=i, action_id=ab.digest({
            'delivery_handoff_review_sha256': review_pin, **continuity._payload(r)}))
    report = queue._digest({
        'format': worklist.FORMAT, 'delivery_action_queue_sha256': queue_pin,
        'delivery_handoff_review_sha256': review_pin, 'feedback_basis': mode,
        'feedback_basis_sha256': basis_pin, 'declared_as_of_date': date,
        'original_action_count': len(rows), 'original_delivery_disposition': disposition,
        'assignment_status_counts': worklist._counts(queue.STATUSES, rows, 'assignment_status'),
        'feedback_state_counts': worklist._counts(worklist.FEEDBACK_STATES, rows, 'feedback_state'),
        'source_counts': worklist._counts(worklist.SOURCES, rows, 'source'),
        'priority_counts': worklist._counts(queue.PRIORITIES, rows, 'priority'),
        'actions': rows, 'execution_authorized': False, 'original_decisions_overridden': False,
        'resolved_original_action_count': 0,
    }, 'delivery_review_worklist_sha256')
    snapshot = {
        'snapshot_id': sid, 'as_of': date, 'args': args, 'queue_options': {},
        'queue_pin': queue_pin, 'mode': mode, 'basis': {}, 'basis_pin': basis_pin,
        'worklist_pin': report['delivery_review_worklist_sha256'],
    }
    return snapshot, report


def project(pairs):
    snapshots, reports = map(list, zip(*pairs))
    spec = continuity.specification(snapshots)
    return continuity._project(spec, ab.digest(spec), reports, {'member_a'})


def test_disappeared_original_failure_and_reviewer_block_remain_visible():
    a = synthetic('first', '2026-01-02', [action('failure'), action('blocked', blocked=True),
                                         action('retained')])
    b = synthetic('second', '2026-01-03', [action('retained', owner='new-owner'), action('new')],
                  disposition='independent_implementation_review_required')
    result = project([a, b])
    assert result['continuity_state_counts'] == {
        'exact_action_still_present': 1, 'earlier_action_not_in_current_review': 2,
        'new_in_current_review': 1}
    assert result['current_original_action_count'] == 2
    assert result['current_original_delivery_disposition'] == 'independent_implementation_review_required'
    assert result['retained_original_failure_count'] == 1
    assert result['retained_blocked_feedback_count'] == 1
    assert result['earlier_only_actions_with_retained_failure_or_adverse'] == 2
    retained = next(r for r in result['actions'] if r['continuity_state'] == 'exact_action_still_present')
    assert retained['assignment_or_submission_changed_at_snapshots'] == ['second']
    assert retained['continuity_review_actions'] == [
        'review_exact_correspondence_without_transferring_approval',
        'review_changed_assignment_or_submission']
    blocked = next(r for r in result['actions'] if r['retained_blocked_feedback_present'])
    assert blocked['observations'][0]['original_action']['current_note_sha256'] == 'b'*64
    assert blocked['observations'][1]['original_action'] is None
    assert 'independently_review_retained_adverse_feedback' in blocked['continuity_review_actions']
    assert all(not r['original_action_resolved'] and not r['feedback_transferred']
               for r in result['actions'])
    assert not result['execution_authorized'] and not result['original_decisions_overridden']
    assert result['resolved_original_action_count'] == 0
    html = continuity.render_html(result).decode()
    for secret in ('private-owner', 'private-reviewer', 'new-owner', 'b'*64,
                   'member_a', a[0]['worklist_pin']):
        assert secret not in html
    assert '<script' not in html and 'https://' not in html
    assert 'Earlier concerns remain open' in html


def test_reappearance_and_same_day_declared_order():
    a = synthetic('first', '2026-01-02', [action('same', blocked=True)])
    b = synthetic('middle', '2026-01-02', [action('other')])
    c = synthetic('later', '2026-01-03', [action('same')])
    result = project([a, b, c])
    row = next(r for r in result['actions'] if r['reappeared_after_absence'])
    assert [o['transition'] for o in row['observations']] == [
        'first_seen', 'not_in_this_review', 'exact_action_reappeared']
    assert row['retained_blocked_feedback_present']
    assert row['continuity_state'] == 'exact_action_still_present'
    assert not row['assignment_transferred']
    assert not result['trusted_chronology_verified']


def test_changed_payload_or_member_is_not_semantically_linked():
    a = synthetic('first', '2026-01-02', [action('same'), action('other')])
    b = synthetic('second', '2026-01-03', [action('same', member='member_a'), action('changed')])
    result = project([a, b])
    assert result['continuity_state_counts']['exact_action_still_present'] == 0
    assert result['continuity_state_counts']['earlier_action_not_in_current_review'] == 2
    assert result['continuity_state_counts']['new_in_current_review'] == 2
    assert not result['semantic_equivalence_inferred']


@pytest.mark.parametrize('which', ['same_id', 'same_review', 'same_queue', 'same_worklist',
                                  'different_suite', 'different_frozen', 'reverse_date',
                                  'bad_mode', 'bad_pin', 'one_snapshot', 'extra_field'])
def test_frozen_continuity_requires_distinct_original_reviews(which):
    a, _ = synthetic('first', '2026-01-02', [action('same')])
    b, _ = synthetic('second', '2026-01-03', [action('same')])
    snapshots = [a, b]
    if which == 'same_id':
        b['snapshot_id'] = 'FIRST'
    elif which == 'same_review':
        b['args'][10] = a['args'][10]
    elif which == 'same_queue':
        b['queue_pin'] = a['queue_pin']
    elif which == 'same_worklist':
        b['worklist_pin'] = a['worklist_pin']
    elif which == 'different_suite':
        b['args'][1]['suite_sha256'] = 'f'*64
    elif which == 'different_frozen':
        b['args'][1]['members'].append({'member_id': 'another'})
    elif which == 'reverse_date':
        snapshots.reverse()
    elif which == 'bad_mode':
        b['mode'] = 'approved'
    elif which == 'bad_pin':
        b['basis_pin'] = 'invalid'
    elif which == 'one_snapshot':
        snapshots.pop()
    else:
        b['approved'] = True
    with pytest.raises(ValueError):
        continuity.specification(snapshots)


@pytest.mark.parametrize('which', ['changed_report', 'wrong_action_id', 'duplicate_payload',
                                  'wrong_queue', 'wrong_review', 'wrong_date', 'bad_ordinal',
                                  'count', 'resolved', 'execution', 'wrong_member'])
def test_original_worklist_integrity_required(which):
    a = synthetic('first', '2026-01-02', [action('same')])
    b = synthetic('second', '2026-01-03', [action('same'), action('other')])
    snapshot, report = b
    if which == 'changed_report':
        report['original_delivery_disposition'] = 'independent_implementation_review_required'
        with pytest.raises(ValueError):
            project([a, b])
        return
    if which == 'wrong_action_id':
        report['actions'][0]['action_id'] = '0'*64
    elif which == 'duplicate_payload':
        report['actions'][1] = dict(report['actions'][0], ordinal=2)
    elif which == 'wrong_queue':
        report['delivery_action_queue_sha256'] = '0'*64
    elif which == 'wrong_review':
        report['delivery_handoff_review_sha256'] = '0'*64
    elif which == 'wrong_date':
        report['declared_as_of_date'] = '2026-01-04'
    elif which == 'bad_ordinal':
        report['actions'][0]['ordinal'] = 2
    elif which == 'count':
        report['source_counts']['shared_relevance'] += 1
    elif which == 'resolved':
        report['resolved_original_action_count'] = 1
    elif which == 'execution':
        report['execution_authorized'] = True
    else:
        report['actions'][0]['member_id'] = 'unknown_member'
    report = digest(report, 'delivery_review_worklist_sha256')
    snapshot['worklist_pin'] = report['delivery_review_worklist_sha256']
    with pytest.raises(ValueError):
        project([a, (snapshot, report)])


def revised_delivery(args, date):
    """Reuse exact retained artifacts, revise the explicit operational review."""
    new = list(args[:-1])
    roots, frozen, prep, policies, _, _, ri, inputs, _, evidence = new
    ri = copy.deepcopy(ri)
    new[6] = ri
    hi, pins = ri['handoff_inputs'], ri['result_pins']
    hi['as_of'] = date.isoformat()
    for row in hi['declarations']['rows']:
        if row['disposition'] != 'pending':
            row.update(disposition='declared_satisfied', review_date=date.isoformat())
    hi['declarations_sha256'] = ab.digest(hi['declarations'])
    op = operational.review(
        roots, frozen, frozen['suite_sha256'], policies['handoff_plan'],
        policies['handoff_plan_sha256'], inputs, pins['suite_review_sha256'],
        hi['declarations'], hi['declarations_sha256'], evidence, hi['as_of'], confirmed=True)
    pins['handoff_review_sha256'] = op['handoff_review_sha256']
    report = combined.review(
        roots, frozen, prep, policies['evidence_handoff_plan'], policies['evidence_handoff_plan_sha256'],
        policies['evidence_policy'], policies['evidence_policy_sha256'],
        policies['handoff_plan'], policies['handoff_plan_sha256'],
        ri['relevance_inputs'], inputs, pins, hi, evidence, confirmed=True)
    ri['original_review_pins']['evidence_handoff_review_sha256'] = report['evidence_handoff_review_sha256']
    reviewed = delivery.review(*new, confirmed=True)
    return (*new, reviewed['delivery_handoff_review_sha256'])


def retained_snapshot(sid, args, options):
    original = queue.review(*args, **options, confirmed=True)
    pin = original['delivery_action_queue_sha256']
    common = {'queue_options': options, 'queue_pin': pin, 'confirmed': True}
    spec = intake.template(*args, **common)
    basis = {'specification': spec, 'specification_pin': ab.digest(spec), 'as_of': options['as_of']}
    reviewed = intake.review(*args, **basis, **common)
    bp = reviewed['feedback_intake_sha256']
    report = worklist.review(*args, mode='intake', basis=basis, basis_pin=bp, **common)
    return {
        'snapshot_id': sid, 'as_of': options['as_of'], 'args': args,
        'queue_options': options, 'queue_pin': pin, 'mode': 'intake',
        'basis': basis, 'basis_pin': bp, 'worklist_pin': report['delivery_review_worklist_sha256'],
    }


def local_row(snapshot, tmp_path, suffix):
    args, q = snapshot['args'], snapshot['queue_options']
    roots, frozen, prep, policies, plan, plan_pin, ri, inputs, entries, evidence, dp = args
    def write(name, value):
        path = tmp_path / (suffix + '-' + name + '.json')
        collector.save(path, ws.json_bytes(value))
        return str(path.resolve())
    row = {
        'snapshot_id': snapshot['snapshot_id'], 'as_of': snapshot['as_of'],
        'mode': snapshot['mode'], 'queue_as_of': q['as_of'],
        'members': str(next(iter(roots.values())).parent.parent.resolve()),
        'suite': write('suite', frozen), 'policies': write('policies', policies),
        'delivery_plan': write('delivery-plan', plan), 'delivery_plan_sha256': plan_pin,
        'review_inputs': write('review-inputs', ri), 'operational_evidence': str(evidence.resolve()),
        'delivery_review_sha256': dp, 'action_template': write('action-template', q['original']),
        'action_template_sha256': q['original_pin'], 'declarations': write('declarations', q['declarations']),
        'declarations_sha256': q['declaration_pin'], 'submissions': str(q['submission_dir'].resolve()),
        'queue_sha256': snapshot['queue_pin'], 'feedback_basis_sha256': snapshot['basis_pin'],
        'worklist_sha256': snapshot['worklist_pin'],
        'intake_index': write('intake-index', snapshot['basis']['specification']),
        'intake_index_sha256': snapshot['basis']['specification_pin'],
        'history_index': None, 'history_spec': None, 'history_spec_sha256': None,
    }
    for k in ('enrollment_spec', 'evidence_spec', 'context_plan', 'request_plan', 'enrollment_plan', 'pins'):
        row[k] = write(k, prep[k])
    row.update({k: str(v.resolve()) for k, v in prep['paths'].items()})
    index = {eid: {k: str(v.resolve()) if k in ('exchange', 'returns') else write(eid + '-' + k, v)
                   for k, v in entry.items()} for eid, entry in entries.items()}
    row['closure_index'] = write('closure-index', index)
    return row


def test_actual_two_original_reviews_and_bundle(actual, tmp_path, capsys):
    args, original, actions, declarations, submissions, date = actual
    options = opts(actual)
    options.pop('confirmed')
    previous = retained_snapshot('previous', args, options)
    successor_args = revised_delivery(args, date + timedelta(days=1))
    template = queue.template(*successor_args, confirmed=True)
    dec = queue.declaration_template(template, template['action_template_sha256'])
    folder = tmp_path / 'successor-submissions'
    folder.mkdir(mode=0o700)
    next_options = {
        'original': template, 'original_pin': template['action_template_sha256'],
        'declarations': dec, 'declaration_pin': ab.digest(dec),
        'submission_dir': folder, 'as_of': (date + timedelta(days=3)).isoformat(),
    }
    successor = retained_snapshot('successor', successor_args, next_options)
    snapshots = [previous, successor]
    spec = continuity.specification(snapshots)
    spec_pin = ab.digest(spec)
    result = continuity.review(snapshots, spec, spec_pin, confirmed=True)
    assert result['retained_original_failure_count'] >= 1
    assert result['earlier_only_actions_with_retained_failure_or_adverse'] >= 1
    assert result['current_original_delivery_disposition'] != 'blocked'
    assert not result['execution_authorized']
    assert result['resolved_original_action_count'] == 0
    # Exercise local loader using the exact same original artifacts.
    for mid, value in args[7].items():
        collector.save(args[0][mid].parent / 'review.json', ws.json_bytes(value))
    index_path = tmp_path / 'continuity-index.json'
    collector.save(index_path, ws.json_bytes({
        'format': continuity.INDEX,
        'snapshots': [local_row(previous, tmp_path, 'old'), local_row(successor, tmp_path, 'new')]}))
    loaded, protected = continuity._load_index(index_path)
    assert continuity.specification(loaded) == spec
    assert protected
    target = tmp_path / 'continuity'
    spec_path = tmp_path / 'continuity-spec.json'
    collector.save(spec_path, ws.json_bytes(spec))
    flags = ['--snapshot-index', str(index_path), '--continuity-spec', str(spec_path),
             '--continuity-spec-sha256', spec_pin, '--bundle', str(target), '--confirm-local']
    assert continuity.main(['export', *flags]) == 0
    bundle_pin = capsys.readouterr().out.strip()
    assert ws.load_json(target / 'continuity.json') == result
    assert bundle_pin == ws.load_json(target / 'continuity-receipt.json')['delivery_review_continuity_bundle_sha256']
    # Fail before any original evidence can be overwritten.
    with pytest.raises(ValueError):
        continuity.export(snapshots, spec, spec_pin, submissions / 'nested', confirmed=True)
