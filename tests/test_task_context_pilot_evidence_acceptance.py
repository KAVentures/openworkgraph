"""Combined evidence acceptance cannot hide original suite or relevance failures."""
import copy

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_evidence_acceptance as acceptance
from evals import task_context_pilot_relevance as relevance
from evals import task_context_pilot_relevance_adjudication as adj
from evals import task_context_pilot_provider_suite as suite
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_input_lineage import build, chain
from test_task_context_pilot_context_evidence import approved
from test_task_context_pilot_enrollment import setup
from test_task_context_pilot_provider_suite import all_inputs, joint_setup, spec_for


def preparation(chain):
    roots, frozen, *remaining = chain
    return roots, frozen, dict(zip(acceptance.PREPARATION, remaining))


def labels_for(prep):
    args = acceptance._relevance_args(prep)
    labels = relevance.template(*args, confirmed=True)
    for row in labels['cases']:
        row['reviewer_id'] = 'passage_reviewer'
        for artifact in row['artifacts']:
            if not artifact['segments']:
                continue
            raw = (args[2] / row['case_id'] / (artifact['artifact_id'] + '.txt')).read_bytes()
            if artifact['artifact_id'] == 'extra':
                artifact['segments'][0].update(label='irrelevant')
            else:
                split = raw.index(b'\n')
                artifact['segments'] = [
                    {'start': 0, 'end': split, 'label': 'relevant', 'required': True},
                    {'start': split, 'end': len(raw), 'label': 'irrelevant', 'required': False},
                ]
    return labels


def original_inputs(roots, frozen, *, failed=(), incomplete=()):
    pins = {m['member_id']: m['workspace_sha256'] for m in frozen['members']}
    return all_inputs((roots, pins, frozen['specification']), frozen['specification']['review_mode'],
                      failed=failed, incomplete=incomplete)


def single(chain, *, failed=(), incomplete=(), unavailable=10000, unknown=False):
    roots, frozen, prep = preparation(chain)
    labels = labels_for(prep)
    if unknown:
        for row in labels['cases']:
            for artifact in row['artifacts']:
                for seg in artifact['segments']:
                    seg.update(label='unknown', required=False)
    criteria = relevance.criteria(prep['pins']['context_sha256'], frozen['primary_arm'],
                                   10000, 10000, 10000, unavailable)
    policy = acceptance.freeze(roots, frozen, prep, 'single', criteria, ab.digest(criteria), confirmed=True)
    inputs = {'labels': labels, 'labels_sha256': ab.digest(labels),
              'criteria': criteria, 'criteria_sha256': ab.digest(criteria)}
    return roots, frozen, prep, policy, policy['evidence_acceptance_policy_sha256'], inputs, original_inputs(
        roots, frozen, failed=failed, incomplete=incomplete)


def review(args, **opts):
    return acceptance.review(*args, confirmed=True, **opts)


def test_combined_success_recomputes_original_complete_reviews(chain):
    args = single(chain)
    result = review(args)
    assert result['decision'] == 'declared_criteria_met_review_required'
    assert result['original_suite_decision'] == result['relevance_decision'] == result['decision']
    assert result['unique_holdout_cases'] == 2 and result['provider_count'] == 2
    assert result['retained_input_lineage_recomputed'] and result['original_suite_review_recomputed']
    assert not result['original_suite_overridden'] and not result['execution_authorized']
    assert not result['deployment_readiness_verified'] and not result['semantic_coverage_verified']
    assert result['cleared_required_allegation_count'] is None
    original = suite.review(args[0], args[1], args[1]['suite_sha256'], args[-1], confirmed=True)
    assert original['suite_review_sha256'] == result['original_suite_review_sha256']
    assert result == review(args)


@pytest.mark.parametrize('failed,unknown,unavailable,expected', [
    (True, False, 10000, 'criteria_not_met'),
    (False, False, 0, 'criteria_not_met'),
    (False, True, 10000, 'additional_evidence_required'),
    (True, True, 10000, 'criteria_not_met'),
])
def test_failure_dominates_unresolved_and_preserves_original_decisions(chain, failed, unknown,
                                                                 unavailable, expected):
    args = single(chain, failed=('provider_a',) if failed else (), unknown=unknown,
                  unavailable=unavailable)
    result = review(args)
    assert result['decision'] == expected
    assert result['original_suite_decision'] == (
        'criteria_not_met' if failed else 'declared_criteria_met_review_required')
    assert result['relevance_decision'] == (
        'criteria_not_met' if unavailable == 0 else
        'additional_evidence_required' if unknown else 'declared_criteria_met_review_required')


