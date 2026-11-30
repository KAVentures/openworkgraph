"""Decision brief retains original finite-cohort evidence and review gates."""
from fractions import Fraction

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from test_task_context_pilot_workspace import prepare as prepare_workspace, setup as workspace_setup
from evals import task_context_pilot_decision_brief as brief
from evals import task_context_pilot_gate as gate
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_delivery_handoff import freeze, complete, review
from test_task_context_pilot_input_lineage import chain, build
from test_task_context_pilot_context_evidence import approved
from test_task_context_pilot_enrollment import setup


def original_case(cid, *, unknown=False):
    return {'case_id': cid, 'arms': {
        arm: {'stable_success': None if unknown and arm == 'augmented' else True,
              'any_wrong': None if unknown and arm == 'augmented' else False,
              'unrecorded_attempts': int(unknown and arm == 'augmented'),
              'slot_ids': ['sensitive-slot']} for arm in ab.ARMS}}


def effort(*, unknown=False):
    return {'known_person_minutes_subtotal': 10, 'complete_declared_person_minutes': None if unknown else 10,
            'unknown_components': int(unknown), 'component_count': 2,
            'basis_counts': {'estimated': 1 if unknown else 2}}


def example(scope='output_only'):
    pin = 'a'*64
    frozen = {'suite_sha256': pin, 'holdout_case_ids': ['sensitive-case-a', 'sensitive-case-b'],
              'members': [{'member_id': 'secret-provider'}]}
    counts = dict(planned=6, covered_terminal=5, uncovered_terminal=0, missing=1, interrupted=0)
    actions = dict.fromkeys((*brief.handoff.ACTIONS, *brief.delivery.CUSTODY_ACTIONS.values(),
                             brief.delivery.HISTORY_ACTION), 0)
    actions['review_missing_required_attempt'] = 1
    original = {
        'suite_sha256': pin, 'suite_review_sha256': 'b'*64,
        'delivery_handoff_review_sha256': 'c'*64,
        'original_suite_decision': 'criteria_not_met',
        'original_relevance_decision': 'additional_evidence_required',
        'original_receipt_acceptance_decision': 'criteria_not_met',
        'original_evidence_handoff_disposition': 'blocked',
        'delivery_handoff_disposition': 'blocked',
        'evidence_scope': scope, 'required_receipt_scope': 'holdout',
        'required_receipt_counts': counts, 'all_planned_receipt_counts': counts,
        'shared_review_actions': [], 'action_counts': actions,
        'execution_authorized': False,
        'members': [{'member_id': 'secret-provider', 'original_member_decision': 'criteria_not_met',
                     'delivery_handoff_disposition': 'blocked', 'obligation_counts': {},
                     'required_receipt_counts': counts, 'receipt_counts': counts,
                     'operational_review_actions': [],
                     'receipt_review_actions': [{'action': 'review_missing_required_attempt',
                                                 'slot_id': 'sensitive-slot'}]}],
    }
    reviewed = {
        'suite_sha256': pin, 'suite_review_sha256': 'b'*64, 'decision': 'criteria_not_met',
        'evidence_scope': scope, 'primary_arm': 'augmented', 'currency': 'SEK',
        'unique_holdout_cases': 2, 'execution_authorized': False,
        'members': [{'member_id': 'secret-provider', 'provider': 'secret-company',
                     'model_id': 'secret-model', 'decision': 'criteria_not_met',
                     'output_only_decision': 'criteria_not_met', 'effort_gate': 'unresolved',
                     'holdout_case_metrics': [original_case('sensitive-case-a'),
                                              original_case('sensitive-case-b', unknown=True)],
                     'effort': {'full_implementation': {'arms': {
                         arm: effort(unknown=arm == 'augmented') for arm in ab.ARMS}}},
                     'holdout_cost_per_qualified_success_minor': {
                         'control': gate.rational(Fraction(3, 2)),
                         'observed': gate.rational(Fraction(0)), 'augmented': None},
                     'joint_evidence_summary': None if scope == 'output_only' else {
                         'source_case_count': 1, 'joint_evidence_gates': {'source_case_count': 'met'},
                         'document_coverage_gates': {'augmented': 'unresolved'}}}],
    }
    return frozen, original, reviewed, '2026-01-02'


