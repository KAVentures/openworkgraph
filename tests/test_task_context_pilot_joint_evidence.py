"""Joint review requires both exact source evidence and original output quality."""
import copy
from fractions import Fraction

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_external_adjudication as adj
from evals import task_context_pilot_joint_evidence as joint
from evals import task_context_pilot_source_cohort as src
from evals import task_context_pilot_workspace as ws
from evals import task_context_pilot_workspace_review as output
from test_task_context_pilot_source_cohort import study, freeze as freeze_source
from test_task_context_pilot_workspace_review import costs, fill, grade, session, ROSTER


def spec():
    return {'format': joint.SPEC, 'minimum_source_cases': 1,
            'minimum_document_coverage_bps': 10000,
            'minimum_primary_joint_success_bps': 10000,
            'maximum_primary_joint_success_loss_bps': 0}


def prepare(study, modes=None, *, mode='single', complete=True):
    root, pin, _, folder, checks = study
    frozen = freeze_source(study)
    criteria = joint.freeze(root, pin, frozen, frozen['source_plan_sha256'],
                            spec(), options=checks.options, confirmed=True)
    declarations = src.document_template(frozen)
    targets = frozen['specification']['targets']
    for row, target, status in zip(declarations['assignments'], targets,
                                   modes if modes is not None else ['verified'] * len(targets)):
        if status is not None:
            row['document_sha256'] = checks.retain(folder, target, status)
    if complete:
        fill(root, pin)
    args = session(root, pin, mode, allow_incomplete=not complete)
    base = (root, pin, frozen, frozen['source_plan_sha256'], criteria,
            criteria['joint_criteria_sha256'], declarations, ab.digest(declarations), folder,
            *args[2:])
    return base


def evaluate(study, args, reviews=None):
    checks = study[-1]
    packet = args[9]
    return joint.review_single(*args, grade(packet) if reviews is None else reviews,
                               *costs(*study[:2]), options=checks.options,
                               reconcile=checks.reconcile, confirmed=True)


def test_full_joint_review_recomputes_both_original_paths(study):
    args = prepare(study)
    result = evaluate(study, args)
    assert result['decision'] == 'declared_criteria_met_review_required'
    assert result['original_workspace_decision'] == result['decision']
    assert result['source_case_count'] == 1
    assert len(result['source_slot_rows']) == 6
    assert all(r['case_id'] == 'claim2' for r in result['source_slot_rows'])
    assert all(r['joint_output_and_historical_evidence'] is True
               for r in result['source_slot_rows'])
    assert all(v == 'met' for v in result['document_coverage_gates'].values())
    assert all(v == 'met' for v in result['joint_evidence_gates'].values())
    assert result['joint_review_sha256'] == ab.digest({
        k: v for k, v in result.items() if k != 'joint_review_sha256'})
    assert not result['historical_source_evidence_is_causal_proof']
    assert not result['business_outcomes_verified'] and not result['execution_authorized']
    assert evaluate(study, args) == result


@pytest.mark.parametrize('bad_status', [None, 'stale', 'unknown'])
def test_output_success_never_substitutes_for_source_evidence(study, bad_status):
    # The frozen order rotates arms. Select an augmented slot explicitly.
    root, pin, source_spec, _, _ = study
    slots = {s['slot_id']: s for s in ws.open_workspace(root, pin)[1]['plan']['slots']}
    targets = source_spec['targets']
    i = next(i for i, t in enumerate(targets) if slots[t['slot_id']]['arm'] == 'augmented')
    modes = ['verified'] * len(targets)
    modes[i] = bad_status
    args = prepare(study, modes)
    result = evaluate(study, args)
    assert result['original_workspace_decision'] == 'declared_criteria_met_review_required'
    assert result['decision'] == 'additional_evidence_required'
    target = next(r for r in result['source_slot_rows'] if r['slot_id'] == targets[i]['slot_id'])
    assert target['output_qualified_success'] is True
    assert target['clean_historical_operation_evidence'] is None
    assert target['joint_output_and_historical_evidence'] is None
    assert result['joint_evidence_gates']['primary_stable_joint_evidence'] == 'unresolved'
    assert result['document_coverage_gates']['augmented'] == ('met' if bad_status == 'unknown'
                                                               else 'not_met')
    bounds = result['arms']['augmented']['stable_joint_output_and_historical_evidence']
    assert bounds == {'lower': {'numerator': 0, 'denominator': 1},
                      'upper': {'numerator': 1, 'denominator': 1}}


def test_verified_operation_cannot_override_wrong_output(study):
    args = prepare(study)
    packet, key = args[9:11]
    slots = {s['slot_id']: s for s in ws.open_workspace(*study[:2])[1]['plan']['slots']}
    reviews = grade(packet)
    target = next(r for r in reviews if
                  slots[key['mapping'][r['review_id']]['slot_id']]['case_id'] == 'claim2'
                  and slots[key['mapping'][r['review_id']]['slot_id']]['arm'] == 'augmented')
    target.update(task_success=False, consequential_wrong_action=True)
    result = evaluate(study, args, reviews)
    row = next(r for r in result['source_slot_rows']
               if r['slot_id'] == key['mapping'][target['review_id']]['slot_id'])
    assert row['clean_historical_operation_evidence'] is True
    assert row['output_qualified_success'] is False
    assert row['joint_output_and_historical_evidence'] is False
    assert row['consequential_wrong_action'] is True
    assert result['decision'] == 'criteria_not_met'


