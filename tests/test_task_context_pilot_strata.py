"""Preregistered strata prevent pooled pilot results from masking failures."""
import copy
from fractions import Fraction

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_gate as gate
from evals import task_context_pilot_strata as strata


@pytest.fixture
def study():
    ids = ['invoice1', 'invoice2', 'invoice3', 'invoice4', 'claim1', 'claim2', 'dev']
    materials = {cid: {'task': 'Inspect ' + cid, 'rubric': 'Compare exact source.',
                       'ground_truth_reviewer_id': 'ground', 'approved': True} for cid in ids}
    cases = [{
        'case_id': cid, 'fold': 'development' if cid == 'dev' else 'holdout',
        'source_state_sha256': ab.digest(['source', cid]),
        'task_sha256': collector.sha(materials[cid]['task'].encode()),
        'request_sha256_by_arm': {arm: ab.digest([cid, arm]) for arm in ab.ARMS},
    } for cid in ids]
    plan = ab.plan(cases, {'model_id': 'fixture', 'settings_sha256': 'e'*64})
    pin = plan['plan_sha256']
    spec = {'primary_arm': 'augmented', 'currency': 'SEK', 'minimum_holdout_cases': 6,
            'minimum_stable_success_bps': 8000, 'maximum_any_wrong_bps': 2000,
            'maximum_stable_success_loss_bps': 2000, 'maximum_any_wrong_increase_bps': 2000,
            'maximum_cost_per_success_minor': 80, 'minimum_relative_cost_saving_bps': 2000}
    criteria = gate.freeze(plan, pin, materials, spec)
    base = (plan, pin, materials, criteria, criteria['criteria_sha256'])
    mapping = {
        'format': strata.SPEC, 'families': ['invoice', 'claim'], 'departments': ['finance', 'ops'],
        'required_intersections': [{'family': 'invoice', 'department': 'finance'},
                                   {'family': 'claim', 'department': 'ops'}],
        'minimum_cases': dict.fromkeys(strata.MIN_KEYS, 1),
        'assignments': [{'case_id': cid, 'family': 'claim' if cid.startswith('claim') else 'invoice',
                         'department': 'ops' if cid.startswith('claim') else 'finance',
                         'critical': cid.startswith('claim')} for cid in ids[:-1]],
    }
    return base, mapping


def arm(cost):
    return {'cost_per_qualified_success_minor': gate.rational(Fraction(cost)),
            'qualified_success_upper': gate.rational(Fraction(1))}


def original(base, edits=()):
    plan, pin, materials, criteria, cp = base
    folds = {c['case_id']: c['fold'] for c in plan['cases']}
    slots = [{**s, 'fold': folds[s['case_id']], 'status': 'completed',
              'qualified_success': True, 'consequential_wrong_action': False} for s in plan['slots']]
    for cid, name, rep, update in edits:
        row = next(r for r in slots if (r['case_id'], r['arm'], r['replicate']) == (cid, name, rep))
        row.update(update)
    report = {'format': gate.econ.FORMAT, 'plan_sha256': pin, 'currency': 'SEK',
              'slots': slots,
              'by_fold': {'holdout': {'arms': {'control': arm(100), 'observed': arm(90),
                                               'augmented': arm(80)}}},
              **dict.fromkeys(('execution_authorized', 'superiority_claimed', 'billing_verified',
                                'transport_attested'), False)}
    report['report_sha256'] = ab.digest(report)
    decision = gate.assess(*base, report)
    result = {'format': 'openworkgraph.task-context-pilot-review.v1',
              'blinded_packet_sha256': '1'*64, 'private_key_sha256': '2'*64,
              'review_input_sha256': '3'*64, 'economics': report,
              'decision': decision, 'execution_authorized': False}
    return {**result, 'review_sha256': ab.digest(result)}


def assess(study, edits=()):
    base, spec = study
    frozen = strata.freeze(*base, spec)
    return strata._summarize(*base, frozen, frozen['strata_sha256'], original(base, edits))


def group(report, kind, **identity):
    return next(g for g in report['groups'] if g['kind'] == kind and g['identity'] == identity)


def test_all_pass_does_not_authorize_execution(study):
    result = assess(study)
    assert result['decision'] == 'declared_criteria_met_review_required'
    assert result['holdout_case_count'] == 6
    assert len(result['groups']) == 7
    assert not result['execution_authorized']
    assert not result['sampling_representative_verified']
    assert not result['subgroup_cost_allocation_performed']
    assert not result['population_inference_performed']
    assert all(g['decision'] == result['decision'] for g in result['groups'])
    assert result['strata_review_sha256'] == ab.digest({
        k: v for k, v in result.items() if k != 'strata_review_sha256'})


def test_one_critical_failure_hidden_in_pooled_success(study):
    result = assess(study, [('claim1', 'augmented', 1,
                            {'qualified_success': False, 'consequential_wrong_action': True})])
    assert result['overall_decision'] == 'declared_criteria_met_review_required'
    assert result['decision'] == 'criteria_not_met'
    critical = group(result, 'critical', critical=True)
    assert critical['case_count'] == 2
    assert critical['gates']['any_wrong'] == 'not_met'
    assert group(result, 'family', family='claim')['gates']['stable_success'] == 'not_met'
    assert group(result, 'department', department='finance')['decision'] == result['overall_decision']


def test_empty_expected_groups_are_not_silently_removed(study):
    _, spec = study
    spec['families'].append('reconciliation')
    spec['departments'].append('support')
    spec['required_intersections'].append({'family': 'invoice', 'department': 'support'})
    result = assess(study)
    for kind, identity in [('family', {'family': 'reconciliation'}),
                           ('department', {'department': 'support'}),
                           ('intersection', {'family': 'invoice', 'department': 'support'})]:
        row = group(result, kind, **identity)
        assert row['case_count'] == 0
        assert row['gates']['case_count'] == 'not_met'
        assert row['arms'] is None
        assert row['gates']['any_wrong'] == 'unresolved'
    assert result['decision'] == 'criteria_not_met'


