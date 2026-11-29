"""Evidence-aware handoff retains original independent blockers and controls."""
import copy

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_evidence_acceptance as acceptance
from evals import task_context_pilot_evidence_handoff as combined
from evals import task_context_pilot_handoff as handoff
from evals import task_context_pilot_relevance as relevance
from evals import task_context_pilot_relevance_adjudication as adj
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_evidence_acceptance import preparation, labels_for, original_inputs
from test_task_context_pilot_handoff import specification, complete, AS_OF, FREEZE, REVIEW
from test_task_context_pilot_input_lineage import chain, build
from test_task_context_pilot_context_evidence import approved
from test_task_context_pilot_enrollment import setup
from test_task_context_pilot_provider_suite import joint_setup, spec_for


def policies(chain, *, unavailable=10000, unknown=False, adjudicated=False, opts=None):
    roots, frozen, prep = preparation(chain)
    opts = opts or {}
    labels = labels_for(prep)
    if unknown:
        for case in labels['cases']:
            for artifact in case['artifacts']:
                for seg in artifact['segments']:
                    seg.update(label='unknown', required=False)
    criteria = relevance.criteria(prep['pins']['context_sha256'], frozen['primary_arm'],
                                   10000, 10000, 10000, unavailable)
    cp = ab.digest(criteria)
    ap = apin = None
    if adjudicated:
        partition = copy.deepcopy(labels)
        for row in partition['cases']:
            row['reviewer_id'] = None
            for artifact in row['artifacts']:
                for segment in artifact['segments']:
                    segment.update(label='unknown', required=False)
        rel_args = acceptance._relevance_args(prep)
        ap = adj.freeze(rel_args, adj.specification(
            partition, 'reviewer_one', 'reviewer_two', 'reviewer_three'), confirmed=True)
        apin = ap['adjudication_plan_sha256']
        first, second = copy.deepcopy(labels), copy.deepcopy(labels)
        for value, who in ((first, 'reviewer_one'), (second, 'reviewer_two')):
            for row in value['cases']:
                row['reviewer_id'] = who
        second['cases'][1]['artifacts'][1]['segments'][0]['required'] = False
        packet = adj.prepare_disputes(rel_args, ap, apin, first, ab.digest(first),
                                     second, ab.digest(second), confirmed=True)
        pp = packet['dispute_packet_sha256']
        decisions = adj.decision_template(ap, apin, packet, pp)
        for row, dispute in zip(decisions['entries'], packet['entries']):
            row.update(**dispute['second'], reason='Independent retained-passage inspection.')
        ri = {'adjudication_plan': ap, 'adjudication_plan_sha256': apin,
              'first': first, 'first_sha256': ab.digest(first),
              'second': second, 'second_sha256': ab.digest(second),
              'packet': packet, 'packet_sha256': pp,
              'decisions': decisions, 'decisions_sha256': ab.digest(decisions)}
    else:
        ri = {'labels': labels, 'labels_sha256': ab.digest(labels)}
    ri.update(criteria=criteria, criteria_sha256=cp)
    ep = acceptance.freeze(roots, frozen, prep, 'adjudicated' if adjudicated else 'single',
                           criteria, cp, ap, apin, **opts, confirmed=True)
    epin = ep['evidence_acceptance_policy_sha256']
    hp = handoff.freeze(roots, frozen, frozen['suite_sha256'], specification(frozen),
                        **opts, confirmed=True)
    hpin = hp['handoff_sha256']
    plan = combined.freeze(roots, frozen, prep, ep, epin, hp, hpin,
                           criteria, cp, ap, apin, **opts, confirmed=True)
    return roots, frozen, prep, plan, plan['evidence_handoff_plan_sha256'], ep, epin, hp, hpin, ri


def collect(base, tmp_path, *, failed=(), incomplete=(), pending=(), blocked=(),
            review_date=REVIEW, opts=None):
    roots, frozen, prep, plan, pin, ep, epin, hp, hpin, ri = base
    opts = opts or {}
    inputs = original_inputs(roots, frozen, failed=failed, incomplete=incomplete)
    accepted = acceptance.review(roots, frozen, prep, ep, epin, ri, inputs, **opts, confirmed=True)
    sp = accepted['original_suite_review_sha256']
    evidence = tmp_path / 'operational-evidence'
    evidence.mkdir(mode=0o700)
    declarations = complete(hp, sp, evidence, pending=pending, blocked=blocked,
                            review_date=review_date)
    dp = ab.digest(declarations)
    original = handoff.review(roots, frozen, frozen['suite_sha256'], hp, hpin, inputs, sp,
                              declarations, dp, evidence, AS_OF, **opts, confirmed=True)
    pins = {'combined_acceptance_sha256': accepted['evidence_acceptance_sha256'],
            'suite_review_sha256': sp, 'handoff_review_sha256': original['handoff_review_sha256']}
    hi = {'declarations': declarations, 'declarations_sha256': dp, 'as_of': AS_OF}
    return (*base, inputs, pins, hi, evidence), accepted, original