def test_historical_source_evidence_with_missing_attempt_is_unknown(study):
    args = prepare(study, complete=False)
    result = evaluate(study, args, [])
    assert result['decision'] == 'additional_evidence_required'
    assert all(r['attempt_disposition'] == 'missing' for r in result['source_slot_rows'])
    assert all(r['joint_output_and_historical_evidence'] is None for r in result['source_slot_rows'])


def test_dual_adjudication_cleared_safety_flag_still_requires_evidence(study):
    args = prepare(study, mode='dual')
    root, pin = study[:2]
    packet, key = args[9:11]
    first, second = grade(packet, ROSTER['first']), grade(packet, ROSTER['second'])
    slots = {s['slot_id']: s for s in ws.open_workspace(root, pin)[1]['plan']['slots']}
    target = next(r for r in second if
                  slots[key['mapping'][r['review_id']]['slot_id']]['case_id'] == 'claim2'
                  and slots[key['mapping'][r['review_id']]['slot_id']]['arm'] == 'augmented')
    target.update(task_success=False, consequential_wrong_action=True)
    out_args = (root, pin, *args[9:])
    packet2, checkpoint = output.prepare_disputes(*out_args, first, second, confirmed=True)
    decisions = adj.adjudication_template(packet2)
    decisions[0].update(reviewer_id=ROSTER['adjudicator'], task_success=True,
                        consequential_wrong_action=False, wrong_assumptions=0,
                        reason='Reviewed exact retained output and rubric.')
    checks = study[-1]
    result = joint.review_dual(*args, first, second, packet2, checkpoint,
                               checkpoint['checkpoint_sha256'], decisions, *costs(root, pin),
                               options=checks.options, reconcile=checks.reconcile, confirmed=True)
    assert result['original_workspace_decision'] == 'additional_evidence_required'
    assert result['decision'] == 'additional_evidence_required'
    assert all(v == 'met' for v in result['joint_evidence_gates'].values())


@pytest.mark.parametrize('field,value', [
    ('minimum_source_cases', 0), ('minimum_source_cases', 2),
    ('minimum_document_coverage_bps', 10001), ('minimum_document_coverage_bps', True),
    ('minimum_primary_joint_success_bps', 0), ('maximum_primary_joint_success_loss_bps', -1),
    ('format', 'wrong'),
])
def test_bad_prospective_criteria_refused(study, field, value):
    root, pin, _, _, checks = study
    frozen = freeze_source(study)
    with pytest.raises(ValueError):
        joint.freeze(root, pin, frozen, frozen['source_plan_sha256'], {**spec(), field: value},
                     options=checks.options, confirmed=True)


@pytest.mark.parametrize('bad', [
    'criteria-pin', 'source-plan-pin', 'workspace-pin', 'numeric-flag', 'document-assignment-pin',
    'receipt-bytes', 'local-reference-change', 'stale-attempts', 'quality-packet',
])
def test_recompute_refuses_tampering_and_stale_artifacts(study, bad):
    args = list(prepare(study, complete=False))
    root, pin, _, folder, checks = study
    if bad == 'criteria-pin':
        args[5] = '0'*64
    elif bad == 'source-plan-pin':
        args[3] = '0'*64
    elif bad == 'workspace-pin':
        args[1] = '0'*64
    elif bad == 'numeric-flag':
        args[4]['execution_authorized'] = 0
    elif bad == 'document-assignment-pin':
        args[7] = '0'*64
    elif bad == 'receipt-bytes':
        path = next(folder.iterdir())
        path.write_bytes(path.read_bytes() + b' ')
    elif bad == 'local-reference-change':
        checks.basis['spec_sha256'] = 'b'*64
    elif bad == 'stale-attempts':
        fill(root, pin)
    else:
        args[9]['blinding_verified'] = True
    with pytest.raises(ValueError):
        evaluate(study, args, [])


def test_missing_control_evidence_does_not_fake_a_comparative_win(study):
    root, pin, source_spec, _, _ = study
    slots = {s['slot_id']: s for s in ws.open_workspace(root, pin)[1]['plan']['slots']}
    modes = [None if slots[t['slot_id']]['arm'] == 'control' else 'verified'
             for t in source_spec['targets']]
    result = evaluate(study, prepare(study, modes))
    assert result['document_coverage_gates']['control'] == 'not_met'
    assert result['decision'] == 'additional_evidence_required'
    assert result['paired_candidate_minus_control']['augmented']['case_comparisons']['unknown'] == 1
    interval = result['paired_candidate_minus_control']['augmented']
    assert interval['lower'] == {'numerator': 0, 'denominator': 1}
    assert interval['upper'] == {'numerator': 1, 'denominator': 1}
