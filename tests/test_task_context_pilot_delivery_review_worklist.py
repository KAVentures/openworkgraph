"""The combined worklist retains all original review obligations."""
import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_delivery_action_queue as queue
from evals import task_context_pilot_delivery_feedback_history as history
from evals import task_context_pilot_delivery_feedback_intake as intake
from evals import task_context_pilot_delivery_review_worklist as worklist
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_feedback_intake import local, return_fixture
from test_task_context_pilot_delivery_feedback_history import snapshot
from test_task_context_pilot_delivery_action_queue import actual, opts, assigned
from test_task_context_pilot_input_lineage import chain, build
from test_task_context_pilot_context_evidence import approved
from test_task_context_pilot_enrollment import setup


def digest(value, field):
    return queue._digest({k: v for k, v in value.items() if k != field}, field)


def expanded(local):
    original, _, spec, submissions = local
    # Add original assignment fields and three not-yet-submitted actions.
    for i, row in enumerate(original['actions']):
        row.update(member_id='sensitive-member', source='member_receipt_custody',
                   review_only=True)
    for i, status in enumerate(queue.STATUSES[:3]):
        original['actions'].append({
            'action_id': ab.digest({'new': i}), 'status': status,
            'source': 'shared_relevance', 'member_id': None,
            'original_action': {'action': 'review_failed_relevance_gate', 'private': 'private-context'},
            'priority': 'known_failure_review', 'review_only': True,
            'original_action_resolved': False, 'responsible_owner_id': 'secret-owner' if i else None,
            'reviewer_id': 'secret-reviewer' if i else None,
            'due_date': ('2026-01-06' if i == 1 else '2026-01-08') if i else None,
            'submitted_date': None, 'submission_sha256': None,
        })
    original['original_action_count'] = len(original['actions'])
    original['assignment_status_counts'] = dict.fromkeys(queue.STATUSES, 0)
    original['original_action_counts'] = dict.fromkeys(queue.ACTIONS, 0)
    for row in original['actions']:
        original['assignment_status_counts'][row['status']] += 1
        original['original_action_counts'][row['original_action']['action']] += 1
    original = digest(original, 'delivery_action_queue_sha256')
    pin = original['delivery_action_queue_sha256']
    return original, pin, intake._template(original, pin), submissions


def project(local, report, mode='intake'):
    original, pin, _, _ = local
    field = 'feedback_intake_sha256' if mode == 'intake' else 'feedback_intake_history_sha256'
    return worklist._project(original, pin, report, report[field], mode)


def test_combined_worklist_preserves_every_original_assignment(local, tmp_path):
    local = expanded(local)
    return_fixture(local, tmp_path, 0, 'declared_blocked')
    _, report = snapshot(local, 'current', '2026-01-06')
    result = project(local, report)
    assert result['original_action_count'] == 6
    assert result['feedback_state_counts'] == {
        'not_submitted': 3, 'return_absent': 1, 'pending': 1,
        'needs_changes': 0, 'declared_supported': 0, 'declared_blocked': 1}
    assert result['due_state_counts'] == {'not_assigned': 1, 'future': 1, 'today': 1, 'passed': 3}
    assert result['actions'][0]['historical_blocked_feedback_present']
    assert result['original_delivery_disposition'] == 'blocked'
    assert result['resolved_original_action_count'] == 0
    assert not result['execution_authorized']
    assert all(r['next_review_actions'] and not r['original_action_resolved'] for r in result['actions'])
    assert result['next_review_action_counts']['assign_owner_reviewer_and_due_date'] == 1
    assert result['next_review_action_counts']['obtain_actual_return'] == 1
    html = worklist.render_html(result).decode()
    for secret in ('sensitive-member', 'secret-owner', 'secret-reviewer',
                   'reviewer_a', 'reviewer_b', 'private-context'):
        assert secret not in html
    assert all(r['action_id'] not in html for r in result['actions'])
    assert 'No deployment approval' in html and '<script' not in html
    assert 'https://' not in html and 'http://' not in html


