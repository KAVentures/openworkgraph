"""Optional combined exact evidence and output acceptance for enterprise pilots.

Freeze the retained preparation lineage and declared relevance policy, then
recompute the original full provider suite and exact passage review. No original
suite gate is replaced; no approval, provider invocation, or causal ROI claim.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_gate as gate
from . import task_context_pilot_input_lineage as lineage
from . import task_context_pilot_provider_suite as suite
from . import task_context_pilot_relevance as relevance
from . import task_context_pilot_relevance_adjudication as adjudication
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output
from . import task_context_pilot_replay as replay

POLICY = 'openworkgraph.task-context-evidence-acceptance-policy.v1'
FORMAT = 'openworkgraph.task-context-evidence-acceptance-review.v1'
PREPARATION = ('enrollment_spec', 'evidence_spec', 'context_plan', 'request_plan',
               'enrollment_plan', 'pins', 'paths')
SINGLE = ('labels', 'labels_sha256', 'criteria', 'criteria_sha256')
ADJUDICATED = ('adjudication_plan', 'adjudication_plan_sha256', 'first', 'first_sha256',
               'second', 'second_sha256', 'packet', 'packet_sha256', 'decisions',
               'decisions_sha256', 'criteria', 'criteria_sha256')
DECISIONS = ('criteria_not_met', 'additional_evidence_required',
             'declared_criteria_met_review_required')
MODES = ('single', 'adjudicated')
require = ab.require


def _preparation(preparation):
    gate.exact(preparation, PREPARATION, 'original retained preparation')
    return tuple(preparation[k] for k in PREPARATION)


def _relevance_args(preparation):
    p = preparation
    paths = p['paths']
    return (p['enrollment_spec'], p['evidence_spec'], paths['artifacts'], p['context_plan'],
            p['pins']['context_sha256'], paths['contexts'])


def _policy(roots, frozen, preparation, mode, criteria, criteria_pin, adjudication_plan,
            adjudication_pin, *, source_inputs, options):
    require(mode in MODES, 'Explicit single or adjudicated relevance review mode required')
    original = lineage.audit(roots, frozen, *_preparation(preparation),
                             source_inputs=source_inputs, options=options, confirmed=True)
    context_pin = preparation['pins']['context_sha256']
    relevance._criteria(criteria, criteria_pin, context_pin)
    require(criteria['primary_arm'] == frozen['primary_arm'],
            'Relevance primary arm differs from original suite')
    if mode == 'adjudicated':
        require(adjudication_plan is not None and ab.pin(adjudication_pin),
                'Independently retained common partition and adjudicator roster required')
        adjudication._verify(_relevance_args(preparation), adjudication_plan, adjudication_pin)
    else:
        require(adjudication_plan is None and adjudication_pin is None,
                'Single relevance mode cannot contain an adjudication plan')
    body = {
        'format': POLICY, 'suite_sha256': preparation['pins']['suite_sha256'],
        'input_lineage_sha256': original['input_lineage_sha256'],
        'context_plan_sha256': context_pin, 'request_plan_sha256': preparation['pins']['request_sha256'],
        'enrollment_sha256': preparation['pins']['enrollment_sha256'],
        'relevance_mode': mode, 'relevance_criteria_sha256': criteria_pin,
        'adjudication_plan_sha256': adjudication_pin, 'primary_arm': frozen['primary_arm'],
        'evidence_scope': frozen['specification']['evidence_scope'],
        'output_review_mode': frozen['specification']['review_mode'],
        'holdout_case_ids': list(frozen['holdout_case_ids']),
        'prospective_registration_verified': False, 'execution_authorized': False,
    }
    result = {**body, 'evidence_acceptance_policy_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def freeze(roots, frozen, preparation, mode, criteria, criteria_pin, adjudication_plan=None,
           adjudication_pin=None, *, source_inputs=None, options=None, confirmed=False):
    """Freeze the optional additional evidence gate without changing original suite."""
    require(confirmed is True, 'Explicit approval of additional evidence acceptance policy required')
    _preparation(preparation)
    # The original enrollment pipeline required a pristine workspace before
    # finalizing the suite. This optional gate must also be frozen before
    # attempt collection; the policy itself is not a trusted timestamp.
    statuses = {m['member_id']: ws.status(roots[m['member_id']], m['workspace_sha256'])
                for m in frozen['members']}
    require(all(s['dispositions']['missing'] == s['planned_attempt_count']
                for s in statuses.values()), 'Freeze additional relevance policy before attempts')
    result = _policy(roots, frozen, preparation, mode, criteria, criteria_pin,
                     adjudication_plan, adjudication_pin, source_inputs=source_inputs, options=options)
    require(all(ws.status(roots[m['member_id']], m['workspace_sha256']) == statuses[m['member_id']]
                for m in frozen['members']), 'Attempt inventory changed during policy freeze')
    return result


def _verify_policy(roots, frozen, preparation, policy, pin, review_inputs, *, source_inputs, options):
    require(isinstance(policy, dict) and ab.pin(pin)
            and policy.get('evidence_acceptance_policy_sha256') == pin
            and ab.digest({k: v for k, v in policy.items() if k != 'evidence_acceptance_policy_sha256'}) == pin,
            'Additional evidence policy or independent digest changed')
    mode = policy['relevance_mode']
    require(mode in MODES, 'Invalid original relevance review mode')
    gate.exact(review_inputs, SINGLE if mode == 'single' else ADJUDICATED, 'original relevance inputs')
    expected = _policy(roots, frozen, preparation, mode, review_inputs['criteria'],
                       review_inputs['criteria_sha256'], review_inputs.get('adjudication_plan'),
                       review_inputs.get('adjudication_plan_sha256'), source_inputs=source_inputs,
                       options=options)
    require(ws.same_json(policy, expected), 'Additional evidence policy no longer reproduces')
    return expected


def _review_relevance(preparation, policy, inputs):
    args = _relevance_args(preparation)
    if policy['relevance_mode'] == 'single':
        result = relevance.review(*args, *(inputs[k] for k in SINGLE), confirmed=True)
        return result, result['relevance_review_sha256'], result['decision'], None
    result, final = adjudication.review(args, *(inputs[k] for k in ADJUDICATED), confirmed=True)
    return (result['original_relevance_review'], result['adjudicated_relevance_sha256'],
            result['decision'], result['cleared_required_allegation_count'])


def _source_inputs(frozen, source_data):
    if frozen['specification']['evidence_scope'] == 'output_only':
        require(source_data is None, 'Output-only suite does not accept joint source data')
        return None
    require(isinstance(source_data, dict) and set(source_data) == {
        m['member_id'] for m in frozen['members']}, 'Complete joint source data required')
    return {mid: {k: row[k] for k in ('source_plan', 'joint_criteria')}
            for mid, row in source_data.items()}


def _combine(a, b):
    require(a in DECISIONS and b in DECISIONS, 'Unknown original decision')
    if 'criteria_not_met' in (a, b):
        return 'criteria_not_met'
    if 'additional_evidence_required' in (a, b):
        return 'additional_evidence_required'
    return 'declared_criteria_met_review_required'


@replay.unchanged_sources
def review(roots, frozen, preparation, policy, policy_pin, relevance_inputs, suite_inputs, *,
           source_data=None, options=None, reconcile=None, confirmed=False):
    """Recompute both complete original reviews; preserve every original failure."""
    require(confirmed is True, 'Explicit private combined acceptance review required')
    _preparation(preparation)
    source_inputs = _source_inputs(frozen, source_data)
    _verify_policy(roots, frozen, preparation, policy, policy_pin, relevance_inputs,
                   source_inputs=source_inputs, options=options)
    before = {m['member_id']: ws.status(roots[m['member_id']], m['workspace_sha256'])
              for m in frozen['members']}
    passage, passage_pin, passage_decision, cleared = _review_relevance(
        preparation, policy, relevance_inputs)
    holdout = [row['case_id'] for row in passage['cases'] if row['fold'] == 'holdout']
    require(holdout == policy['holdout_case_ids'] == frozen['holdout_case_ids']
            and passage['primary_arm'] == policy['primary_arm'],
            'Relevance holdout population or primary arm differs from suite')
    original = suite.review(roots, frozen, policy['suite_sha256'], suite_inputs,
                            source_data=source_data, options=options, reconcile=reconcile, confirmed=True)
    require(original['primary_arm'] == policy['primary_arm']
            and original['unique_holdout_cases'] == len(holdout),
            'Original full suite population or primary arm differs')
    require(_review_relevance(preparation, policy, relevance_inputs)
            == (passage, passage_pin, passage_decision, cleared),
            'Relevance review changed during combined acceptance')
    _verify_policy(roots, frozen, preparation, policy, policy_pin, relevance_inputs,
                   source_inputs=source_inputs, options=options)
    require(all(ws.status(roots[m['member_id']], m['workspace_sha256']) == before[m['member_id']]
                for m in frozen['members']), 'Attempt inventory changed during combined review')
    body = {
        'format': FORMAT, 'evidence_acceptance_policy_sha256': policy_pin,
        'suite_sha256': policy['suite_sha256'], 'input_lineage_sha256': policy['input_lineage_sha256'],
        'context_plan_sha256': policy['context_plan_sha256'],
        'relevance_mode': policy['relevance_mode'], 'output_review_mode': policy['output_review_mode'],
        'evidence_scope': policy['evidence_scope'], 'primary_arm': policy['primary_arm'],
        'unique_holdout_cases': len(holdout), 'provider_count': original['provider_count'],
        'original_suite_review_sha256': original['suite_review_sha256'],
        'original_suite_decision': original['decision'],
        'original_member_decisions': [{'member_id': m['member_id'], 'decision': m['decision']}
                                      for m in original['members']],
        'relevance_review_sha256': passage_pin,
        'original_relevance_review_sha256': passage['relevance_review_sha256'],
        'original_relevance_decision': passage['decision'], 'relevance_decision': passage_decision,
        'relevance_holdout_gates': passage['holdout_gates'],
        'cleared_required_allegation_count': cleared,
        'decision': _combine(original['decision'], passage_decision),
        'original_suite_overridden': False, 'original_suite_review_recomputed': True,
        'retained_input_lineage_recomputed': True, 'original_relevance_review_recomputed': True,
        'semantic_coverage_verified': False, 'provider_transmission_verified': False,
        'reviewer_independence_verified': False, 'business_outcomes_verified': False,
        'deployment_readiness_verified': False, 'execution_authorized': False,
        'interpretation': 'Additional retained-passage gate over the same declared holdout cases. '
                          'Original output and source gates remain unchanged; a failure in either '
                          'review dominates unresolved evidence. No causal, semantic, deployment '
                          'or business-outcome attestation.',
    }
    result = {**body, 'evidence_acceptance_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def _load_preparation(a):
    result = {k: lineage._json(getattr(a, k)) for k in PREPARATION if k != 'paths'}
    result['paths'] = {field: getattr(a, field) for field in lineage.PATH_FIELDS}
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('freeze', 'review'):
        p = sub.add_parser(name)
        for flag in ('members', 'suite', 'enrollment-spec', 'evidence-spec', 'context-plan',
                     'request-plan', 'enrollment-plan', 'pins', *lineage.PATH_FIELDS):
            p.add_argument('--' + flag, type=Path, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'freeze':
            p.add_argument('--mode', choices=MODES, required=True)
            p.add_argument('--criteria', type=Path, required=True)
            p.add_argument('--criteria-sha256', required=True)
            p.add_argument('--adjudication-plan', type=Path)
            p.add_argument('--adjudication-plan-sha256')
            p.add_argument('--output', type=Path, required=True)
        else:
            p.add_argument('--policy', type=Path, required=True)
            p.add_argument('--policy-sha256', required=True)
            p.add_argument('--relevance-inputs', type=Path, required=True)
            group = p.add_mutually_exclusive_group(required=True)
            group.add_argument('--output', type=Path)
            group.add_argument('--verify-report', type=Path)
    a = parser.parse_args(argv)
    try:
        frozen = lineage._json(a.suite)
        roots, inputs, data = suite._load_members(frozen['specification'], a.members,
                                                reviewing=a.command == 'review')
        options, reconcile = source._local_checkers() if data is not None else (None, None)
        preparation = _load_preparation(a)
        protected = [a.members, a.suite, *preparation['paths'].values(),
                     *(getattr(a, k) for k in PREPARATION if k != 'paths')]
        for field in ('criteria', 'adjudication_plan', 'policy', 'relevance_inputs'):
            if getattr(a, field, None) is not None:
                protected.append(getattr(a, field))
        target = a.output or getattr(a, 'verify_report', None)
        output.disjoint_outputs([target], protected)
        if a.command == 'freeze':
            plan = None if a.adjudication_plan is None else lineage._json(a.adjudication_plan)
            result = freeze(roots, frozen, preparation, a.mode, lineage._json(a.criteria),
                            a.criteria_sha256, plan, a.adjudication_plan_sha256,
                            source_inputs=data, options=options, confirmed=True)
            pin = result['evidence_acceptance_policy_sha256']
        else:
            result = review(roots, frozen, preparation, lineage._json(a.policy), a.policy_sha256,
                            lineage._json(a.relevance_inputs), inputs, source_data=data,
                            options=options, reconcile=reconcile, confirmed=True)
            pin = result['evidence_acceptance_sha256']
        raw = ws.json_bytes(result)
        if a.output:
            ws.private_dir(target.parent)
            require(not target.exists() and not target.is_symlink(), 'Use a new exclusive report')
            collector.save(target, raw)
        else:
            require(lineage._json(target) == result
                    and target.read_bytes() == raw, 'Saved combined report differs from exact recomputation')
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Combined acceptance refused; inspect exact original preparation and review policy.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
