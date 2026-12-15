"""Reviewer packets isolate assigned submissions and preserve original blockers."""
import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_action_feedback as feedback
from evals import task_context_pilot_delivery_action_queue as queue
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_action_queue import actual, opts, assigned
from test_task_context_pilot_input_lineage import chain, build
from test_task_context_pilot_context_evidence import approved
from test_task_context_pilot_enrollment import setup


def synthetic():
    actions = []
    inventory = []
    for i, reviewer in enumerate(('reviewer_a', 'reviewer_b', 'reviewer_a')):
        pin = collector.sha(f'submission {i}'.encode())
        actions.append({
            'action_id': ab.digest({'index': i}),
            'status': 'review_submitted', 'reviewer_id': reviewer,
            'responsible_owner_id': 'owner', 'submission_sha256': pin,
            'submission_bytes_checked': True, 'original_action_resolved': False,
            'original_action': {'action': 'review_missing_required_attempt'},
            'priority': 'missing_evidence_review', 'due_date': '2026-01-03',
            'submitted_date': '2026-01-02',
        })
        inventory.append({'sha256': pin, 'bytes': len(f'submission {i}')})
    return queue._digest({
        'format': queue.FORMAT, 'original_reviews_recomputed': True,
        'original_decisions_overridden': False, 'execution_authorized': False,
        'resolved_original_action_count': 0, 'actions': actions,
        'original_action_count': len(actions), 'submitted_for_review_count': len(actions),
        'retained_submission_inventory': inventory, 'declared_as_of_date': '2026-01-04',
        'original_delivery_disposition': 'blocked', 'delivery_handoff_review_sha256': 'a'*64,
    }, 'delivery_action_queue_sha256')


def rehash(value):
    return queue._digest({k: v for k, v in value.items() if k != 'delivery_action_queue_sha256'},
                         'delivery_action_queue_sha256')


def packets(value=None):
    value = synthetic() if value is None else value
    return feedback._packets(value, value['delivery_action_queue_sha256'])


def test_packet_only_contains_assigned_submissions():
    result = packets()
    assert set(result) == {'reviewer_a', 'reviewer_b'}
    assert len(result['reviewer_a']['actions']) == 2
    assert len(result['reviewer_b']['actions']) == 1
    assert 'reviewer_b' not in str(result['reviewer_a'])
    a = {r['submission_sha256'] for r in result['reviewer_a']['actions']}
    b = {r['submission_sha256'] for r in result['reviewer_b']['actions']}
    assert a.isdisjoint(b)
    assert all(not p['execution_authorized'] for p in result.values())
    assert result == packets()


@pytest.mark.parametrize('which', ['pin', 'same_person', 'case_alias', 'duplicate_action',
                                  'duplicate_submission', 'missing_inventory', 'resolved',
                                  'incorrect_count', 'unchecked_bytes'])
def test_invalid_original_submitted_population(which):
    value = synthetic()
    actions = value['actions']
    if which == 'pin':
        value['delivery_action_queue_sha256'] = '0'*64
        with pytest.raises(ValueError):
            packets(value)
        return
    if which == 'same_person':
        actions[0]['responsible_owner_id'] = 'REVIEWER_A'
    elif which == 'case_alias':
        actions[1]['reviewer_id'] = 'REVIEWER_A'
    elif which == 'duplicate_action':
        actions[1]['action_id'] = actions[0]['action_id']
    elif which == 'duplicate_submission':
        actions[1]['submission_sha256'] = actions[0]['submission_sha256']
    elif which == 'missing_inventory':
        value['retained_submission_inventory'].pop()
    elif which == 'resolved':
        actions[0]['original_action_resolved'] = True
    elif which == 'incorrect_count':
        value['submitted_for_review_count'] = 1
    else:
        actions[0]['submission_bytes_checked'] = False
    with pytest.raises(ValueError):
        packets(rehash(value))


@pytest.mark.parametrize('state', feedback.STATES)
def test_feedback_is_not_original_gate_resolution(state):
    packet = packets()['reviewer_a']
    value = feedback.feedback_template(packet)
    if state != 'pending':
        value['rows'][0].update(state=state, review_date='2026-01-05', note_sha256='a'*64)
    rows, pins = feedback._feedback(packet, value, ab.digest(value), '2026-01-06')
    assert sum(r['state'] == state for r in rows) == (2 if state == 'pending' else 1)
    assert pins == (set() if state == 'pending' else {'a'*64})
    assert all(not r['original_action_resolved'] for r in rows)
    assert all(not r['reviewer_identity_verified'] for r in rows)


@pytest.mark.parametrize('which', ['wrong_reviewer', 'wrong_packet', 'missing', 'duplicate',
                                  'foreign_action', 'approved', 'pending_note', 'future',
                                  'before_submission', 'missing_note', 'duplicate_note',
                                  'before_queue', 'wrong_digest'])