def run(args, **opts):
    return combined.review(*args, **opts, confirmed=True)


def test_current_review_preserves_all_original_results(chain, tmp_path):
    base = policies(chain)
    args, accepted, original = collect(base, tmp_path)
    result = run(args)
    assert result['original_combined_acceptance_decision'] == accepted['decision']
    assert result['original_operational_disposition'] == original['handoff_disposition']
    assert result['combined_handoff_disposition'] == 'independent_implementation_review_required'
    assert result['required_obligation_count'] == 12
    assert result['shared_review_actions'] == []
    assert result['action_counts']['independent_implementation_review'] == 2
    assert all(m['combined_disposition'] == result['combined_handoff_disposition'] for m in result['members'])
    assert all(len(m['operational_obligations']) == 6 for m in result['members'])
    assert result['original_reviews_recomputed']
    for key in ('execution_authorized', 'original_reviews_overridden', 'permissions_verified',
                'deployment_readiness_verified', 'business_outcomes_verified', 'semantic_coverage_verified'):
        assert result[key] is False
    assert 'synthetic confidential evidence' not in str(result)
    assert 'reviewer_id' not in str(result)
    assert result == run(args)


@pytest.mark.parametrize('which', ['relevance-fail', 'relevance-unknown', 'operational-block',
                                  'operational-pending', 'operational-expired', 'suite-fail',
                                  'suite-incomplete', 'block-plus-unknown'])
def test_all_original_blockers_remain_visible(chain, tmp_path, which):
    key = ('provider_b', handoff.OBLIGATIONS[0])
    base = policies(chain, unavailable=0 if which == 'relevance-fail' else 10000,
                    unknown=which in ('relevance-unknown', 'block-plus-unknown'))
    args, accepted, original = collect(
        base, tmp_path, failed=('provider_b',) if which == 'suite-fail' else (),
        incomplete=('provider_b',) if which == 'suite-incomplete' else (),
        pending=(key,) if which == 'operational-pending' else (),
        blocked=(key,) if which in ('operational-block', 'block-plus-unknown') else (),
        review_date=FREEZE if which == 'operational-expired' else REVIEW)
    result = run(args)
    expected = ('blocked' if which in ('relevance-fail', 'operational-block', 'suite-fail',
                                       'block-plus-unknown') else 'additional_evidence_required')
    assert result['combined_handoff_disposition'] == expected
    assert result['original_combined_acceptance_decision'] == accepted['decision']
    assert result['original_operational_disposition'] == original['handoff_disposition']
    actions = result['action_counts']
    if which == 'relevance-fail':
        assert actions['review_failed_relevance_gate'] == 1
        assert all(m['combined_disposition'] == 'blocked' for m in result['members'])
    elif which in ('relevance-unknown', 'block-plus-unknown'):
        assert actions['resolve_unknown_relevance_gate'] == 3
    if which in ('operational-block', 'block-plus-unknown'):
        assert actions['resolve_declared_operational_block'] == 1
    elif which == 'operational-pending':
        assert actions['obtain_missing_operational_review'] == 1
    elif which == 'operational-expired':
        assert actions['renew_expired_operational_review'] == 12
    elif which == 'suite-fail':
        assert actions['review_original_suite_failure'] == 1
    elif which == 'suite-incomplete':
        assert actions['resolve_original_suite_evidence'] == 1


def test_cleared_required_allegation_keeps_handoff_unresolved(chain, tmp_path):
    args, accepted, original = collect(policies(chain, adjudicated=True), tmp_path)
    result = run(args)
    assert accepted['cleared_required_allegation_count'] == 1
    assert original['handoff_disposition'] == 'independent_implementation_review_required'
    assert result['combined_handoff_disposition'] == 'additional_evidence_required'
    assert result['action_counts']['review_cleared_required_allegations'] == 1
    assert result['action_counts']['independent_implementation_review'] == 0


