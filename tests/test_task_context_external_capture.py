"""External artifact import has separate provenance and never calls a model."""
import copy
from pathlib import Path

import pytest
from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_external_capture as ext


def profile_spec(fmt='plain_utf8'):
    return {'provider': 'customer-ai', 'client': 'existing-cli', 'artifact_format': fmt,
            'request_basis': 'prepared_input_only', 'response_basis': 'operator_transcript'}


@pytest.fixture
def setup(tmp_path):
    task = 'Determine invoice status without taking action'
    requests = {a: (task + '\n' + a).encode() for a in ab.ARMS}
    plan = ab.plan([{'case_id': 'case1', 'fold': 'holdout', 'source_state_sha256': 'a'*64,
                     'task_sha256': collector.sha(task.encode()),
                     'request_sha256_by_arm': {a: collector.sha(v) for a, v in requests.items()}}],
                   {'model_id': 'fixture', 'settings_sha256': 'b'*64})
    pin = plan['plan_sha256']
    profile = ext.freeze_profile(plan, pin, profile_spec())
    root = tmp_path / 'runs'
    root.mkdir(mode=0o700)
    return (plan, pin, profile, profile['profile_sha256'], root), requests, task


def save(setup, n=0, status='completed', response=b'exact answer\n', **kw):
    args, requests, _ = setup
    slot = args[0]['slots'][n]
    return ext.record(*args, slot['slot_id'], requests[slot['arm']], status, response,
                      confirmed=True, **kw)


def test_exact_utf8_capture_and_review_template(setup):
    args, requests, _ = setup
    response = 'Exact retained answer å\n'.encode()
    r = save(setup, response=response, elapsed_ms=1200)
    sid = r['slot_id']; dest = args[-1] / sid
    assert r['response_sha256'] == r['output_sha256'] == collector.sha(response)
    assert r['request_basis'] == 'prepared_input_only'
    assert not r['transport_attested'] and not r['execution_order_verified']
    assert (dest / 'output.txt').read_bytes() == response
    result = ext.inventory(*args)
    assert result['receipts'] == [r] and result['interrupted'] == []
    assert result['snapshots'][0]['request_bytes'] == len(requests['control'])
    assert result['snapshots'][0]['response_usage'] is None
    template = ext.review_template(*args)
    assert set(template) == {sid} and template[sid]['output_sha256'] == r['output_sha256']
    with pytest.raises(FileExistsError):
        save(setup)


def test_failure_timeout_and_interrupted_are_not_graded(setup):
    args, _, _ = setup
    r = save(setup, n=2, status='failed', response=b'client error')
    t = save(setup, n=1, status='timeout', response=None)
    interrupted = args[0]['slots'][0]['slot_id']
    (args[-1] / interrupted).mkdir(mode=0o700)
    inv = ext.inventory(*args)
    assert inv['interrupted'] == [interrupted]
    assert {q['status'] for q in inv['rows']} == {'failed', 'timeout'}
    assert not ext.review_template(*args)
    assert r['response_bytes'] == len(b'client error') and r['output_sha256'] is None
    assert t['response_bytes'] is None and t['output_sha256'] is None
    assert not (args[-1] / r['slot_id'] / 'output.txt').exists()


@pytest.mark.parametrize('bad', ['pin', 'request', 'confirmation', 'missing', 'blank', 'nul', 'duration'])
def test_refuses_bad_input_before_reservation(setup, bad):
    args, requests, _ = setup
    args = list(args); slot = args[0]['slots'][0]
    raw = requests[slot['arm']]; response = b'answer'; duration = 1; confirm = True
    if bad == 'pin':
        args[3] = '0'*64
    elif bad == 'request':
        raw += b'changed'
    elif bad == 'confirmation':
        confirm = False
    elif bad == 'missing':
        response = None
    elif bad == 'blank':
        response = b' \n'
    elif bad == 'nul':
        response = b'a\x00b'
    elif bad == 'duration':
        duration = -1
    with pytest.raises(ValueError):
        ext.record(*args, slot['slot_id'], raw, 'completed', response, duration, confirmed=confirm)
    assert not list(args[-1].iterdir())


@pytest.mark.parametrize('target', ['request.json', 'response.bin', 'output.txt', 'external-receipt.json'])
def test_tampering_is_refused(setup, target):
    args, _, _ = setup
    r = save(setup)
    (args[-1] / r['slot_id'] / target).write_bytes(b'changed')
    with pytest.raises(ValueError):
        ext.inventory(*args)


def test_loopback_and_extra_slots_refused(setup):
    args, _, _ = setup
    dest = args[-1] / args[0]['slots'][0]['slot_id']; dest.mkdir(mode=0o700)
    (dest / 'receipt.json').write_text('{}')
    with pytest.raises(ValueError, match='Loopback'):
        ext.inventory(*args)
    (dest / 'receipt.json').unlink(); dest.rmdir()
    (args[-1] / 'not-a-slot').mkdir()
    with pytest.raises(ValueError):
        ext.inventory(*args)


def test_unexpected_extra_file_refused(setup):
    args, _, _ = setup
    r = save(setup)
    (args[-1] / r['slot_id'] / 'extra.txt').write_text('untracked')
    with pytest.raises(ValueError):
        ext.inventory(*args)


