"""Historical feedback retains adverse declarations and exact original custody."""
import copy
from datetime import timedelta

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_action_feedback as feedback
from evals import task_context_pilot_delivery_action_queue as queue
from evals import task_context_pilot_delivery_feedback_history as history
from evals import task_context_pilot_delivery_feedback_intake as intake
from evals import task_context_pilot_delivery_feedback_return as returned
from test_task_context_pilot_delivery_feedback_intake import local, collect, return_fixture
from test_task_context_pilot_delivery_action_queue import actual, opts, assigned
from test_task_context_pilot_input_lineage import chain, build
from test_task_context_pilot_context_evidence import approved
from test_task_context_pilot_enrollment import setup


def snapshot(local, sid, date):
    original, pin, spec, submissions = local
    reviewers, actions, _ = collect(local, date)
    counts = dict.fromkeys(intake.STATES, 0)
    for row in actions:
        counts[row['state']] += 1
    spec = copy.deepcopy(spec)
    report = queue._digest({
        'format': intake.FORMAT, 'delivery_action_queue_sha256': pin,
        'delivery_handoff_review_sha256': original['delivery_handoff_review_sha256'],
        'intake_index_sha256': ab.digest(spec), 'declared_as_of_date': date,
        'original_delivery_disposition': original['original_delivery_disposition'],
        'original_action_count': original['original_action_count'],
        'unsubmitted_action_count': original['original_action_count'] - len(actions),
        'submitted_action_count': len(actions), 'feedback_rows': actions,
        'feedback_state_counts': counts, 'reviewers': reviewers,
        'absent_return_count': sum(not r['return_present'] for r in reviewers),
        'all_expected_returns_retained': all(r['return_present'] for r in reviewers),
        'original_decisions_overridden': False, 'resolved_original_action_count': 0,
        'execution_authorized': False,
    }, 'feedback_intake_sha256')
    return {'snapshot_id': sid, 'as_of': date, 'intake_index_sha256': ab.digest(spec),
            'feedback_intake_sha256': report['feedback_intake_sha256'],
            'specification': spec}, report


def project(pin, pairs):
    snapshots, reports = map(list, zip(*pairs))
    spec = history.specification(pin, snapshots)
    return history._project(pin, spec, ab.digest(spec), reports)


def test_absent_then_adverse_then_withdrawn_retains_original_block(local, tmp_path):
    pin = local[1]
    first = snapshot(local, 'initial', '2026-01-04')
    return_fixture(local, tmp_path, 0, 'declared_blocked')
    second = snapshot(local, 'returned', '2026-01-06')
    local[2]['reviewers'][0].update(return_dir=None, return_sha256=None)
    third = snapshot(local, 'withdrawn', '2026-01-07')
    result = project(pin, [first, second, third])
    assert result['current_feedback_state_counts']['return_absent'] == 3
    assert result['actions_with_retained_blocked_feedback'] == 1
    assert result['actions_with_adverse_feedback_no_longer_current'] == 1
    assert result['actions_with_return_withdrawal'] == 2
    blocked = next(r for r in result['action_histories'] if r['historical_blocked_feedback_present'])
    assert [r['state'] for r in blocked['observations']] == [
        'return_absent', 'declared_blocked', 'return_absent']
    assert blocked['review_actions'] == [
        'independently_review_retained_adverse_feedback',
        'investigate_withdrawn_or_missing_return', 'obtain_actual_return']
    assert result['original_delivery_disposition'] == 'blocked'
    assert result['resolved_original_action_count'] == 0
    assert not result['execution_authorized']


def test_unchanged_return_not_counted_as_withdrawal(local, tmp_path):
    return_fixture(local, tmp_path, 0, 'needs_changes')
    first = snapshot(local, 'first', '2026-01-06')
    second = snapshot(local, 'later', '2026-01-07')
    result = project(local[1], [first, second])
    assert result['actions_with_retained_adverse_feedback'] == 1
    assert result['actions_with_return_withdrawal'] == 0
    assert all(r['observations'][1]['transition'] == 'unchanged'
               for r in result['action_histories'])


def test_later_supported_does_not_resolve_historical_adverse(local, tmp_path):
    return_fixture(local, tmp_path, 0, 'declared_blocked')
    first = snapshot(local, 'blocked', '2026-01-06')
    row = local[2]['reviewers'][0]
    directory = tmp_path / 'packet-0'
    packet = returned.open_packet(directory, row['packet_sha256'])
    spec = returned.specification(packet)
    spec['rows'][0].update(state='declared_supported', review_date='2026-01-07')
    notes = tmp_path / 'new-notes'
    notes.mkdir(mode=0o700)
    collector.save(notes / (spec['rows'][0]['action_id'] + '.bin'), b'New declared support')
    target = tmp_path / 'new-return'
    args = directory, row['packet_sha256'], spec, notes, '2026-01-07'
    preview = returned.preview(*args, confirmed=True)
    receipt = returned.build(*args, preview['feedback_return_sha256'], target, confirmed=True)
    row.update(return_dir=str(target.resolve()), return_sha256=receipt['feedback_return_sha256'])
    second = snapshot(local, 'supported', '2026-01-07')
    result = project(local[1], [first, second])
    changed = next(r for r in result['action_histories'] if r['historical_blocked_feedback_present'])
    assert changed['current_state'] == 'declared_supported'
    assert changed['adverse_feedback_no_longer_current']
    assert changed['observations'][1]['transition'] == 'declared_feedback_changed'
    assert 'independently_review_retained_adverse_feedback' in changed['review_actions']
    assert not changed['original_action_resolved']


