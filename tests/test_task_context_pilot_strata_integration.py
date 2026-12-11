"""Exercise strata through real local retained attempts and blinded review."""
import copy

import pytest

from evals import task_context_ablation as ab
from evals import task_context_blinded_review as blind
from evals import task_context_collector as collector
from evals import task_context_economics as econ
from evals import task_context_pilot_gate as gate
from evals import task_context_pilot_strata as strata
from test_task_context_collector import endpoint, reply


def test_retained_attempt_review_with_preregistered_strata(tmp_path, endpoint):
    settings = {'model': 'fixture', 'temperature': 0, 'max_tokens': 128, 'stream': False}
    task = 'Determine retained invoice status without acting'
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
    cp = criteria['criteria_sha256']
    spec = {'format': strata.SPEC, 'families': ['invoice'], 'departments': ['finance'],
            'required_intersections': [{'family': 'invoice', 'department': 'finance'}],
            'minimum_cases': dict.fromkeys(strata.MIN_KEYS, 1),
            'assignments': [{'case_id': 'heldout_invoice', 'family': 'invoice',
                             'department': 'finance', 'critical': True}]}
    frozen = strata.freeze(plan, pin, materials, criteria, cp, spec)
    sp = frozen['strata_sha256']
    root = tmp_path / 'runs'
    root.mkdir(mode=0o700)
    port, received, replies = endpoint
    replies.extend((200, reply()) for _ in plan['slots'])
    for slot in plan['slots']:
        result = collector.run(plan, pin, slot['slot_id'], requests[slot['arm']], root,
                               port=port, confirmed=True)
        assert result['status'] == 'completed'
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
    args = [plan, pin, root, materials, criteria, cp, frozen, sp,
            packet, key, ab.digest(key), reviews, costs, ab.digest(costs)]
    result = strata.review(*args)
    assert result['decision'] == 'declared_criteria_met_review_required'
    assert len(result['groups']) == 4
    assert all(g['gates']['any_wrong'] == 'met' for g in result['groups'])
    assert not result['execution_authorized']
    assert len(received) == len(plan['slots'])
    original = gate.review(plan, pin, root, materials, criteria, cp,
                           packet, key, ab.digest(key), reviews, costs, ab.digest(costs))
    assert result['pilot_review_sha256'] == original['review_sha256']

    # An output-bound consequential error in critical work must block the
    # finite-cohort decision; this is a submitted human review, not source verification.
    revised = copy.deepcopy(reviews)
    target = next(r for r in revised if
                  slots[key['mapping'][r['review_id']]['slot_id']]['arm'] == 'augmented')
    target.update(task_success=False, consequential_wrong_action=True)
    wrong = strata.review(*args[:11], revised, *args[12:])
    assert wrong['decision'] == 'criteria_not_met'
    assert next(g for g in wrong['groups'] if g['kind'] == 'critical')['gates']['any_wrong'] == 'not_met'
    assert len(received) == len(plan['slots'])

    altered = copy.deepcopy(frozen)
    altered['specification']['assignments'][0]['critical'] = False
    with pytest.raises(ValueError):
        strata.review(*args[:6], altered, *args[7:])
    (root / plan['slots'][0]['slot_id'] / 'output.txt').write_text('tampered')
    with pytest.raises(ValueError):
        strata.review(*args)