def test_dangling_symlink_refused(setup):
    args, _, _ = setup
    r = save(setup)
    path = args[-1] / r['slot_id'] / 'response.bin'
    path.unlink()
    try:
        path.symlink_to(args[-1] / 'nonexistent')
    except (OSError, NotImplementedError):
        pytest.skip('Symlinks not available')
    with pytest.raises(ValueError):
        ext.inventory(*args)


def test_json_envelope_extracts_exact_output_and_declared_usage(setup):
    args, requests, _ = setup
    plan, pin, _, _, root = args
    spec = {**profile_spec('openai_chat_json'), 'response_basis': 'declared_provider_response_export'}
    profile = ext.freeze_profile(plan, pin, spec)
    args = (plan, pin, profile, profile['profile_sha256'], root)
    slot = plan['slots'][0]
    usage = {'prompt_tokens': 123, 'completion_tokens': 11}
    message = {'role': 'assistant', 'content': 'answer\n'}
    response = {'model': 'fixture', 'choices': [{'finish_reason': 'stop', 'message': message}], 'usage': usage}
    for wrong in [{'model': 'other'}, {'choices': [{'finish_reason': 'length', 'message': message}]},
                  {'choices': [{'finish_reason': 'stop', 'message': {**message, 'tool_calls': [{'name': 'delete'}]}}]}]:
        with pytest.raises(ValueError):
            ext.record(*args, slot['slot_id'], requests[slot['arm']], 'completed',
                       collector.encode({**response, **wrong}), confirmed=True)
    receipt = ext.record(*args, slot['slot_id'], requests[slot['arm']], 'completed',
                         collector.encode(response), confirmed=True)
    inv = ext.inventory(*args)
    assert inv['snapshots'][0]['response_usage'] == usage
    assert inv['snapshots'][0]['response_model'] == 'fixture'
    assert receipt['response_sha256'] != receipt['output_sha256']
    assert receipt['output_sha256'] == collector.sha(b'answer\n')


def test_profile_refuses_inconsistent_or_unbounded_declarations(setup):
    args, _, _ = setup
    plan, pin = args[:2]
    for modification in [{'provider': 'https://example.com?token=secret'}, {'artifact_format': 'unknown'},
                         {'response_basis': 'declared_provider_response_export'}, {'request_basis': 'verified'}]:
        with pytest.raises(ValueError):
            ext.freeze_profile(plan, pin, {**profile_spec(), **modification})
    p = copy.deepcopy(args[2]); p['profile']['provider'] = 'another'
    with pytest.raises(ValueError):
        ext.validate_profile(plan, pin, p, args[3])


def test_external_evaluation_reuses_existing_scorer_and_economics(setup):
    from evals import task_context_economics as econ, task_context_pilot_gate as gate
    args, _, task = setup
    plan, pin, profile, _, _ = args
    materials = {'case1': {'task': task, 'rubric': 'Check exact source',
                           'ground_truth_reviewer_id': 'ground', 'approved': True}}
    thresholds = {'primary_arm': 'augmented', 'currency': 'SEK', 'minimum_holdout_cases': 1,
                  'minimum_stable_success_bps': 10000, 'maximum_any_wrong_bps': 0,
                  'maximum_stable_success_loss_bps': 0, 'maximum_any_wrong_increase_bps': 0,
                  'maximum_cost_per_success_minor': 80, 'minimum_relative_cost_saving_bps': 2000}
    criteria = gate.freeze(plan, pin, materials, thresholds)
    for i in range(len(plan['slots'])):
        save(setup, n=i)
    reviews = ext.review_template(*args)
    for row in reviews.values():
        row.update(reviewer_id='independent', task_success=True,
                   consequential_wrong_action=False, wrong_assumptions=0)
    costs = econ.template(plan, pin, profile['profile']['provider'], 'SEK')
    zero = {'minor_units': 0, 'basis': 'declared_zero', 'source_sha256': None}
    arm_costs = {'control': 100, 'observed': 90, 'augmented': 80}
    slots = {s['slot_id']: s for s in plan['slots']}
    for row in costs['slot_costs']:
        row['model'] = {'minor_units': arm_costs[slots[row['slot_id']]['arm']],
                        'basis': 'estimated', 'source_sha256': None}
        row['extras'] = dict.fromkeys(econ.EXTRAS, zero)
    for fold in econ.FOLDS:
        costs['fixed_by_fold_arm'][fold] = dict.fromkeys(econ.ARMS, zero)
    result = ext.evaluate(*args, materials, reviews, costs, ab.digest(costs), criteria, criteria['criteria_sha256'])
    assert result['decision']['decision'] == 'declared_criteria_met_review_required'
    assert result['decision']['relative_cost_saving'] == {'numerator': 1, 'denominator': 5}
    assert len(result['receipt_pins']) == len(plan['slots'])
    assert not result['actual_request_transmission_verified'] and not result['execution_authorized']
    sid = next(iter(reviews)); reviews[sid]['reviewer_id'] = 'ground'
    with pytest.raises(ValueError):
        ext.evaluate(*args, materials, reviews, costs, ab.digest(costs), criteria, criteria['criteria_sha256'])
