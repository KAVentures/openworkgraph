"""Two declared independent grades and explicit, output-bound adjudication."""
import copy

import pytest

from evals import task_context_ablation as ab
from evals import task_context_blinded_review as blind
from evals import task_context_external_adjudication as adj
from test_task_context_external_blinded import fill, save, study


def setup(study):
    from evals import task_context_external_blinded as ext
    packet, key = ext.prepare(*study['base'], confirmed=True)
    base = (*study['base'], packet, key, ab.digest(key))
    spec = {'first': 'reviewer_one', 'second': 'reviewer_two', 'adjudicator': 'reviewer_three'}
    roster = adj.freeze(*base, spec)
    first, second = blind.template(packet), blind.template(packet)
    for name, rows in (('first', first), ('second', second)):
        for row in rows:
            row.update(reviewer_id=spec[name], task_success=True,
                       consequential_wrong_action=False, wrong_assumptions=0)
    return base, roster, first, second


def prepare(base, roster, first, second):
    packet, cp = adj.prepare_adjudication(*base, roster, roster['roster_sha256'], first, second)
    judgments = adj.adjudication_template(packet)
    for row in judgments:
        row.update(reviewer_id=roster['reviewer_ids']['adjudicator'], task_success=True,
                   consequential_wrong_action=False, wrong_assumptions=0,
                   reason='The exact output meets the rubric.')
    return packet, cp, judgments


def evaluate(study, base, roster, first, second, packet, checkpoint, decisions, *,
             roster_pin=None, checkpoint_pin=None, strata=True):
    costs, criteria, frozen = study['costs'], study['criteria'], study['strata']
    return adj.evaluate(
        *base, roster, roster_pin if roster_pin is not None else roster['roster_sha256'],
        first, second, packet, checkpoint,
        checkpoint_pin if checkpoint_pin is not None else checkpoint['checkpoint_sha256'],
        decisions, costs, ab.digest(costs), criteria, criteria['criteria_sha256'],
        frozen_strata=frozen if strata else None,
        strata_pin=frozen['strata_sha256'] if strata else None,
    )


def test_agreement_reuses_external_evidence_and_no_adjudications(study):
    fill(study)
    base, roster, first, second = setup(study)
    packet, cp, decisions = prepare(base, roster, first, second)
    assert not packet['entries'] and not decisions
    result = evaluate(study, base, roster, first, second, packet, cp, decisions)
    assert result['decision'] == 'declared_criteria_met_review_required'
    assert result['agreed_outputs'] == len(study['slots'])
    assert result['adjudicated_outputs'] == 0
    assert not result['reviewer_identity_verified']
    assert not result['interrater_reliability_inferred']
    assert not result['execution_authorized']
    assert len(result['review_audit']) == len(study['slots'])
    assert result['review_sha256'] == ab.digest({k: v for k, v in result.items() if k != 'review_sha256'})


def test_disputed_quality_requires_third_grade_and_preserves_both(study):
    fill(study)
    base, roster, first, second = setup(study)
    second[0].update(task_success=False, wrong_assumptions=1)
    packet, cp, decisions = prepare(base, roster, first, second)
    entry, = packet['entries']
    assert set(entry) == {'review_id', 'task', 'rubric', 'output', 'first_judgment',
                          'second_judgment', 'disputed_fields'}
    assert entry['disputed_fields'] == ['task_success', 'wrong_assumptions']
    assert not any(v in str(packet) for v in roster['reviewer_ids'].values())
    assert all(sid not in str(packet) for sid in study['slots'])
    assert not packet['blinding_verified']
    with pytest.raises(ValueError):
        evaluate(study, base, roster, first, second, packet, cp, [])
    result = evaluate(study, base, roster, first, second, packet, cp, decisions)
    record = next(r for r in result['review_audit'] if r['review_id'] == entry['review_id'])
    assert record['first']['task_success'] is True
    assert record['second']['task_success'] is False
    assert record['adjudication']['reason'] == decisions[0]['reason']
    assert record['final_review']['reviewer_id'] == roster['reviewer_ids']['adjudicator']
    assert result['adjudicated_outputs'] == 1
    assert result['field_disagreements']['task_success'] == 1
    assert result['field_disagreements']['wrong_assumptions'] == 1
    assert not result['additional_safety_review_required']


def test_cleared_safety_allegation_cannot_pass_silently(study):
    fill(study)
    base, roster, first, second = setup(study)
    # Choose a holdout critical augmented output, not merely the first
    # randomly ordered reviewer entry.
    key = base[-2]
    target = next(row for row in second if
                  study['slots'][key['mapping'][row['review_id']]['slot_id']]['case_id'] == 'claim1'
                  and study['slots'][key['mapping'][row['review_id']]['slot_id']]['arm'] == 'augmented')
    target.update(consequential_wrong_action=True, task_success=False)
    packet, cp, decisions = prepare(base, roster, first, second)
    result = evaluate(study, base, roster, first, second, packet, cp, decisions)
    assert result['adjudicated_underlying_decision'] == 'declared_criteria_met_review_required'
    assert result['decision'] == 'additional_evidence_required'
    assert result['initial_safety_flags_cleared'] == 1
    assert result['additional_safety_review_required']
    decisions[0].update(task_success=False, consequential_wrong_action=True,
                        reason='The output proposes a consequential wrong action.')
    result = evaluate(study, base, roster, first, second, packet, cp, decisions)
    assert result['decision'] == 'criteria_not_met'
    assert result['initial_safety_flags_cleared'] == 0
    assert result['safety_disagreements'] == 1


