"""Delivery readiness combines original operational and receipt custody gates."""
import copy

import pytest

from evals import task_context_ablation as ab
from evals import task_context_collector as collector
from evals import task_context_pilot_batch_history as history
from evals import task_context_pilot_delivery_handoff as delivery
from evals import task_context_pilot_evidence_handoff as handoff
from evals import task_context_pilot_history_acceptance as custody
from evals import task_context_pilot_workspace as ws
from test_task_context_pilot_evidence_handoff import policies, collect, run
from test_task_context_pilot_input_lineage import chain, build
from test_task_context_pilot_context_evidence import approved
from test_task_context_pilot_enrollment import setup
from test_task_context_pilot_handoff import FREEZE
from evals import task_context_pilot_handoff as operational
from test_task_context_pilot_history_acceptance import policy, collected
from test_task_context_pilot_batch_history import external_attempt


def freeze(chain, *, scope='all_planned', unknown=False, unavailable=10000,
           adjudicated=False, source_opts=None):
    source_opts = source_opts or {}
    original = policies(chain, unknown=unknown, unavailable=unavailable,
                        adjudicated=adjudicated, opts=source_opts)
    roots, frozen, prep, plan, plan_pin, ep, epin, hp, hpin, ri = original
    base = roots, frozen, frozen['suite_sha256']
    cp, cpin = policy(base, scope, **source_opts)
    values = dict(zip(delivery.POLICY_FIELDS, (plan, plan_pin, ep, epin, hp, hpin, cp, cpin)))
    result = delivery.freeze(
        roots, frozen, prep, values, ri['criteria'], ri['criteria_sha256'],
        ri.get('adjudication_plan'), ri.get('adjudication_plan_sha256'),
        confirmed=True, **source_opts)
    return original, base, values, result, result['delivery_handoff_plan_sha256']


def complete(frozen_delivery, tmp_path, *, development=True, blocks=42, fail=None,
             untracked=False, interrupted=False, blocked=(), review_date=None, source_opts=None,
             review_opts=None):
    original, base, values, plan, pin = frozen_delivery
    source_opts, review_opts = source_opts or {}, review_opts or {}
    hs, entries = collected(base, tmp_path, development=development, blocks=blocks,
                            fail=fail, opts=source_opts)
    if untracked or interrupted:
        external_attempt(base, 'provider_a', interrupted=interrupted)
    kwargs = {'blocked': blocked, 'incomplete': tuple(base[0]), 'opts': review_opts}
    if review_date is not None:
        kwargs['review_date'] = review_date
    args, _, _ = collect(original, tmp_path, **kwargs)
    op = run(args, **review_opts)
    sp = ab.digest(hs)
    h = history.audit(*base, hs, sp, entries, confirmed=True, **source_opts)
    cp = custody.review(
        *base, values['history_policy'], values['history_policy_sha256'], hs, sp,
        entries, h['closed_exchange_history_sha256'], args[10], args[11]['suite_review_sha256'],
        confirmed=True, **review_opts)
    ri = {
        'relevance_inputs': original[-1], 'result_pins': args[11], 'handoff_inputs': args[12],
        'history_specification': hs, 'history_specification_sha256': sp,
        'history_review_sha256': h['closed_exchange_history_sha256'],
        'original_review_pins': {'evidence_handoff_review_sha256': op['evidence_handoff_review_sha256'],
                                 'history_acceptance_sha256': cp['history_acceptance_sha256']},
    }
    return (*original[:3], values, plan, pin, ri, args[10], entries, args[13]), op, cp


def review(args, **opts):
    return delivery.review(*args, confirmed=True, **opts)


def test_complete_delivery_keeps_original_independent_review_requirement(chain, tmp_path):
    args, original, receipts = complete(freeze(chain), tmp_path)
    result = review(args)
    assert result['delivery_handoff_disposition'] == 'independent_implementation_review_required'
    assert result['original_evidence_handoff_disposition'] == original['combined_handoff_disposition']
    assert result['original_receipt_acceptance_decision'] == receipts['decision']
    assert result['required_receipt_counts']['covered_terminal'] == 36
    assert result['action_counts']['independent_implementation_review'] == 2
    assert all(not m['receipt_review_actions'] for m in result['members'])
    assert not result['execution_authorized'] and not result['original_reviews_overridden']
    assert result == review(args)


@pytest.mark.parametrize('which', ['missing', 'untracked', 'interrupted', 'failed',
                                  'blocked-and-missing', 'unknown', 'expired'])