@pytest.mark.parametrize('scope', ['output_only', 'joint_required'])
def test_projection_keeps_unknown_and_known_failure(scope):
    report = brief._project(*example(scope))
    assert report['delivery_disposition'] == 'blocked'
    assert report['original_suite_decision'] == 'criteria_not_met'
    m = report['members'][0]
    a = m['arms']['augmented']
    assert a['stable_success']['unknown'] == 1
    assert a['stable_success']['finite_cohort_bounds'] == gate.describe((Fraction(1, 2), Fraction(1)))
    assert a['any_consequential_wrong_action']['unknown'] == 1
    assert a['declared_cost_per_qualified_success_minor'] is None
    assert a['implementation_effort']['complete_declared_person_minutes'] is None
    assert m['arms']['observed']['declared_cost_per_qualified_success_minor'] == gate.rational(Fraction(0))
    assert m['primary_arm_paired_contrasts']['stable_success']['finite_cohort_candidate_minus_control'] == gate.describe((Fraction(-1, 2), Fraction(0)))
    assert m['review_action_counts']['review_missing_required_attempt'] == 1
    assert not report['cash_savings_inferred'] and not report['provider_ranked']
    assert not report['execution_authorized']
    assert (m['joint_evidence'] is None) == (scope == 'output_only')
    if scope == 'joint_required':
        assert m['joint_evidence']['document_coverage_gates']['augmented'] == 'unresolved'
    html = brief.render_html(report).decode()
    for value in ('secret-provider', 'secret-company', 'secret-model', 'sensitive-case', 'sensitive-slot'):
        assert value not in html and value not in str(report)
    assert 'Unknown' in html and '3/2' in html and '<script' not in html
    assert 'http://' not in html and 'https://' not in html
    assert 'Provider 1' in html and 'blocked' in html


@pytest.mark.parametrize('which', ['suite-pin', 'member', 'decision', 'authorization', 'counts',
                                  'bad-grade', 'cost', 'effort', 'case-order', 'missing-joint'])
def test_refuse_inconsistent_original_projection(which):
    f, d, s, date = example()
    m = s['members'][0]
    if which == 'suite-pin':
        d['suite_review_sha256'] = '0'*64
    elif which == 'member':
        m['member_id'] = 'other'
    elif which == 'decision':
        m['decision'] = 'declared_criteria_met_review_required'
    elif which == 'authorization':
        d['execution_authorized'] = True
    elif which == 'counts':
        d['action_counts']['review_missing_required_attempt'] = 0
    elif which == 'bad-grade':
        m['holdout_case_metrics'][0]['arms']['control']['stable_success'] = 1
    elif which == 'cost':
        m['holdout_cost_per_qualified_success_minor']['control'] = gate.rational(Fraction(-1))
    elif which == 'effort':
        m['effort']['full_implementation']['arms']['control']['unknown_components'] = 1
    elif which == 'case-order':
        m['holdout_case_metrics'].reverse()
    else:
        d['evidence_scope'] = s['evidence_scope'] = 'joint_required'
    with pytest.raises(ValueError):
        brief._project(f, d, s, date)


def test_real_review_export_and_exact_bundle(chain, tmp_path):
    args, _, _ = complete(freeze(chain), tmp_path, development=False, blocks=1)
    original = review(args)
    combined = (*args, original['delivery_handoff_review_sha256'])
    target = tmp_path / 'brief'
    receipt = brief.export(*combined, destination=target, confirmed=True)
    assert set(p.name for p in target.iterdir()) == set(brief.FILES)
    saved = ws.load_json(target / 'decision-brief.json')
    assert saved['delivery_disposition'] == original['delivery_handoff_disposition']
    assert saved['required_receipt_counts'] == original['required_receipt_counts']
    assert saved['review_action_counts'] == original['action_counts']
    assert saved['provider_count'] == 2
    for member in saved['members']:
        assert member['output_strata']['groups']
        assert not member['output_strata']['subgroup_cost_allocation_performed']
    assert 'Original output strata' in (target / 'decision-brief.html').read_text()
    assert brief.verify(*combined, destination=target,
                        bundle_pin=receipt['decision_brief_bundle_sha256'], confirmed=True) == receipt
    (target / 'decision-brief.html').write_bytes(b'changed')
    with pytest.raises(ValueError):
        brief.verify(*combined, destination=target,
                     bundle_pin=receipt['decision_brief_bundle_sha256'], confirmed=True)


