"""Private action assignments cannot replace the original delivery decisions."""
import copy
from datetime import timedelta

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_action_queue as queue
from evals import task_context_pilot_handoff as handoff
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_handoff import freeze, complete, review
from test_task_context_pilot_input_lineage import chain, build
from test_task_context_pilot_context_evidence import approved
from test_task_context_pilot_enrollment import setup


@pytest.fixture
def actual(chain, tmp_path):
    args, _, _ = complete(freeze(chain, unknown=True), tmp_path, development=False, blocks=1,
                          blocked=(('provider_b', handoff.OBLIGATIONS[0]),))
    original = review(args)
    combined = (*args, original['delivery_handoff_review_sha256'])
    actions = queue.template(*combined, confirmed=True)
    declarations = queue.declaration_template(actions, actions['action_template_sha256'])
    submissions = tmp_path / 'submissions'
    submissions.mkdir(mode=0o700)
    date = handoff._date(actions['original_declared_review_date'])
    return combined, original, actions, declarations, submissions, date


def opts(actual):
    args, _, actions, declarations, submissions, date = actual
    return {'original': actions, 'original_pin': actions['action_template_sha256'],
            'declarations': declarations, 'declaration_pin': ab.digest(declarations),
            'submission_dir': submissions, 'as_of': (date + timedelta(days=2)).isoformat(),
            'confirmed': True}


def assigned(row, date, status='queued', submission=None):
    row.update(responsible_owner_id=row['responsible_owner_id'] or 'relevance_owner',
               reviewer_id=row['reviewer_id'] or 'separate_reviewer',
               due_date=(date + timedelta(days=1)).isoformat(), status=status)
    if submission is not None:
        row.update(submitted_date=date.isoformat(), submission_sha256=submission)
    return row


def test_exact_action_population_and_original_gate_retention(actual):
    args, original, actions, declarations, _, _ = actual
    assert actions['original_action_counts'] == original['action_counts']
    assert len(actions['actions']) == sum(original['action_counts'].values())
    assert len(set(r['action_id'] for r in actions['actions'])) == len(actions['actions'])
    assert {r['source'] for r in actions['actions']} == {
        'shared_relevance', 'member_operational', 'member_receipt_custody'}
    assert actions['actions'][0]['priority'] == 'known_failure_review'
    block = next(r for r in actions['actions'] if
                 r['original_action']['action'] == 'resolve_declared_operational_block')
    assert block['required_owner_id'] and block['required_reviewer_id']
    assert block['required_owner_id'] != block['required_reviewer_id']
    assert all(r['review_only'] for r in actions['actions'])
    result = queue.review(*args, **opts(actual))
    assert result['original_delivery_disposition'] == 'blocked'
    assert result['assignment_status_counts']['unassigned'] == len(declarations['rows'])
    assert result['resolved_original_action_count'] == 0
    assert not result['execution_authorized']
    assert result == queue.review(*args, **opts(actual))


def test_submitted_evidence_never_resolves_original_action(actual):
    args, _, actions, declarations, submissions, date = actual
    raw = b'Independent review requested; not a verified outcome.'
    pin = collector.sha(raw)
    collector.save(submissions / (pin + '.bin'), raw)
    assigned(declarations['rows'][0], date, 'review_submitted', pin)
    assigned(declarations['rows'][1], date, 'in_progress')
    result = queue.review(*args, **opts(actual))
    assert result['assignment_status_counts']['review_submitted'] == 1
    assert result['assignment_status_counts']['in_progress'] == 1
    assert result['declared_due_date_passed_count'] == 2
    assert result['resolved_original_action_count'] == 0
    assert result['original_delivery_disposition'] == 'blocked'
    assert result['retained_submission_inventory'] == [{'sha256': pin, 'bytes': len(raw)}]
    submitted = next(r for r in result['actions'] if r['status'] == 'review_submitted')
    assert submitted['submission_bytes_checked'] and not submitted['submission_content_verified']
    assert not submitted['original_action_resolved']
    assert not submitted['reviewer_identity_verified']
    (submissions / (pin + '.bin')).write_bytes(b'changed')
    with pytest.raises(ValueError):
        queue.review(*args, **opts(actual))


@pytest.mark.parametrize('which', ['missing', 'duplicate', 'extra_field', 'unknown_action',
                                  'resolved', 'owner', 'reviewer', 'same_person',
                                  'queued_without_deadline', 'unassigned_deadline',
                                  'past_deadline', 'future_submission', 'duplicate_evidence',
                                  'queued_evidence', 'invalid_pin', 'before_review'])