def test_combined_worklist_preserves_failures_and_unresolved_receipt_gaps(chain, tmp_path, which):
    frozen_delivery = freeze(chain, unknown=which == 'unknown')
    args, op, receipts = complete(
        frozen_delivery, tmp_path, development=which not in
        ('missing', 'untracked', 'interrupted', 'blocked-and-missing'),
        untracked=which == 'untracked', interrupted=which == 'interrupted',
        fail='provider_b' if which == 'failed' else None,
        blocked=(('provider_b', operational.OBLIGATIONS[0]),) if which == 'blocked-and-missing' else (),
        review_date=FREEZE if which == 'expired' else None)
    result = review(args)
    expected = ('blocked' if which in ('failed', 'blocked-and-missing')
                else 'additional_evidence_required')
    assert result['delivery_handoff_disposition'] == expected
    assert result['original_evidence_handoff_disposition'] == op['combined_handoff_disposition']
    assert result['original_receipt_acceptance_decision'] == receipts['decision']
    counts = result['action_counts']
    if which in ('missing', 'untracked', 'interrupted', 'blocked-and-missing'):
        assert counts['review_missing_required_attempt'] > 0
        assert counts['independent_implementation_review'] == 0
    if which == 'untracked':
        assert counts['review_uncovered_terminal_receipt'] == 1
    elif which == 'interrupted':
        assert counts['investigate_interrupted_attempt'] == 1
    elif which == 'failed':
        assert counts['review_original_suite_failure'] == 1
    elif which == 'unknown':
        assert counts['resolve_unknown_relevance_gate'] == 3
    elif which == 'expired':
        assert counts['renew_expired_operational_review'] == 12


def test_holdout_only_policy_does_not_invent_development_completion(chain, tmp_path):
    args, original, receipts = complete(freeze(chain, scope='holdout'), tmp_path, development=False)
    result = review(args)
    assert result['required_receipt_scope'] == 'holdout'
    assert result['required_receipt_counts']['covered_terminal'] == 24
    assert result['all_planned_receipt_counts']['missing'] == 12
    assert result['delivery_handoff_disposition'] == original['combined_handoff_disposition']
    assert not result['deployment_readiness_verified']


def test_exact_original_pins_and_disjoint_custody_required(chain, tmp_path):
    args, _, _ = complete(freeze(chain), tmp_path, development=False, blocks=1)
    for field in delivery.PIN_FIELDS:
        bad = list(args)
        bad[6] = copy.deepcopy(args[6])
        bad[6]['original_review_pins'][field] = '0'*64
        with pytest.raises(ValueError):
            review(bad)
    bad = list(args)
    bad[5] = '0'*64
    with pytest.raises(ValueError):
        review(bad)
    bad = list(args)
    bad[9] = args[8]['holdout']['returns']
    with pytest.raises(ValueError, match='disjoint'):
        review(bad)
    values, ri = args[3], args[6]['relevance_inputs']
    with pytest.raises(ValueError, match='before collecting'):
        delivery.freeze(*args[:3], values, ri['criteria'], ri['criteria_sha256'], confirmed=True)


def test_cli_freeze_and_review_exact_report(chain, tmp_path, capsys):
    original, base, values, plan, pin = frozen_delivery = freeze(chain)
    roots, frozen, prep = original[:3]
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
    common.extend(('--policies', write('policies', values)))
    target = tmp_path / 'delivery-plan.json'
    ri = original[-1]
    assert delivery.main(['freeze', *common, '--criteria', write('criteria', ri['criteria']),
                          '--criteria-sha256', ri['criteria_sha256'], '--output', str(target)]) == 0
    assert capsys.readouterr().out.strip() == pin
    assert ws.load_json(target) == plan
    args, _, _ = complete(frozen_delivery, tmp_path, development=False, blocks=1)
    for mid, value in args[7].items():
        collector.save(roots[mid].parent / 'review.json', ws.json_bytes(value))
    index = {eid: {k: str(v) if k in ('exchange', 'returns') else write(eid + '-' + k, v)
                   for k, v in entry.items()} for eid, entry in args[8].items()}
    tail = ['review', *common, '--delivery-plan', str(target), '--delivery-plan-sha256', pin,
            '--review-inputs', write('review-inputs', args[6]), '--closure-index', write('index', index),
            '--operational-evidence', str(args[9])]
    report = tmp_path / 'delivery.json'
    assert delivery.main([*tail, '--output', str(report)]) == 0
    rp = capsys.readouterr().out.strip()
    assert rp == ws.load_json(report)['delivery_handoff_review_sha256']
    assert delivery.main([*tail, '--verify-report', str(report)]) == 0
    assert capsys.readouterr().out.strip() == rp