def test_unrecorded_critical_is_not_safe(study):
    result = assess(study, [('claim1', 'augmented', 1,
                            {'status': 'interrupted', 'qualified_success': None,
                             'consequential_wrong_action': None})])
    critical = group(result, 'critical', critical=True)
    assert critical['gates']['attempt_coverage'] == 'unresolved'
    assert critical['gates']['any_wrong'] == 'unresolved'
    assert critical['unrecorded_attempts_by_arm']['augmented'] == 1
    assert result['decision'] == 'additional_evidence_required'


def test_development_disposition_does_not_enter_groups(study):
    result = assess(study, [('dev', 'augmented', 1,
                            {'qualified_success': False, 'consequential_wrong_action': True})])
    assert result['decision'] == 'declared_criteria_met_review_required'
    assert all('dev' not in g['case_ids'] for g in result['groups'])


def test_unlisted_observed_intersection_is_included(study):
    _, spec = study
    spec['required_intersections'].clear()
    spec['assignments'][0]['department'] = 'ops'
    result = assess(study)
    assert group(result, 'intersection', family='invoice', department='ops')['case_ids'] == ['invoice1']


def test_minima_are_checked_even_if_all_reviewed_successful(study):
    _, spec = study
    spec['minimum_cases']['critical'] = 3
    assert group(assess(study), 'critical', critical=True)['gates']['case_count'] == 'not_met'


@pytest.mark.parametrize('mutation', [
    'missing', 'duplicate', 'development', 'unknown_family', 'unknown_department', 'numeric_risk',
    'duplicate_label', 'unknown_cell', 'duplicate_cell', 'zero_minimum', 'boolean_minimum', 'extra_field',
])
def test_bad_preregistration_refused(study, mutation):
    base, spec = study
    if mutation == 'missing':
        spec['assignments'].pop()
    elif mutation == 'duplicate':
        spec['assignments'][1] = spec['assignments'][0]
    elif mutation == 'development':
        spec['assignments'][0]['case_id'] = 'dev'
    elif mutation == 'unknown_family':
        spec['assignments'][0]['family'] = 'unknown'
    elif mutation == 'unknown_department':
        spec['assignments'][0]['department'] = 'unknown'
    elif mutation == 'numeric_risk':
        spec['assignments'][0]['critical'] = 1
    elif mutation == 'duplicate_label':
        spec['families'].append(spec['families'][0])
    elif mutation == 'unknown_cell':
        spec['required_intersections'][0]['department'] = 'unknown'
    elif mutation == 'duplicate_cell':
        spec['required_intersections'].append(spec['required_intersections'][0])
    elif mutation == 'zero_minimum':
        spec['minimum_cases']['critical'] = 0
    elif mutation == 'boolean_minimum':
        spec['minimum_cases']['family'] = True
    else:
        spec['assignments'][0]['note'] = 'unexpected'
    with pytest.raises(ValueError):
        strata.freeze(*base, spec)


def test_canonical_assignment_and_label_order(study):
    base, spec = study
    first = strata.freeze(*base, spec)
    for key in ('assignments', 'families', 'departments', 'required_intersections'):
        spec[key].reverse()
    assert strata.freeze(*base, spec) == first


@pytest.mark.parametrize('mutation', ['wrong_pin', 'changed_assignment', 'numeric_flag', 'changed_criteria'])
def test_frozen_bytes_and_criteria_must_match(study, mutation):
    base, spec = study
    frozen = strata.freeze(*base, spec)
    pin = frozen['strata_sha256']
    if mutation == 'wrong_pin':
        pin = '0'*64
    elif mutation == 'changed_assignment':
        frozen['specification']['assignments'][0]['critical'] = True
    elif mutation == 'numeric_flag':
        frozen['execution_authorized'] = 0
    else:
        base[3]['execution_authorized'] = 0
    with pytest.raises(ValueError):
        strata.verify_frozen(*base, frozen, pin)


def test_original_decision_tampering_refused_even_if_rehashed(study):
    base, spec = study
    frozen = strata.freeze(*base, spec)
    prior = original(base)
    prior['decision']['case_rows'][0]['arms']['augmented']['stable_success'] = False
    prior['review_sha256'] = ab.digest({k: v for k, v in prior.items() if k != 'review_sha256'})
    with pytest.raises(ValueError):
        strata._summarize(*base, frozen, frozen['strata_sha256'], prior)


def test_public_review_reuses_existing_private_recomputation(study, monkeypatch, tmp_path):
    base, spec = study
    plan, pin, materials, criteria, cp = base
    frozen = strata.freeze(*base, spec)
    calls = []
    def parent(*args):
        calls.append(args)
        return original(base)
    monkeypatch.setattr(gate, 'review', parent)
    tail = ({}, {}, 'a'*64, [], {}, 'b'*64)
    result = strata.review(plan, pin, tmp_path, materials, criteria, cp, frozen,
                           frozen['strata_sha256'], *tail)
    assert calls == [(plan, pin, tmp_path, materials, criteria, cp, *tail)]
    assert result['decision'] == 'declared_criteria_met_review_required'
    changed = copy.deepcopy(frozen)
    changed['specification']['minimum_cases']['family'] = 2
    with pytest.raises(ValueError):
        strata.review(plan, pin, tmp_path, materials, criteria, cp, changed,
                      frozen['strata_sha256'], *tail)
    assert len(calls) == 1