def test_invalid_assignment_population_or_state(actual, which):
    _, _, actions, original, _, date = actual
    value = copy.deepcopy(original)
    rows = value['rows']
    pinned = next(r for r in rows if r['responsible_owner_id'] and r['reviewer_id'])
    pin = 'a'*64
    as_of = (date + timedelta(days=2)).isoformat()
    if which == 'missing':
        rows.pop()
    elif which == 'duplicate':
        rows[0] = dict(rows[1])
    elif which == 'extra_field':
        rows[0]['approved'] = True
    elif which == 'unknown_action':
        rows[0]['action_id'] = '0'*64
    elif which == 'resolved':
        rows[0]['status'] = 'resolved'
    elif which == 'owner':
        pinned['responsible_owner_id'] = 'other_owner'
    elif which == 'reviewer':
        pinned['reviewer_id'] = 'other_reviewer'
    elif which == 'same_person':
        row = next(r for r in rows if r['responsible_owner_id'] is None)
        row.update(responsible_owner_id='same', reviewer_id='SAME')
    elif which == 'queued_without_deadline':
        rows[0]['status'] = 'queued'
    elif which == 'unassigned_deadline':
        rows[0]['due_date'] = date.isoformat()
    elif which == 'past_deadline':
        assigned(rows[0], date)
        rows[0]['due_date'] = (date - timedelta(days=1)).isoformat()
    elif which == 'future_submission':
        assigned(rows[0], date, 'review_submitted', pin)
        rows[0]['submitted_date'] = (date + timedelta(days=3)).isoformat()
    elif which == 'duplicate_evidence':
        assigned(rows[0], date, 'review_submitted', pin)
        assigned(rows[1], date, 'review_submitted', pin)
    elif which == 'queued_evidence':
        assigned(rows[0], date, 'queued', pin)
    elif which == 'invalid_pin':
        assigned(rows[0], date, 'review_submitted', 'x')
    else:
        as_of = (date - timedelta(days=1)).isoformat()
    with pytest.raises(ValueError):
        queue._assignments(actions, actions['action_template_sha256'], value, ab.digest(value), as_of)


def test_wrong_independent_pins_and_overlapping_submission_custody(actual):
    args = actual[0]
    bad = opts(actual)
    bad['original_pin'] = '0'*64
    with pytest.raises(ValueError):
        queue.review(*args, **bad)
    bad = opts(actual)
    bad['declaration_pin'] = '0'*64
    with pytest.raises(ValueError):
        queue.review(*args, **bad)
    bad = opts(actual)
    bad['submission_dir'] = args[9]
    with pytest.raises(ValueError):
        queue.review(*args, **bad)


def test_missing_or_unreferenced_submission_refused(actual):
    args, _, _, declarations, submissions, date = actual
    pin = collector.sha(b'unreferenced')
    collector.save(submissions / (pin + '.bin'), b'unreferenced')
    with pytest.raises(ValueError):
        queue.review(*args, **opts(actual))
    assigned(declarations['rows'][0], date, 'review_submitted', 'a'*64)
    with pytest.raises(ValueError):
        queue.review(*args, **opts(actual))


def test_cli_template_and_exact_review(actual, tmp_path, capsys):
    args, original, actions, declarations, submissions, date = actual
    roots, frozen, prep, policies, plan, plan_pin, ri, inputs, entries, evidence, delivery_pin = args
    def write(name, value):
        path = tmp_path / (name + '.json')
        collector.save(path, ws.json_bytes(value))
        return str(path)
    common = ['--members', str(next(iter(roots.values())).parent.parent),
              '--suite', write('suite', frozen), '--confirm-local']
    for name in ('enrollment_spec', 'evidence_spec', 'context_plan', 'request_plan',
                 'enrollment_plan', 'pins'):
        common.extend(('--' + name.replace('_', '-'), write(name, prep[name])))
    for name, path in prep['paths'].items():
        common.extend(('--' + name, str(path)))
    for mid, value in inputs.items():
        collector.save(roots[mid].parent / 'review.json', ws.json_bytes(value))
    index = {eid: {k: str(v) if k in ('exchange', 'returns') else write(eid + '-' + k, v)
                   for k, v in entry.items()} for eid, entry in entries.items()}
    flags = [*common, '--policies', write('policies', policies),
             '--delivery-plan', write('plan', plan), '--delivery-plan-sha256', plan_pin,
             '--review-inputs', write('review-inputs', ri), '--closure-index', write('index', index),
             '--operational-evidence', str(evidence), '--delivery-review-sha256', delivery_pin]
    target, dec = tmp_path / 'action-template.json', tmp_path / 'declaration-template.json'
    assert queue.main(['template', *flags, '--output', str(target), '--declaration-template', str(dec)]) == 0
    pin = capsys.readouterr().out.strip()
    assert pin == actions['action_template_sha256']
    assert ws.load_json(dec) == declarations
    report = tmp_path / 'queue.json'
    review_flags = [*flags, '--action-template', str(target), '--action-template-sha256', pin,
                    '--declarations', str(dec), '--declarations-sha256', ab.digest(declarations),
                    '--submissions', str(submissions), '--as-of', date.isoformat()]
    assert queue.main(['review', *review_flags, '--output', str(report)]) == 0
    rp = capsys.readouterr().out.strip()
    assert rp == ws.load_json(report)['delivery_action_queue_sha256']
    assert queue.main(['review', *review_flags, '--verify-report', str(report)]) == 0
    assert capsys.readouterr().out.strip() == rp