def test_policy_must_be_frozen_before_attempts_and_match_primary_arm(chain):
    roots, frozen, prep = preparation(chain)
    pin = prep['pins']['context_sha256']
    wrong = relevance.criteria(pin, 'observed' if frozen['primary_arm'] == 'augmented' else 'augmented',
                               10000, 10000, 10000, 10000)
    with pytest.raises(ValueError):
        acceptance.freeze(roots, frozen, prep, 'single', wrong, ab.digest(wrong), confirmed=True)
    criteria = relevance.criteria(pin, frozen['primary_arm'], 10000, 10000, 10000, 10000)
    member = frozen['members'][0]
    root, wp = roots[member['member_id']], member['workspace_sha256']
    sid = ws.status(root, wp)['next_missing_slot']['slot_id']
    ws.import_attempt(root, wp, sid, 'failed', confirmed=True)
    with pytest.raises(ValueError, match='before attempts'):
        acceptance.freeze(roots, frozen, prep, 'single', criteria, ab.digest(criteria), confirmed=True)


@pytest.mark.parametrize('bad', [
    'policy-pin', 'changed-policy', 'criteria', 'labels', 'context', 'workspace',
    'missing-member-review', 'extra-relevance-input', 'scope',
])
def test_independent_pins_and_original_review_population_required(chain, bad):
    args = list(single(chain))
    if bad == 'policy-pin':
        args[4] = '0'*64
    elif bad == 'changed-policy':
        args[3]['execution_authorized'] = True
    elif bad == 'criteria':
        args[5]['criteria']['min_recall_bps'] = 0
        args[5]['criteria_sha256'] = ab.digest(args[5]['criteria'])
    elif bad == 'labels':
        args[5]['labels']['cases'][0]['reviewer_id'] = 'changed'
    elif bad == 'context':
        (args[2]['paths']['contexts'] / 'invoice1' / 'control.context').write_bytes(b'changed')
    elif bad == 'workspace':
        (args[0]['provider_a'] / 'inputs' / 'invoice1' / 'control.request').write_bytes(b'changed')
    elif bad == 'missing-member-review':
        args[-1].pop('provider_b')
    elif bad == 'extra-relevance-input':
        args[5]['adjudication_plan'] = None
    else:
        args[3]['evidence_scope'] = 'joint_required'
        args[3]['evidence_acceptance_policy_sha256'] = ab.digest({
            k: v for k, v in args[3].items() if k != 'evidence_acceptance_policy_sha256'})
        args[4] = args[3]['evidence_acceptance_policy_sha256']
    with pytest.raises((ValueError, OSError)):
        review(args)


def test_adjudicated_mode_retains_cleared_required_allegation(chain):
    roots, frozen, prep = preparation(chain)
    args = acceptance._relevance_args(prep)
    labels = labels_for(prep)
    partition = copy.deepcopy(labels)
    for row in partition['cases']:
        row['reviewer_id'] = None
        for artifact in row['artifacts']:
            for segment in artifact['segments']:
                segment.update(label='unknown', required=False)
    plan = adj.freeze(args, adj.specification(partition, 'reviewer_one', 'reviewer_two', 'reviewer_three'),
                      confirmed=True)
    pin = plan['adjudication_plan_sha256']
    criteria = relevance.criteria(args[4], frozen['primary_arm'], 10000, 10000, 10000, 10000)
    policy = acceptance.freeze(roots, frozen, prep, 'adjudicated', criteria, ab.digest(criteria),
                               plan, pin, confirmed=True)
    first, second = copy.deepcopy(labels), copy.deepcopy(labels)
    for role, value in (('reviewer_one', first), ('reviewer_two', second)):
        for row in value['cases']:
            row['reviewer_id'] = role
    second['cases'][1]['artifacts'][1]['segments'][0]['required'] = False
    packet = adj.prepare_disputes(args, plan, pin, first, ab.digest(first), second, ab.digest(second),
                                 confirmed=True)
    pp = packet['dispute_packet_sha256']
    decisions = adj.decision_template(plan, pin, packet, pp)
    for entry, dispute in zip(decisions['entries'], packet['entries']):
        entry.update(**dispute['second'], reason='Independent retained-passage inspection.')
    inputs = {'adjudication_plan': plan, 'adjudication_plan_sha256': pin,
              'first': first, 'first_sha256': ab.digest(first), 'second': second,
              'second_sha256': ab.digest(second), 'packet': packet, 'packet_sha256': pp,
              'decisions': decisions, 'decisions_sha256': ab.digest(decisions),
              'criteria': criteria, 'criteria_sha256': ab.digest(criteria)}
    base = (roots, frozen, prep, policy, policy['evidence_acceptance_policy_sha256'], inputs,
            original_inputs(roots, frozen))
    result = review(base)
    assert result['original_suite_decision'] == result['original_relevance_decision'] == 'declared_criteria_met_review_required'
    assert result['relevance_decision'] == result['decision'] == 'additional_evidence_required'
    assert result['cleared_required_allegation_count'] == 1
    assert result['relevance_mode'] == 'adjudicated'


