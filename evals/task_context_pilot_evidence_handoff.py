"""Evidence-aware operational handoff for a matched enterprise AI pilot.

Bind the original additional evidence acceptance policy and operational handoff
plan. Recompute both complete reviews from their original private artifacts.
No change to the original decisions, operational control evidence, or authority.
"""
import argparse
from collections import Counter
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_evidence_acceptance as acceptance
from . import task_context_pilot_gate as gate
from . import task_context_pilot_handoff as handoff
from . import task_context_pilot_input_lineage as lineage
from . import task_context_pilot_provider_suite as suite
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output
from . import task_context_pilot_replay as replay

PLAN = 'openworkgraph.task-context-evidence-handoff-plan.v1'
FORMAT = 'openworkgraph.task-context-evidence-handoff-review.v1'
PIN_FIELDS = ('combined_acceptance_sha256', 'suite_review_sha256', 'handoff_review_sha256')
HANDOFF_INPUTS = ('declarations', 'declarations_sha256', 'as_of')
STATES = ('blocked', 'additional_evidence_required', 'independent_implementation_review_required')
ACTIONS = ('review_failed_relevance_gate', 'resolve_unknown_relevance_gate',
           'review_cleared_required_allegations', 'review_original_suite_failure',
           'resolve_original_suite_evidence', 'resolve_declared_operational_block',
           'obtain_missing_operational_review', 'renew_expired_operational_review',
           'independent_implementation_review')
require = ab.require


def _check_digest(value, field, pin, label):
    require(isinstance(value, dict) and ab.pin(pin) and value.get(field) == pin
            and ab.digest({k: v for k, v in value.items() if k != field}) == pin,
            label + ' or independent digest changed')


