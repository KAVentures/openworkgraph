"""Whole-return coordinator intake preserves absent and actual pending feedback."""
import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_action_feedback as feedback
from evals import task_context_pilot_delivery_action_queue as queue
from evals import task_context_pilot_delivery_feedback_intake as intake
from evals import task_context_pilot_delivery_feedback_return as returned
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_action_feedback import synthetic
from test_task_context_pilot_delivery_action_queue import actual, opts, assigned
from test_task_context_pilot_input_lineage import chain, build
from test_task_context_pilot_context_evidence import approved
from test_task_context_pilot_enrollment import setup


def index(original):
    pin = original['delivery_action_queue_sha256']
    spec = intake._template(original, pin)
    return pin, spec


def test_template_is_exact_and_does_not_invent_retained_returns():
    original = synthetic()
    pin, spec = index(original)
    assert spec['delivery_action_queue_sha256'] == pin
    assert len(spec['reviewers']) == 2
    assert all(r['packet_dir'] is None and r['return_dir'] is None
               and r['return_sha256'] is None for r in spec['reviewers'])
    packets, entries = intake._index(original, pin, spec, ab.digest(spec))
    assert set(packets) == set(entries) == {'reviewer_a', 'reviewer_b'}


@pytest.mark.parametrize('which', ['missing', 'duplicate', 'unknown', 'packet_pin',
                                  'index_pin', 'queue_pin', 'extra_field',
                                  'return_without_pin', 'pin_without_return',
                                  'return_without_packet', 'invalid_return_pin'])
def test_invalid_intake_index(which):
    original = synthetic()
    pin, spec = index(original)
    rows = spec['reviewers']
    if which == 'missing':
        rows.pop()
    elif which == 'duplicate':
        rows[1] = dict(rows[0])
    elif which == 'unknown':
        rows[0]['declared_reviewer_id'] = 'other'
    elif which == 'packet_pin':
        rows[0]['packet_sha256'] = '0'*64
    elif which == 'queue_pin':
        spec['delivery_action_queue_sha256'] = '0'*64
    elif which == 'extra_field':
        rows[0]['approved'] = True
    elif which == 'return_without_pin':
        rows[0]['return_dir'] = '/example'
    elif which == 'pin_without_return':
        rows[0]['return_sha256'] = 'a'*64
    elif which == 'return_without_packet':
        rows[0].update(return_dir='/example', return_sha256='a'*64)
    elif which == 'invalid_return_pin':
        rows[0].update(packet_dir='/packet', return_dir='/example', return_sha256='bad')
    spec_pin = '0'*64 if which == 'index_pin' else ab.digest(spec)
    with pytest.raises(ValueError):
        intake._index(original, pin, spec, spec_pin)


@pytest.fixture
def local(tmp_path):
    original = synthetic()
    pin, spec = index(original)
    submissions = tmp_path / 'original'
    submissions.mkdir(mode=0o700)
    for i in range(3):
        raw = f'submission {i}'.encode()
        collector.save(submissions / (collector.sha(raw) + '.bin'), raw)
    return original, pin, spec, submissions


def collect(local, as_of='2026-01-06'):
    original, pin, spec, submissions = local
    return intake._collect(original, pin, spec, ab.digest(spec), submissions,
                           [submissions], as_of)


def packet_fixture(local, tmp_path, i):
    original, pin, spec, submissions = local
    row = spec['reviewers'][i]
    packet = feedback._packets(original, pin)[row['declared_reviewer_id']]
    directory = tmp_path / f'packet-{i}'
    directory.mkdir(mode=0o700)
    docs = directory / 'submissions'
    docs.mkdir(mode=0o700)
    collector.save(directory / 'packet.json', ws.json_bytes(packet))
    collector.save(directory / 'feedback-template.json',
                   ws.json_bytes(feedback.feedback_template(packet)))
    for name, raw in feedback._packet_bytes(packet, submissions).items():
        collector.save(docs / name, raw)
    row['packet_dir'] = str(directory.resolve())
    return row, packet, directory


def return_fixture(local, tmp_path, i, state='declared_supported', note=None):
    row, packet, directory = packet_fixture(local, tmp_path, i)
    spec = returned.specification(packet)
    notes = tmp_path / f'notes-{i}'
    notes.mkdir(mode=0o700)
    if state != 'pending':
        spec['rows'][0].update(state=state, review_date='2026-01-05')
        collector.save(notes / (spec['rows'][0]['action_id'] + '.bin'),
                       note if note is not None else f'Reviewer {i} note'.encode())
    target = tmp_path / f'return-{i}'
    args = directory, row['packet_sha256'], spec, notes, '2026-01-06'
    preview = returned.preview(*args, confirmed=True)
    receipt = returned.build(*args, preview['feedback_return_sha256'], target, confirmed=True)
    row.update(return_dir=str(target.resolve()), return_sha256=receipt['feedback_return_sha256'])
    return target


