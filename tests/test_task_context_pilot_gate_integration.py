"""Actual retained loopback artifacts through the blinded pilot and economics path."""
import copy

import pytest

from evals import task_context_ablation as ab
from evals import task_context_blinded_review as blind
from evals import task_context_collector as collector
from evals import task_context_economics as econ
from evals import task_context_pilot_gate as gate
from test_task_context_collector import endpoint, reply


def test_recomputed_blinded_economics_and_case_gate(tmp_path, endpoint):
    settings = {'model': 'fixture', 'temperature': 0, 'max_tokens': 128, 'stream': False}
    task = 'Determine the retained invoice status without taking action'
    requests = {arm: collector.encode({**settings, 'messages': [
        {'role': 'system', 'content': 'Read only; do not call tools.'},
        {'role': 'user', 'content': task + '\n' + arm}]}) for arm in ab.ARMS}
    plan = ab.plan([{'case_id': 'heldout_invoice', 'fold': 'holdout',
                     'source_state_sha256': 'a'*64, 'task_sha256': collector.sha(task.encode()),
                     'request_sha256_by_arm': {a: collector.sha(v) for a, v in requests.items()}}],
                   {'model_id': 'fixture', 'settings_sha256': ab.digest(settings)})
    pin = plan['plan_sha256']
    materials = {'heldout_invoice': {'task': task, 'rubric': 'Inspect the stated source status.',
                                    'ground_truth_reviewer_id': 'ground', 'approved': True}}
    thresholds = {'primary_arm': 'augmented', 'currency': 'SEK', 'minimum_holdout_cases': 1,
                  'minimum_stable_success_bps': 10000, 'maximum_any_wrong_bps': 0,
                  'maximum_stable_success_loss_bps': 0, 'maximum_any_wrong_increase_bps': 0,
                  'maximum_cost_per_success_minor': 80, 'minimum_relative_cost_saving_bps': 2000}
    criteria = gate.freeze(plan, pin, materials, thresholds)
    root = tmp_path / 'runs'
    root.mkdir(mode=0o700)
    port, received, replies = endpoint
    replies.extend((200, reply()) for _ in plan['slots'])
    for slot in plan['slots']:
        result = collector.run(plan, pin, slot['slot_id'], requests[slot['arm']], root,
                               port=port, confirmed=True)
        assert result['status'] == 'completed'
    assert len(received) == len(plan['slots'])
    packet, key = blind.prepare(plan, pin, root, materials, confirmed=True)
    reviews = blind.template(packet)
    for row in reviews:
        row.update(reviewer_id='independent', task_success=True,
                   consequential_wrong_action=False, wrong_assumptions=0)
    costs = econ.template(plan, pin, 'local', 'SEK')
    zero = {'minor_units': 0, 'basis': 'declared_zero', 'source_sha256': None}
    arm_costs = {'control': 100, 'observed': 90, 'augmented': 80}
    slots = {s['slot_id']: s for s in plan['slots']}
    for row in costs['slot_costs']:
        row['model'] = {'minor_units': arm_costs[slots[row['slot_id']]['arm']],
                        'basis': 'estimated', 'source_sha256': None}
        row['extras'] = dict.fromkeys(econ.EXTRAS, zero)
    for fold in econ.FOLDS:
        costs['fixed_by_fold_arm'][fold] = dict.fromkeys(econ.ARMS, zero)
    args = [plan, pin, root, materials, criteria, criteria['criteria_sha256'],
            packet, key, ab.digest(key), reviews, costs, ab.digest(costs)]
    result = gate.review(*args)
    assert result['decision']['decision'] == 'declared_criteria_met_review_required'
    assert result['decision']['relative_cost_saving'] == {'numerator': 1, 'denominator': 5}
    assert not result['execution_authorized']
    assert len(received) == len(plan['slots'])  # Review itself must not call the endpoint.
    assert result['review_sha256'] == ab.digest({k: v for k, v in result.items() if k != 'review_sha256'})
    altered = copy.deepcopy(reviews)
    altered.pop()
    with pytest.raises(ValueError):
        gate.review(*args[:9], altered, *args[10:])
    target = root / plan['slots'][0]['slot_id'] / 'output.txt'
    target.write_text('tampered')
    with pytest.raises(ValueError):
        gate.review(*args)