def _plans(roots, frozen, preparation, evidence_policy, evidence_pin, handoff_plan, handoff_pin,
           criteria, criteria_pin, adjudication_plan, adjudication_pin, *, source_inputs, options):
    _check_digest(evidence_policy, 'evidence_acceptance_policy_sha256', evidence_pin,
                  'Original additional evidence policy')
    expected = acceptance._policy(
        roots, frozen, preparation, evidence_policy['relevance_mode'], criteria, criteria_pin,
        adjudication_plan, adjudication_pin, source_inputs=source_inputs, options=options)
    require(ws.same_json(evidence_policy, expected), 'Original evidence acceptance policy changed')
    suite_pin = preparation['pins']['suite_sha256']
    handoff.verify(roots, frozen, suite_pin, handoff_plan, handoff_pin,
                   source_inputs=source_inputs, options=options)
    require(evidence_policy['suite_sha256'] == handoff_plan['suite_sha256'] == suite_pin
            and evidence_policy['primary_arm'] == handoff_plan['primary_arm']
            and evidence_policy['evidence_scope'] == handoff_plan['evidence_scope'],
            'Original operational and evidence policies disagree on suite scope')
    body = {
        'format': PLAN, 'suite_sha256': suite_pin,
        'evidence_acceptance_policy_sha256': evidence_pin, 'handoff_sha256': handoff_pin,
        'input_lineage_sha256': evidence_policy['input_lineage_sha256'],
        'relevance_criteria_sha256': criteria_pin,
        'relevance_mode': evidence_policy['relevance_mode'],
        'output_review_mode': evidence_policy['output_review_mode'],
        'evidence_scope': evidence_policy['evidence_scope'],
        'primary_arm': evidence_policy['primary_arm'],
        'holdout_case_ids': evidence_policy['holdout_case_ids'],
        'required_member_ids': handoff_plan['required_member_ids'],
        'required_obligation_count': handoff_plan['required_obligation_count'],
        'prospective_registration_verified': False, 'execution_authorized': False,
    }
    result = {**body, 'evidence_handoff_plan_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def _statuses(roots, frozen):
    return {m['member_id']: ws.status(roots[m['member_id']], m['workspace_sha256'])
            for m in frozen['members']}


def freeze(roots, frozen, preparation, evidence_policy, evidence_pin, handoff_plan, handoff_pin,
           criteria, criteria_pin, adjudication_plan=None, adjudication_pin=None, *,
           source_inputs=None, options=None, confirmed=False):
    """Bind the two original policies before any attempt is retained."""
    require(confirmed is True, 'Explicit approval of combined handoff policy required')
    before = _statuses(roots, frozen)
    require(all(row['dispositions']['missing'] == row['planned_attempt_count']
                for row in before.values()), 'Bind evidence-aware handoff before attempts')
    result = _plans(roots, frozen, preparation, evidence_policy, evidence_pin, handoff_plan,
                    handoff_pin, criteria, criteria_pin, adjudication_plan, adjudication_pin,
                    source_inputs=source_inputs, options=options)
    require(_statuses(roots, frozen) == before, 'Attempt inventory changed during handoff freeze')
    return result


def _verify(roots, frozen, preparation, plan, plan_pin, evidence_policy, evidence_pin,
            handoff_plan, handoff_pin, relevance_inputs, *, source_inputs, options):
    _check_digest(plan, 'evidence_handoff_plan_sha256', plan_pin, 'Combined handoff plan')
    mode = evidence_policy['relevance_mode']
    require(mode in acceptance.MODES, 'Unknown original relevance mode')
    gate.exact(relevance_inputs, acceptance.SINGLE if mode == 'single' else acceptance.ADJUDICATED,
               'original relevance inputs')
    expected = _plans(roots, frozen, preparation, evidence_policy, evidence_pin, handoff_plan,
                      handoff_pin, relevance_inputs['criteria'], relevance_inputs['criteria_sha256'],
                      relevance_inputs.get('adjudication_plan'),
                      relevance_inputs.get('adjudication_plan_sha256'),
                      source_inputs=source_inputs, options=options)
    require(ws.same_json(plan, expected), 'Combined handoff plan no longer reproduces')


def _shared_actions(report):
    result = []
    for key, state in report['relevance_holdout_gates'].items():
        require(state in ('met', 'not_met', 'unresolved'), 'Unknown original relevance gate state')
        if state != 'met':
            result.append({'action': 'review_failed_relevance_gate' if state == 'not_met'
                           else 'resolve_unknown_relevance_gate',
                           'gate': key, 'original_state': state})
    if report['cleared_required_allegation_count']:
        result.append({'action': 'review_cleared_required_allegations',
                       'gate': None, 'original_state': 'additional_evidence_required'})
    return result


def _disposition(relevance_decision, original):
    require(relevance_decision in acceptance.DECISIONS and original in STATES,
            'Unknown original review disposition')
    if relevance_decision == 'criteria_not_met' or original == 'blocked':
        return 'blocked'
    if relevance_decision == 'additional_evidence_required' or original == 'additional_evidence_required':
        return 'additional_evidence_required'
    return 'independent_implementation_review_required'


def _member(original, relevance_decision):
    actions = []
    decision = original['original_member_decision']
    require(decision in acceptance.DECISIONS, 'Unknown original member decision')
    if decision != 'declared_criteria_met_review_required':
        actions.append({'action': 'review_original_suite_failure' if decision == 'criteria_not_met'
                        else 'resolve_original_suite_evidence', 'obligation': None,
                        'original_state': decision})
    for row in original['obligations']:
        state = row['state']
        require(state in handoff.STATES, 'Unknown original operational obligation state')
        action = {'pending': 'obtain_missing_operational_review',
                  'declared_satisfied_expired': 'renew_expired_operational_review',
                  'declared_blocked': 'resolve_declared_operational_block'}.get(state)
        if action:
            actions.append({'action': action, 'obligation': row['obligation'], 'original_state': state})
    disposition = _disposition(relevance_decision, original['handoff_disposition'])
    if disposition == 'independent_implementation_review_required':
        actions.append({'action': 'independent_implementation_review',
                        'obligation': None, 'original_state': disposition})
    return {
        'member_id': original['member_id'], 'original_member_decision': decision,
        'original_operational_disposition': original['handoff_disposition'],
        'combined_disposition': disposition, 'obligation_counts': original['obligation_counts'],
        'operational_obligations': [
            {'obligation': row['obligation'], 'state': row['state'],
             'review_age_days': row['review_age_days']} for row in original['obligations']],
        'review_actions': actions,
    }


@replay.unchanged_sources
def review(roots, frozen, preparation, plan, plan_pin, evidence_policy, evidence_pin,
           handoff_plan, handoff_pin, relevance_inputs, suite_inputs, expected_pins,
           handoff_inputs, evidence_dir, *, source_data=None, options=None, reconcile=None,
           confirmed=False):
    require(confirmed is True, 'Explicit private evidence-aware handoff review required')
    gate.exact(expected_pins, PIN_FIELDS, 'independent original result pins')
    require(all(ab.pin(v) for v in expected_pins.values()), 'Every original result needs an independent digest')
    gate.exact(handoff_inputs, HANDOFF_INPUTS, 'original operational handoff inputs')
    source_inputs = acceptance._source_inputs(frozen, source_data)
    _verify(roots, frozen, preparation, plan, plan_pin, evidence_policy, evidence_pin,
            handoff_plan, handoff_pin, relevance_inputs, source_inputs=source_inputs, options=options)
    # Operational-control evidence is not an alias of original source/context
    # material. Original handoff also checks isolation from joint source docs.
    output.disjoint_outputs([evidence_dir], list(preparation['paths'].values()))
    before = _statuses(roots, frozen)
    accepted = acceptance.review(
        roots, frozen, preparation, evidence_policy, evidence_pin, relevance_inputs, suite_inputs,
        source_data=source_data, options=options, reconcile=reconcile, confirmed=True)
    require(accepted['evidence_acceptance_sha256'] == expected_pins['combined_acceptance_sha256']
            and accepted['original_suite_review_sha256'] == expected_pins['suite_review_sha256'],
            'Original combined acceptance or suite review differs from independently retained digest')
    operational = handoff.review(
        roots, frozen, plan['suite_sha256'], handoff_plan, handoff_pin, suite_inputs,
        expected_pins['suite_review_sha256'], handoff_inputs['declarations'],
        handoff_inputs['declarations_sha256'], evidence_dir, handoff_inputs['as_of'],
        source_data=source_data, options=options, reconcile=reconcile, confirmed=True)
    require(operational['handoff_review_sha256'] == expected_pins['handoff_review_sha256']
            and operational['original_suite_decision'] == accepted['original_suite_decision']
            and operational['suite_review_sha256'] == accepted['original_suite_review_sha256'],
            'Original operational handoff or suite decision differs from independently retained digest')
    require([m['member_id'] for m in operational['members']] == plan['required_member_ids']
            and [{'member_id': m['member_id'], 'decision': m['original_member_decision']}
                 for m in operational['members']] == accepted['original_member_decisions'],
            'Original member population or decision changed')
    require(accepted['execution_authorized'] is False and operational['execution_authorized'] is False,
            'Original reviews may not grant execution authority')
    shared = _shared_actions(accepted)
    members = [_member(m, accepted['relevance_decision']) for m in operational['members']]
    disposition = _disposition(accepted['relevance_decision'], operational['handoff_disposition'])
    states = [m['combined_disposition'] for m in members]
    require(disposition == ('blocked' if 'blocked' in states else
                            'additional_evidence_required' if 'additional_evidence_required' in states
                            else 'independent_implementation_review_required'),
            'Combined member dispositions do not reproduce the original aggregate')
    counts = dict.fromkeys(ACTIONS, 0)
    counts.update(Counter(row['action'] for row in shared))
    counts.update(Counter(row['action'] for m in members for row in m['review_actions']))
    # Detect ordinary changes during the sequential review. No atomic snapshot
    # or security against an adversarial concurrent file editor is claimed.
    _verify(roots, frozen, preparation, plan, plan_pin, evidence_policy, evidence_pin,
            handoff_plan, handoff_pin, relevance_inputs, source_inputs=source_inputs, options=options)
    require(_statuses(roots, frozen) == before, 'Attempt inventory changed during combined handoff')
    rows, pins = handoff._declarations(handoff_plan, handoff_inputs['declarations'],
                                       handoff_inputs['declarations_sha256'],
                                       expected_pins['suite_review_sha256'], handoff_inputs['as_of'])
    inventory = handoff._evidence_inventory(evidence_dir, pins)
    require([{'sha256': pin, 'bytes': size} for pin, size in inventory.items()]
            == operational['retained_evidence_inventory']
            and rows == [r for m in operational['members'] for r in m['obligations']],
            'Original operational evidence changed during combined handoff')
    body = {
        'format': FORMAT, 'evidence_handoff_plan_sha256': plan_pin,
        'suite_sha256': plan['suite_sha256'], 'input_lineage_sha256': plan['input_lineage_sha256'],
        'evidence_acceptance_policy_sha256': evidence_pin, 'handoff_sha256': handoff_pin,
        **expected_pins, 'declared_as_of_date': handoff_inputs['as_of'],
        'evidence_scope': plan['evidence_scope'], 'primary_arm': plan['primary_arm'],
        'relevance_mode': plan['relevance_mode'], 'output_review_mode': plan['output_review_mode'],
        'original_suite_decision': accepted['original_suite_decision'],
        'original_combined_acceptance_decision': accepted['decision'],
        'original_relevance_decision': accepted['relevance_decision'],
        'original_operational_disposition': operational['handoff_disposition'],
        'combined_handoff_disposition': disposition,
        'unique_holdout_cases': accepted['unique_holdout_cases'],
        'required_obligation_count': operational['required_obligation_count'],
        'shared_relevance_gates': accepted['relevance_holdout_gates'],
        'cleared_required_allegation_count': accepted['cleared_required_allegation_count'],
        'shared_review_actions': shared, 'members': members, 'action_counts': counts,
        'original_reviews_overridden': False, 'original_reviews_recomputed': True,
        'permissions_verified': False, 'rollback_test_verified': False,
        'reviewer_independence_verified': False, 'semantic_coverage_verified': False,
        'business_outcomes_verified': False, 'deployment_readiness_verified': False,
        'execution_authorized': False,
        'interpretation': 'Read-only combined worklist. Shared relevance blockers apply to every member '
                          'and are counted once. Operational blockers and expired declarations remain '
                          'member-specific. Favorable status still requires independent implementation '
                          'review. No permissions, control effectiveness or deployment authorization.',
    }
    result = {**body, 'evidence_handoff_review_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('freeze', 'review'):
        p = sub.add_parser(name)
        for flag in ('members', 'suite', 'enrollment-spec', 'evidence-spec', 'context-plan',
                     'request-plan', 'enrollment-plan', 'pins', *lineage.PATH_FIELDS,
                     'evidence-policy', 'handoff-plan'):
            p.add_argument('--' + flag, type=Path, required=True)
        for flag in ('evidence-policy', 'handoff-plan'):
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'freeze':
            p.add_argument('--criteria', type=Path, required=True)
            p.add_argument('--criteria-sha256', required=True)
            p.add_argument('--adjudication-plan', type=Path)
            p.add_argument('--adjudication-plan-sha256')
            p.add_argument('--output', type=Path, required=True)
        else:
            for flag in ('combined-plan', 'relevance-inputs', 'result-pins', 'handoff-inputs', 'operational-evidence'):
                p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--combined-plan-sha256', required=True)
            group = p.add_mutually_exclusive_group(required=True)
            group.add_argument('--output', type=Path)
            group.add_argument('--verify-report', type=Path)
    a = parser.parse_args(argv)
    try:
        frozen = lineage._json(a.suite)
        roots, inputs, data = suite._load_members(frozen['specification'], a.members,
                                                reviewing=a.command == 'review')
        options, reconcile = source._local_checkers() if data is not None else (None, None)
        prep = acceptance._load_preparation(a)
        ep, hp = lineage._json(a.evidence_policy), lineage._json(a.handoff_plan)
        protected = [a.members, a.suite, a.evidence_policy, a.handoff_plan, *prep['paths'].values(),
                     *(getattr(a, k) for k in acceptance.PREPARATION if k != 'paths')]
        for field in ('criteria', 'adjudication_plan', 'combined_plan', 'relevance_inputs',
                      'result_pins', 'handoff_inputs', 'operational_evidence'):
            if getattr(a, field, None) is not None:
                protected.append(getattr(a, field))
        target = a.output or getattr(a, 'verify_report', None)
        output.disjoint_outputs([target], protected)
        if a.command == 'freeze':
            ap = None if a.adjudication_plan is None else lineage._json(a.adjudication_plan)
            result = freeze(roots, frozen, prep, ep, a.evidence_policy_sha256, hp,
                            a.handoff_plan_sha256, lineage._json(a.criteria), a.criteria_sha256,
                            ap, a.adjudication_plan_sha256, source_inputs=data,
                            options=options, confirmed=True)
            pin = result['evidence_handoff_plan_sha256']
        else:
            result = review(roots, frozen, prep, lineage._json(a.combined_plan), a.combined_plan_sha256,
                            ep, a.evidence_policy_sha256, hp, a.handoff_plan_sha256,
                            lineage._json(a.relevance_inputs), inputs, lineage._json(a.result_pins),
                            lineage._json(a.handoff_inputs), a.operational_evidence,
                            source_data=data, options=options, reconcile=reconcile, confirmed=True)
            pin = result['evidence_handoff_review_sha256']
        raw = ws.json_bytes(result)
        if a.output:
            ws.private_dir(target.parent)
            require(not target.exists() and not target.is_symlink(), 'Use a new exclusive report')
            collector.save(target, raw)
        else:
            require(lineage._json(target) == result and target.read_bytes() == raw,
                    'Saved combined handoff differs from exact recomputation')
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Evidence-aware handoff refused; inspect original policy, review and evidence digests.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