def test_history_preserves_prior_block_when_return_absent(local, tmp_path):
    local = expanded(local)
    return_fixture(local, tmp_path, 0, 'declared_blocked')
    a, first = snapshot(local, 'first', '2026-01-06')
    local[2]['reviewers'][0].update(return_dir=None, return_sha256=None)
    b, second = snapshot(local, 'later', '2026-01-07')
    spec = history.specification(local[1], [a, b])
    report = history._project(local[1], spec, ab.digest(spec), [first, second])
    result = project(local, report, 'history')
    row = result['actions'][0]
    assert row['feedback_state'] == 'return_absent'
    assert row['historical_blocked_feedback_present']
    assert row['adverse_feedback_no_longer_current']
    assert row['next_review_actions'] == [
        'independently_review_retained_adverse_feedback',
        'investigate_withdrawn_or_missing_return', 'obtain_actual_return']
    assert result['historical_adverse_no_longer_current_count'] == 1
    assert result['feedback_basis'] == 'history'


@pytest.mark.parametrize('which', ['pin', 'basis', 'population', 'assignment_count',
                                  'type_count', 'original_disposition', 'resolution', 'authorization'])
def test_inconsistent_original_report_refused(local, which):
    local = expanded(local)
    original, pin, _, _ = local
    _, report = snapshot(local, 'current', '2026-01-06')
    if which == 'pin':
        with pytest.raises(ValueError):
            worklist._project(original, pin, report, '0'*64, 'intake')
        return
    if which == 'basis':
        report['feedback_rows'][0]['responsible_owner_id'] = 'another'
    elif which == 'population':
        report['feedback_rows'][0]['action_id'] = '0'*64
    elif which == 'assignment_count':
        original['assignment_status_counts']['queued'] += 1
    elif which == 'type_count':
        original['original_action_counts']['review_failed_relevance_gate'] += 1
    elif which == 'original_disposition':
        report['original_delivery_disposition'] = 'independent_implementation_review_required'
    elif which == 'resolution':
        report['resolved_original_action_count'] = 1
    else:
        report['execution_authorized'] = True
    original = digest(original, 'delivery_action_queue_sha256')
    pin = original['delivery_action_queue_sha256']
    report['delivery_action_queue_sha256'] = pin
    report = digest(report, 'feedback_intake_sha256')
    with pytest.raises(ValueError):
        worklist._project(original, pin, report, report['feedback_intake_sha256'], 'intake')


def test_actual_queue_intake_bundle_and_verification(actual, tmp_path):
    args, original, actions, declarations, submissions, date = actual
    raw = b'Actual submission'
    doc = collector.sha(raw)
    collector.save(submissions / (doc + '.bin'), raw)
    assigned(declarations['rows'][0], date, 'review_submitted', doc)
    options = opts(actual)
    options.pop('confirmed')
    original_queue = queue.review(*args, **options, confirmed=True)
    pin = original_queue['delivery_action_queue_sha256']
    common = {'queue_options': options, 'queue_pin': pin, 'confirmed': True}
    spec = intake.template(*args, **common)
    basis = {'specification': spec, 'specification_pin': ab.digest(spec),
             'as_of': options['as_of']}
    report = intake.review(*args, **basis, **common)
    target = tmp_path / 'worklist'
    kwargs = {**common, 'mode': 'intake', 'basis': basis,
              'basis_pin': report['feedback_intake_sha256'], 'destination': target}
    receipt = worklist.export(*args, **kwargs)
    saved = ws.load_json(target / 'worklist.json')
    assert saved['feedback_state_counts']['return_absent'] == 1
    assert saved['feedback_state_counts']['not_submitted'] == len(actions['actions']) - 1
    assert saved['original_delivery_disposition'] == 'blocked'
    assert worklist.verify(*args, bundle_pin=receipt['delivery_review_worklist_bundle_sha256'],
                           **kwargs) == receipt
    (target / 'worklist.html').write_bytes(b'changed')
    with pytest.raises(ValueError):
        worklist.verify(*args, bundle_pin=receipt['delivery_review_worklist_bundle_sha256'],
                        **kwargs)