def test_wrong_original_pin_refuses_export(chain, tmp_path):
    args, _, _ = complete(freeze(chain), tmp_path, development=False, blocks=1)
    target = tmp_path / 'brief'
    with pytest.raises(ValueError, match='independently retained'):
        brief.export(*args, '0'*64, destination=target, confirmed=True)
    assert not target.exists()


def test_no_overlapping_outputs(chain, tmp_path):
    args, _, _ = complete(freeze(chain), tmp_path, development=False, blocks=1)
    with pytest.raises(ValueError):
        brief.export(*args, '0'*64, destination=args[9] / 'nested', confirmed=True)


def test_empty_required_stratum_and_critical_failure_remain_visible(workspace_setup):
    spec = workspace_setup[0]
    spec['strata']['families'].append('unsampled')
    spec['strata']['required_intersections'].append({'family': 'unsampled', 'department': 'ops'})
    dest, pin, _ = prepare_workspace(workspace_setup)
    _, artifact, _ = ws.open_workspace(dest, pin)
    frozen = {'primary_arm': 'augmented', 'holdout_case_ids': ['invoice1', 'claim2']}
    rows = [original_case('invoice1'), original_case('claim2')]
    rows[1]['arms']['augmented']['stable_success'] = False
    rows[1]['arms']['augmented']['any_wrong'] = True
    member = {'holdout_case_metrics': rows, 'output_only_decision': 'criteria_not_met'}
    result = brief._strata_groups(frozen, member, artifact)
    assert result['group_gates_decision'] == 'criteria_not_met'
    empty = [g for g in result['groups'] if not g['case_count']]
    assert len(empty) == 2
    assert all(g['gates']['case_count'] == 'not_met' and g['arms'] is None for g in empty)
    critical = next(g for g in result['groups'] if g['kind'] == 'critical')
    assert critical['gates']['any_wrong'] == 'not_met'
    assert critical['case_count'] == 1
    assert 'invoice1' not in str(result) and 'unsampled' not in str(result)
    member['output_only_decision'] = 'declared_criteria_met_review_required'
    with pytest.raises(ValueError, match='subgroup failure'):
        brief._strata_groups(frozen, member, artifact)


def test_pooled_only_original_has_no_invented_strata():
    assert brief._strata_groups({}, {}, None) is None
    assert 'No original output strata' in brief._strata_html({'output_strata': None}, 'augmented')


def test_cli_export_and_verify_exact_original_review(chain, tmp_path, capsys):
    args, _, _ = complete(freeze(chain), tmp_path, development=False, blocks=1)
    original = review(args)
    roots, frozen, prep, policies, plan, plan_pin, ri, inputs, entries, evidence = args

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
    target = tmp_path / 'brief'
    flags = [*common, '--policies', write('policies', policies),
             '--delivery-plan', write('plan', plan), '--delivery-plan-sha256', plan_pin,
             '--review-inputs', write('review-inputs', ri), '--closure-index', write('index', index),
             '--operational-evidence', str(evidence),
             '--delivery-review-sha256', original['delivery_handoff_review_sha256'],
             '--bundle', str(target)]
    assert brief.main(['export', *flags]) == 0
    pin = capsys.readouterr().out.strip()
    assert pin == ws.load_json(target / 'brief-receipt.json')['decision_brief_bundle_sha256']
    assert brief.main(['verify', *flags, '--bundle-sha256', pin]) == 0
    assert capsys.readouterr().out.strip() == pin