def test_invalid_feedback_declarations(which):
    packet = packets()['reviewer_a']
    value = feedback.feedback_template(packet)
    rows = value['rows']
    as_of = '2026-01-06'
    if which == 'wrong_reviewer':
        value['declared_reviewer_id'] = 'reviewer_b'
    elif which == 'wrong_packet':
        value['reviewer_packet_sha256'] = '0'*64
    elif which == 'missing':
        rows.pop()
    elif which == 'duplicate':
        rows[1] = dict(rows[0])
    elif which == 'foreign_action':
        rows[0]['action_id'] = packets()['reviewer_b']['actions'][0]['action_id']
    elif which == 'approved':
        rows[0]['state'] = 'approved'
    elif which == 'pending_note':
        rows[0]['note_sha256'] = 'a'*64
    elif which == 'before_queue':
        as_of = '2026-01-03'
    elif which != 'wrong_digest':
        rows[0].update(state='declared_supported', review_date='2026-01-05', note_sha256='a'*64)
        if which == 'future':
            rows[0]['review_date'] = '2026-01-07'
        elif which == 'before_submission':
            rows[0]['review_date'] = '2026-01-01'
        elif which == 'missing_note':
            rows[0]['note_sha256'] = None
        else:
            rows[1].update(state='declared_blocked', review_date='2026-01-05', note_sha256='a'*64)
    pin = '0'*64 if which == 'wrong_digest' else ab.digest(value)
    with pytest.raises(ValueError):
        feedback._feedback(packet, value, pin, as_of)


def test_exact_local_packet_files_and_no_extra_bytes(tmp_path):
    packet = packets()['reviewer_a']
    original = tmp_path / 'original'
    original.mkdir(mode=0o700)
    for i in range(3):
        raw = f'submission {i}'.encode()
        collector.save(original / (collector.sha(raw) + '.bin'), raw)
    dest = tmp_path / 'packet'
    dest.mkdir(mode=0o700)
    docs = dest / 'submissions'
    docs.mkdir(mode=0o700)
    collector.save(dest / 'packet.json', ws.json_bytes(packet))
    collector.save(dest / 'feedback-template.json', ws.json_bytes(feedback.feedback_template(packet)))
    for name, raw in feedback._packet_bytes(packet, original).items():
        collector.save(docs / name, raw)
    feedback._verify_packet(dest, packet, original)
    extra = docs / (packets()['reviewer_b']['actions'][0]['submission_sha256'] + '.bin')
    collector.save(extra, b'unassigned')
    with pytest.raises(ValueError):
        feedback._verify_packet(dest, packet, original)
    extra.unlink()
    next(docs.iterdir()).write_bytes(b'tampered')
    with pytest.raises(ValueError):
        feedback._verify_packet(dest, packet, original)


def test_actual_queue_recomputed_and_feedback_retains_blocker(actual, tmp_path):
    args, original, actions, declarations, submissions, date = actual
    for i, row in enumerate(declarations['rows'][:2]):
        raw = f'Actual independently retained submission {i}'.encode()
        pin = collector.sha(raw)
        collector.save(submissions / (pin + '.bin'), raw)
        assigned(row, date, 'review_submitted', pin)
    options = opts(actual)
    options.pop('confirmed')
    original_queue = queue.review(*args, **options, confirmed=True)
    pin = original_queue['delivery_action_queue_sha256']
    common = {'queue_options': options, 'queue_pin': pin, 'confirmed': True}
    entries = {}
    for i, (reviewer, expected) in enumerate(feedback._packets(original_queue, pin).items()):
        target = tmp_path / f'reviewer-{i}'
        packet = feedback.export(*args, reviewer_id=reviewer, destination=target, **common)
        assert packet == expected
        assert feedback.verify_packet(*args, reviewer_id=reviewer, directory=target,
                                      packet_pin=packet['reviewer_packet_sha256'], **common) == packet
        declared = feedback.feedback_template(packet)
        notes = tmp_path / f'notes-{i}'
        notes.mkdir(mode=0o700)
        for j, row in enumerate(declared['rows']):
            raw = f'Reviewer note {i}/{j}'.encode()
            note_pin = collector.sha(raw)
            collector.save(notes / (note_pin + '.bin'), raw)
            row.update(state='declared_supported', review_date=options['as_of'], note_sha256=note_pin)
        entries[reviewer] = {
            'packet_dir': target, 'packet_sha256': packet['reviewer_packet_sha256'],
            'feedback': declared, 'feedback_sha256': ab.digest(declared), 'notes_dir': notes,
        }
    result = feedback.review(*args, entries=entries, as_of=options['as_of'], **common)
    assert result['feedback_state_counts']['declared_supported'] == 2
    assert result['original_delivery_disposition'] == 'blocked'
    assert result['resolved_original_action_count'] == 0
    assert result['unsubmitted_action_count'] == len(actions['actions']) - 2
    assert not result['execution_authorized']
    bad = dict(entries)
    bad.pop(next(iter(bad)))
    with pytest.raises(ValueError):
        feedback.review(*args, entries=bad, as_of=options['as_of'], **common)