def test_joint_required_scope_is_recomputed_and_not_bypassed(approved, tmp_path):
    registration, returns = tmp_path / 'registration', tmp_path / 'returns'
    registration.mkdir(mode=0o700)
    returns.mkdir(mode=0o700)
    chain, opts = build(approved, joint=True, tmp_path=registration)
    roots, frozen, prep = preparation(chain)
    labels = labels_for(prep)
    criteria = relevance.criteria(prep['pins']['context_sha256'], frozen['primary_arm'],
                                   10000, 10000, 10000, 10000)
    policy = acceptance.freeze(roots, frozen, prep, 'single', criteria, ab.digest(criteria),
                               **opts, confirmed=True)
    pins = {m['member_id']: m['workspace_sha256'] for m in frozen['members']}
    checks, data, _ = joint_setup((roots, pins, spec_for(roots, pins)), returns)
    inputs = {'labels': labels, 'labels_sha256': ab.digest(labels),
              'criteria': criteria, 'criteria_sha256': ab.digest(criteria)}
    args = (roots, frozen, prep, policy, policy['evidence_acceptance_policy_sha256'], inputs,
            original_inputs(roots, frozen))
    result = review(args, source_data=data, options=checks.options, reconcile=checks.reconcile)
    assert result['evidence_scope'] == 'joint_required'
    assert result['decision'] == 'declared_criteria_met_review_required'
    with pytest.raises(ValueError):
        review(args)
    row = data['provider_b']['assignments']['assignments'][0]
    (data['provider_b']['documents_dir'] / (row['document_sha256'] + '.json')).unlink()
    row['document_sha256'] = None
    data['provider_b']['assignments_sha256'] = ab.digest(data['provider_b']['assignments'])
    result = review(args, source_data=data, options=checks.options, reconcile=checks.reconcile)
    assert result['original_suite_decision'] == result['decision'] == 'additional_evidence_required'


def test_cli_freeze_review_and_exact_report(chain, tmp_path, capsys):
    roots, frozen, prep = preparation(chain)
    labels = labels_for(prep)
    criteria = relevance.criteria(prep['pins']['context_sha256'], frozen['primary_arm'],
                                   10000, 10000, 10000, 10000)
    def write(name, value):
        path = tmp_path / (name + '.json')
        collector.save(path, ws.json_bytes(value))
        return path
    common = ['--members', str(next(iter(roots.values())).parent.parent),
              '--suite', str(write('suite', frozen)), '--confirm-local']
    for k in acceptance.PREPARATION:
        if k != 'paths':
            common.extend(('--' + k.replace('_', '-'), str(write(k, prep[k]))))
    for k, path in prep['paths'].items():
        common.extend(('--' + k, str(path)))
    policy_path = tmp_path / 'policy.json'
    assert acceptance.main(['freeze', *common, '--mode', 'single',
                            '--criteria', str(write('criteria', criteria)),
                            '--criteria-sha256', ab.digest(criteria),
                            '--output', str(policy_path)]) == 0
    pin = capsys.readouterr().out.strip()
    inputs = original_inputs(roots, frozen)
    for mid, value in inputs.items():
        collector.save(roots[mid].parent / 'review.json', ws.json_bytes(value))
    rel = {'labels': labels, 'labels_sha256': ab.digest(labels), 'criteria': criteria,
           'criteria_sha256': ab.digest(criteria)}
    tail = ['review', *common, '--policy', str(policy_path), '--policy-sha256', pin,
            '--relevance-inputs', str(write('relevance-inputs', rel))]
    report = tmp_path / 'combined.json'
    assert acceptance.main([*tail, '--output', str(report)]) == 0
    digest = capsys.readouterr().out.strip()
    assert digest == ws.load_json(report)['evidence_acceptance_sha256']
    assert acceptance.main([*tail, '--verify-report', str(report)]) == 0
    assert capsys.readouterr().out.strip() == digest
    report.write_bytes(report.read_bytes() + b'\n')
    with pytest.raises(SystemExit) as exc:
        acceptance.main([*tail, '--verify-report', str(report)])
    assert exc.value.code == 2