def test_absent_packets_and_returns_are_not_synthetic_feedback(local):
    reviewers, actions, entries = collect(local)
    assert not entries and len(actions) == 3
    assert all(r['state'] == 'return_absent' and not r['packet_retained'] for r in actions)
    assert all(not r['return_present'] for r in reviewers)
    assert all(r['feedback_sha256'] is None for r in reviewers)


def test_partial_return_and_explicit_pending_are_distinct(local, tmp_path):
    return_fixture(local, tmp_path, 0)
    packet_fixture(local, tmp_path, 1)
    reviewers, rows, entries = collect(local)
    assert {r['state'] for r in rows} == {'declared_supported', 'pending', 'return_absent'}
    assert len(entries) == 1
    assert reviewers[1]['packet_retained'] and not reviewers[1]['return_present']
    assert all(not r['original_action_resolved'] for r in rows)
    assert collect(local) == (reviewers, rows, entries)


@pytest.mark.parametrize('which', ['changed_note', 'changed_receipt', 'changed_packet',
                                  'wrong_return_pin', 'future_return', 'overlap',
                                  'relative_path', 'cross_reviewer_note'])
def test_refuse_changed_or_overlapping_whole_return(local, tmp_path, which):
    target = return_fixture(local, tmp_path, 0, note=b'first note')
    row = local[2]['reviewers'][0]
    as_of = '2026-01-06'
    if which == 'changed_note':
        next((target / 'notes').iterdir()).write_bytes(b'changed')
    elif which == 'changed_receipt':
        (target / 'return-receipt.json').write_bytes(b'{}')
    elif which == 'changed_packet':
        (tmp_path / 'packet-0' / 'packet.json').write_bytes(b'{}')
    elif which == 'wrong_return_pin':
        row['return_sha256'] = '0'*64
    elif which == 'future_return':
        as_of = '2026-01-05'
    elif which == 'overlap':
        row['return_dir'] = row['packet_dir']
    elif which == 'relative_path':
        row['return_dir'] = 'return-0'
    else:
        return_fixture(local, tmp_path, 1, note=b'first note')
    with pytest.raises((ValueError, KeyError, OSError)):
        collect(local, as_of)


def test_recompute_actual_queue_then_original_complete_feedback(actual, tmp_path):
    args, original, actions, declarations, submissions, date = actual
    for i, row in enumerate(declarations['rows'][:2]):
        raw = f'Retained actual submission {i}'.encode()
        pin = collector.sha(raw)
        collector.save(submissions / (pin + '.bin'), raw)
        assigned(row, date, 'review_submitted', pin)
    options = opts(actual)
    options.pop('confirmed')
    original_queue = queue.review(*args, **options, confirmed=True)
    pin = original_queue['delivery_action_queue_sha256']
    common = {'queue_options': options, 'queue_pin': pin, 'confirmed': True}
    spec = intake.template(*args, **common)
    def inspect():
        return intake.review(*args, specification=spec, specification_pin=ab.digest(spec),
                             as_of=options['as_of'], **common)
    absent = inspect()
    assert absent['feedback_state_counts']['return_absent'] == 2
    assert absent['original_complete_feedback_review_sha256'] is None
    for i, row in enumerate(spec['reviewers']):
        directory = tmp_path / f'actual-packet-{i}'
        packet = feedback.export(*args, reviewer_id=row['declared_reviewer_id'],
                                 destination=directory, **common)
        local_spec = returned.specification(packet)
        notes = tmp_path / f'actual-notes-{i}'
        notes.mkdir(mode=0o700)
        for j, action in enumerate(local_spec['rows']):
            action.update(state='declared_blocked', review_date=options['as_of'])
            collector.save(notes / (action['action_id'] + '.bin'), f'Block note {i}/{j}'.encode())
        target = tmp_path / f'actual-return-{i}'
        local_args = directory, row['packet_sha256'], local_spec, notes, options['as_of']
        preview = returned.preview(*local_args, confirmed=True)
        receipt = returned.build(*local_args, preview['feedback_return_sha256'], target, confirmed=True)
        row.update(packet_dir=str(directory.resolve()), return_dir=str(target.resolve()),
                   return_sha256=receipt['feedback_return_sha256'])
    result = inspect()
    assert result['original_complete_feedback_review_recomputed']
    assert ab.pin(result['original_complete_feedback_review_sha256'])
    assert result['all_expected_returns_retained']
    assert result['feedback_state_counts']['declared_blocked'] == 2
    assert result['original_delivery_disposition'] == 'blocked'
    assert result['resolved_original_action_count'] == 0
    assert not result['execution_authorized']