@pytest.mark.parametrize('which', ['duplicate_id', 'same_date', 'reverse_date',
                                  'index_pin', 'report_pin', 'queue', 'too_few',
                                  'extra_field'])
def test_invalid_history_specification(local, which):
    a, _ = snapshot(local, 'first', '2026-01-04')
    b, _ = snapshot(local, 'second', '2026-01-05')
    rows = [a, b]
    if which == 'duplicate_id':
        b['snapshot_id'] = 'FIRST'
    elif which == 'same_date':
        b['as_of'] = a['as_of']
    elif which == 'reverse_date':
        rows.reverse()
    elif which == 'index_pin':
        b['intake_index_sha256'] = '0'*64
    elif which == 'report_pin':
        b['feedback_intake_sha256'] = 'invalid'
    elif which == 'queue':
        b['specification']['delivery_action_queue_sha256'] = '0'*64
        b['intake_index_sha256'] = ab.digest(b['specification'])
    elif which == 'too_few':
        rows.pop()
    else:
        b['approved'] = True
    with pytest.raises(ValueError):
        history.specification(local[1], rows)


@pytest.mark.parametrize('which', ['changed_basis', 'missing_action', 'changed_disposition',
                                  'execution_authorized', 'wrong_report_pin'])
def test_invalid_original_report_projection(local, which):
    a, first = snapshot(local, 'first', '2026-01-04')
    b, second = snapshot(local, 'second', '2026-01-05')
    if which == 'changed_basis':
        second['feedback_rows'][0]['responsible_owner_id'] = 'other_owner'
    elif which == 'missing_action':
        second['feedback_rows'].pop()
        second['submitted_action_count'] -= 1
        second['unsubmitted_action_count'] += 1
        second['feedback_state_counts']['return_absent'] -= 1
    elif which == 'changed_disposition':
        second['original_delivery_disposition'] = 'independent_implementation_review_required'
    elif which == 'execution_authorized':
        second['execution_authorized'] = True
    if which != 'wrong_report_pin':
        second = queue._digest({k: v for k, v in second.items() if k != 'feedback_intake_sha256'},
                               'feedback_intake_sha256')
        b['feedback_intake_sha256'] = second['feedback_intake_sha256']
    else:
        b['feedback_intake_sha256'] = '0'*64
    with pytest.raises(ValueError):
        project(local[1], [(a, first), (b, second)])


def test_exact_original_intake_history_recomputed(actual, tmp_path):
    args, original, actions, declarations, submissions, date = actual
    raw = b'Actual submitted evidence, not original gate resolution'
    doc = collector.sha(raw)
    collector.save(submissions / (doc + '.bin'), raw)
    assigned(declarations['rows'][0], date, 'review_submitted', doc)
    options = opts(actual)
    options.pop('confirmed')
    original_queue = queue.review(*args, **options, confirmed=True)
    pin = original_queue['delivery_action_queue_sha256']
    common = {'queue_options': options, 'queue_pin': pin, 'confirmed': True}
    spec = intake.template(*args, **common)
    snapshots = []
    def retain(sid, date):
        saved = copy.deepcopy(spec)
        ip = ab.digest(saved)
        report = intake.review(*args, specification=saved, specification_pin=ip,
                               as_of=date, **common)
        snapshots.append({'snapshot_id': sid, 'as_of': date, 'intake_index_sha256': ip,
                          'feedback_intake_sha256': report['feedback_intake_sha256'],
                          'specification': saved})
    retain('initial', options['as_of'])
    row = spec['reviewers'][0]
    directory = tmp_path / 'actual-packet'
    packet = feedback.export(*args, reviewer_id=row['declared_reviewer_id'],
                             destination=directory, **common)
    local_spec = returned.specification(packet)
    next_date = (date + timedelta(days=3)).isoformat()
    local_spec['rows'][0].update(state='declared_blocked', review_date=next_date)
    notes = tmp_path / 'actual-notes'
    notes.mkdir(mode=0o700)
    collector.save(notes / (local_spec['rows'][0]['action_id'] + '.bin'), b'Blocking concern')
    target = tmp_path / 'actual-return'
    local_args = directory, row['packet_sha256'], local_spec, notes, next_date
    preview = returned.preview(*local_args, confirmed=True)
    receipt = returned.build(*local_args, preview['feedback_return_sha256'], target, confirmed=True)
    row.update(packet_dir=str(directory.resolve()), return_dir=str(target.resolve()),
               return_sha256=receipt['feedback_return_sha256'])
    retain('blocked', next_date)
    frozen = history.specification(pin, snapshots)
    result = history.review(*args, snapshots=snapshots, spec=frozen,
                            spec_pin=ab.digest(frozen), **common)
    assert result['actions_with_retained_blocked_feedback'] == 1
    assert result['current_feedback_state_counts']['declared_blocked'] == 1
    assert result['resolved_original_action_count'] == 0
    assert not result['execution_authorized']