@pytest.mark.parametrize('bad', [
    'plan-pin', 'evidence-policy-pin', 'handoff-plan-pin', 'acceptance-result-pin',
    'suite-result-pin', 'handoff-result-pin', 'missing-result-pin', 'changed-date',
    'declaration-pin', 'changed-evidence', 'missing-member-review', 'changed-relevance',
    'changed-policy', 'overlap',
])
def test_exact_original_pins_and_artifacts_required(chain, tmp_path, bad):
    args, _, _ = collect(policies(chain), tmp_path)
    args = list(args)
    if bad == 'plan-pin':
        args[4] = '0'*64
    elif bad == 'evidence-policy-pin':
        args[6] = '0'*64
    elif bad == 'handoff-plan-pin':
        args[8] = '0'*64
    elif bad in ('acceptance-result-pin', 'suite-result-pin', 'handoff-result-pin'):
        key = {'acceptance-result-pin': 'combined_acceptance_sha256',
               'suite-result-pin': 'suite_review_sha256',
               'handoff-result-pin': 'handoff_review_sha256'}[bad]
        args[11][key] = '0'*64
    elif bad == 'missing-result-pin':
        args[11].pop('handoff_review_sha256')
    elif bad == 'changed-date':
        args[12]['as_of'] = '2026-10-21'
    elif bad == 'declaration-pin':
        args[12]['declarations_sha256'] = '0'*64
    elif bad == 'changed-evidence':
        next(args[13].iterdir()).write_bytes(b'changed')
    elif bad == 'missing-member-review':
        args[10].pop('provider_b')
    elif bad == 'changed-relevance':
        args[9]['labels']['cases'][0]['reviewer_id'] = 'other_reviewer'
    elif bad == 'changed-policy':
        args[5]['execution_authorized'] = True
    else:
        args[13] = args[2]['paths']['artifacts']
    with pytest.raises((ValueError, OSError)):
        run(args)


def test_freeze_is_before_attempts_and_refuses_mismatched_policy(chain):
    roots, frozen, prep, _, _, ep, epin, hp, hpin, ri = policies(chain)
    with pytest.raises(ValueError):
        combined.freeze(roots, frozen, prep, ep, '0'*64, hp, hpin,
                        ri['criteria'], ri['criteria_sha256'], confirmed=True)
    member = frozen['members'][0]
    root, wp = roots[member['member_id']], member['workspace_sha256']
    sid = ws.status(root, wp)['next_missing_slot']['slot_id']
    ws.import_attempt(root, wp, sid, 'failed', confirmed=True)
    with pytest.raises(ValueError, match='before attempts'):
        combined.freeze(roots, frozen, prep, ep, epin, hp, hpin,
                        ri['criteria'], ri['criteria_sha256'], confirmed=True)


def test_joint_required_handoff_retains_original_scope(approved, tmp_path):
    registration, returns = tmp_path / 'registration', tmp_path / 'returns'
    registration.mkdir(mode=0o700)
    returns.mkdir(mode=0o700)
    chain, opts = build(approved, joint=True, tmp_path=registration)
    base = policies(chain, opts=opts)
    roots, frozen = base[:2]
    pins = {m['member_id']: m['workspace_sha256'] for m in frozen['members']}
    checks, data, _ = joint_setup((roots, pins, spec_for(roots, pins)), returns)
    review_opts = {'source_data': data, 'options': checks.options, 'reconcile': checks.reconcile}
    args, _, _ = collect(base, tmp_path, opts=review_opts)
    result = run(args, **review_opts)
    assert result['evidence_scope'] == 'joint_required'
    assert result['combined_handoff_disposition'] == 'independent_implementation_review_required'
    with pytest.raises(ValueError):
        run(args)


def test_cli_exact_report(chain, tmp_path, capsys):
    base = policies(chain)
    roots, frozen, prep, plan, pin, ep, epin, hp, hpin, ri = base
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
    for flag, value, digest in (('evidence-policy', ep, epin), ('handoff-plan', hp, hpin)):
        common.extend(('--' + flag, str(write(flag, value)), '--' + flag + '-sha256', digest))
    plan_path = tmp_path / 'combined-plan.json'
    assert combined.main(['freeze', *common, '--criteria', str(write('criteria', ri['criteria'])),
                          '--criteria-sha256', ri['criteria_sha256'],
                          '--output', str(plan_path)]) == 0
    assert capsys.readouterr().out.strip() == pin
    assert ws.load_json(plan_path) == plan
    args, _, _ = collect(base, tmp_path)
    for mid, value in args[10].items():
        collector.save(roots[mid].parent / 'review.json', ws.json_bytes(value))
    tail = ['review', *common, '--combined-plan', str(plan_path), '--combined-plan-sha256', pin,
            '--relevance-inputs', str(write('relevance-inputs', ri)),
            '--result-pins', str(write('result-pins', args[11])),
            '--handoff-inputs', str(write('handoff-inputs', args[12])),
            '--operational-evidence', str(args[13])]
    report = tmp_path / 'report.json'
    assert combined.main([*tail, '--output', str(report)]) == 0
    digest = capsys.readouterr().out.strip()
    assert digest == ws.load_json(report)['evidence_handoff_review_sha256']
    assert combined.main([*tail, '--verify-report', str(report)]) == 0
    assert capsys.readouterr().out.strip() == digest
    report.write_bytes(report.read_bytes() + b'\n')
    with pytest.raises(SystemExit) as exc:
        combined.main([*tail, '--verify-report', str(report)])
    assert exc.value.code == 2