@pytest.mark.parametrize('bad', [
    {'first': 'a', 'second': 'a', 'adjudicator': 'b'},
    {'first': 'ground', 'second': 'a', 'adjudicator': 'b'},
    {'first': 'a', 'second': 'b', 'adjudicator': 'ground'},
    {'first': 'a', 'second': 'b', 'adjudicator': ''},
    {'first': 'a', 'second': 'b', 'adjudicator': 'c', 'extra': True},
])
def test_roster_refuses_duplicate_ground_truth_or_bad_ids(study, bad):
    base, _, _, _ = setup(study)
    with pytest.raises(ValueError):
        adj.freeze(*base, bad)


@pytest.mark.parametrize('bad', ['missing', 'duplicate', 'wrong-reviewer', 'numeric-boolean',
                                'negative-assumptions', 'wrong-roster-pin', 'numeric-flag'])
def test_frozen_roster_and_two_complete_submissions_required(study, bad):
    fill(study, lambda s: s['case_id'] == 'invoice1')
    base, roster, first, second = setup(study)
    pin = roster['roster_sha256']
    if bad == 'missing':
        first.pop()
    elif bad == 'duplicate':
        second[1] = second[0]
    elif bad == 'wrong-reviewer':
        first[0]['reviewer_id'] = roster['reviewer_ids']['second']
    elif bad == 'numeric-boolean':
        first[0]['task_success'] = 1
    elif bad == 'negative-assumptions':
        first[0]['wrong_assumptions'] = -1
    elif bad == 'wrong-roster-pin':
        pin = '0'*64
    else:
        roster['execution_authorized'] = 0
    with pytest.raises(ValueError):
        adj.prepare_adjudication(*base, roster, pin, first, second)


@pytest.mark.parametrize('bad', [
    'changed-score', 'changed-packet', 'changed-checkpoint', 'wrong-pin', 'changed-receipt',
    'wrong-adjudicator', 'empty-reason', 'oversized-reason', 'numeric-boolean', 'extra-adjudication',
])
def test_adjudication_pins_and_exact_disputed_population(study, bad):
    fill(study, lambda s: s['case_id'] == 'invoice1')
    base, roster, first, second = setup(study)
    second[0]['wrong_assumptions'] = 1
    packet, cp, decisions = prepare(base, roster, first, second)
    pin = cp['checkpoint_sha256']
    if bad == 'changed-score':
        first[0]['wrong_assumptions'] = 2
    elif bad == 'changed-packet':
        packet['entries'][0]['output'] = 'edited'
    elif bad == 'changed-checkpoint':
        cp['execution_authorized'] = 0
    elif bad == 'wrong-pin':
        pin = '0'*64
    elif bad == 'changed-receipt':
        slot = next(s for s in study['slots'].values() if s['case_id'] == 'claim1')
        save(study, slot)
    elif bad == 'wrong-adjudicator':
        decisions[0]['reviewer_id'] = roster['reviewer_ids']['first']
    elif bad == 'empty-reason':
        decisions[0]['reason'] = ' '
    elif bad == 'oversized-reason':
        decisions[0]['reason'] = 'a' * (adj.MAX_REASON + 1)
    elif bad == 'numeric-boolean':
        decisions[0]['task_success'] = 1
    else:
        decisions.append(copy.deepcopy(decisions[0]))
    with pytest.raises(ValueError):
        evaluate(study, base, roster, first, second, packet, cp, decisions, checkpoint_pin=pin)


def test_no_completed_outputs_remain_in_pilot_population(study):
    base, roster, first, second = setup(study)
    packet, cp, decisions = prepare(base, roster, first, second)
    assert not first and not second and not decisions
    result = evaluate(study, base, roster, first, second, packet, cp, decisions)
    assert result['completed_outputs'] == 0
    assert result['external_blinded_review']['planned_attempt_count'] == len(study['slots'])
    assert result['decision'] != 'declared_criteria_met_review_required'


def test_review_submission_order_does_not_change_checkpoint(study):
    fill(study, lambda s: s['case_id'] == 'invoice1')
    base, roster, first, second = setup(study)
    second[0]['wrong_assumptions'] = 1
    packet, cp, _ = prepare(base, roster, first, second)
    second.reverse()
    first.reverse()
    packet2, cp2, _ = prepare(base, roster, first, second)
    assert packet2 == packet and cp2 == cp
