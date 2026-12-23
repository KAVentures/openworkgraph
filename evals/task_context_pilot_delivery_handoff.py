"""Read-only delivery handoff over exact operational and receipt custody reviews.

Freeze the additional policy before collection and recompute both independent
reviews against the same original suite. This is a review worklist, never an
authorization to execute, retry, deploy, or change permissions.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_batch_history as history
from . import task_context_pilot_evidence_acceptance as acceptance
from . import task_context_pilot_evidence_handoff as handoff
from . import task_context_pilot_gate as gate
from . import task_context_pilot_history_acceptance as custody
from . import task_context_pilot_input_lineage as lineage
from . import task_context_pilot_provider_suite as suite
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output
from . import task_context_pilot_replay as replay

PLAN = 'openworkgraph.task-context-delivery-handoff-plan.v1'
FORMAT = 'openworkgraph.task-context-delivery-handoff-review.v1'
CUSTODY_ACTIONS = {
    'uncovered_terminal': 'review_uncovered_terminal_receipt',
    'missing': 'review_missing_required_attempt',
    'interrupted': 'investigate_interrupted_attempt',
}
HISTORY_ACTION = 'review_previously_declared_interruption'
PIN_FIELDS = ('evidence_handoff_review_sha256', 'history_acceptance_sha256')
POLICY_FIELDS = ('evidence_handoff_plan', 'evidence_handoff_plan_sha256',
                 'evidence_policy', 'evidence_policy_sha256',
                 'handoff_plan', 'handoff_plan_sha256',
                 'history_policy', 'history_policy_sha256')
REVIEW_FIELDS = ('relevance_inputs', 'result_pins', 'handoff_inputs',
                 'history_specification', 'history_specification_sha256',
                 'history_review_sha256', 'original_review_pins')
require = ab.require


def _derive(roots, frozen, preparation, policies, criteria, criteria_pin,
            adjudication_plan, adjudication_pin, *, source_inputs, options):
    gate.exact(policies, POLICY_FIELDS, 'original delivery policies')
    hp, hp_pin = policies['evidence_handoff_plan'], policies['evidence_handoff_plan_sha256']
    handoff._check_digest(hp, 'evidence_handoff_plan_sha256', hp_pin, 'Original evidence-aware handoff')
    expected = handoff._plans(
        roots, frozen, preparation, policies['evidence_policy'], policies['evidence_policy_sha256'],
        policies['handoff_plan'], policies['handoff_plan_sha256'], criteria, criteria_pin,
        adjudication_plan, adjudication_pin, source_inputs=source_inputs, options=options)
    require(ws.same_json(hp, expected), 'Original evidence-aware handoff policy changed')
    pin = hp['suite_sha256']
    cp = custody.verify_policy(roots, frozen, pin, policies['history_policy'],
                               policies['history_policy_sha256'], source_inputs=source_inputs,
                               options=options)
    require(cp['suite_sha256'] == pin
            and cp['primary_arm'] == hp['primary_arm']
            and cp['evidence_scope'] == hp['evidence_scope']
            and cp['output_review_mode'] == hp['output_review_mode']
            and [m['member_id'] for m in cp['members']] == hp['required_member_ids'],
            'Original receipt policy and operational handoff scope differ')
    body = {
        'format': PLAN, 'suite_sha256': pin,
        'evidence_handoff_plan_sha256': hp_pin,
        'history_acceptance_policy_sha256': policies['history_policy_sha256'],
        'evidence_scope': hp['evidence_scope'], 'output_review_mode': hp['output_review_mode'],
        'relevance_mode': hp['relevance_mode'], 'primary_arm': hp['primary_arm'],
        'required_member_ids': hp['required_member_ids'],
        'required_obligation_count': hp['required_obligation_count'],
        'required_receipt_scope': cp['required_scope'],
        'required_provider_slot_count': cp['required_provider_slot_count'],
        'prospective_registration_verified': False, 'execution_authorized': False,
    }
    result = {**body, 'delivery_handoff_plan_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def freeze(roots, frozen, preparation, policies, criteria, criteria_pin,
           adjudication_plan=None, adjudication_pin=None, *, source_inputs=None,
           options=None, confirmed=False):
    require(confirmed is True, 'Explicit private delivery policy approval required')
    before = custody._statuses(roots, frozen)
    require(all(s['dispositions']['missing'] == s['planned_attempt_count'] for s in before.values()),
            'Freeze delivery handoff before collecting any attempts')
    result = _derive(roots, frozen, preparation, policies, criteria, criteria_pin,
                     adjudication_plan, adjudication_pin, source_inputs=source_inputs, options=options)
    require(custody._statuses(roots, frozen) == before, 'Attempt inventory changed during delivery freeze')
    return result


def _verify(roots, frozen, preparation, policies, plan, plan_pin, relevance_inputs, *,
            source_inputs, options):
    handoff._check_digest(plan, 'delivery_handoff_plan_sha256', plan_pin, 'Original delivery handoff')
    mode = policies['evidence_policy']['relevance_mode']
    require(mode in acceptance.MODES, 'Unknown original relevance mode')
    gate.exact(relevance_inputs, acceptance.SINGLE if mode == 'single' else acceptance.ADJUDICATED,
               'original relevance inputs')
    expected = _derive(
        roots, frozen, preparation, policies, relevance_inputs['criteria'],
        relevance_inputs['criteria_sha256'], relevance_inputs.get('adjudication_plan'),
        relevance_inputs.get('adjudication_plan_sha256'), source_inputs=source_inputs, options=options)
    require(ws.same_json(plan, expected), 'Original delivery plan no longer reproduces')


def _disposition(operational, receipt):
    require(operational in handoff.STATES and receipt in custody.DECISIONS,
            'Unknown original delivery disposition')
    if operational == 'blocked' or receipt == 'criteria_not_met':
        return 'blocked'
    if operational == 'additional_evidence_required' or receipt == 'additional_evidence_required':
        return 'additional_evidence_required'
    return 'independent_implementation_review_required'


def _member(original, receipts):
    require(original['member_id'] == receipts['member_id']
            and original['original_member_decision'] == receipts['original_decision'],
            'Original member decisions differ')
    state = _disposition(original['combined_disposition'], receipts['decision'])
    actions = [dict(row) for row in original['review_actions']
               if row['action'] != 'independent_implementation_review']
    custody_actions = []
    for row in receipts['unresolved_slots']:
        require(row['custody'] in CUSTODY_ACTIONS, 'Unknown unresolved original receipt state')
        custody_actions.append({'action': CUSTODY_ACTIONS[row['custody']], **row})
    for sid in receipts['previously_declared_interrupted_selected_later']:
        custody_actions.append({'action': HISTORY_ACTION, 'slot_id': sid})
    if state == 'independent_implementation_review_required':
        actions.append({'action': 'independent_implementation_review',
                        'obligation': None, 'original_state': state})
    return {
        'member_id': original['member_id'],
        'original_member_decision': original['original_member_decision'],
        'original_evidence_handoff_disposition': original['combined_disposition'],
        'original_receipt_acceptance_decision': receipts['decision'],
        'delivery_handoff_disposition': state,
        'operational_obligations': original['operational_obligations'],
        'obligation_counts': original['obligation_counts'],
        'receipt_counts': receipts['counts'],
        'required_receipt_counts': receipts['required_counts'],
        'required_planned_slots_covered': receipts['required_planned_slots_covered'],
        'operational_review_actions': actions, 'receipt_review_actions': custody_actions,
    }


def _isolation(preparation, evidence_dir, entries, source_data):
    protected = [*preparation['paths'].values(), evidence_dir]
    if source_data is not None:
        protected.extend(row['documents_dir'] for row in source_data.values())
    for entry in entries.values():
        output.disjoint_outputs([entry['exchange'], entry['returns']], protected)


@replay.unchanged_sources
def review(roots, frozen, preparation, policies, plan, plan_pin, review_inputs, suite_inputs,
           entries, evidence_dir, *, source_data=None, options=None, reconcile=None, confirmed=False):
    require(confirmed is True, 'Explicit private delivery handoff review required')
    gate.exact(review_inputs, REVIEW_FIELDS, 'original delivery review inputs')
    pins = review_inputs['original_review_pins']
    gate.exact(pins, PIN_FIELDS, 'independent original delivery result pins')
    require(all(ab.pin(v) for v in pins.values()), 'Both original result digests are required')
    source_inputs = custody._source_inputs(frozen, source_data)
    opts = {'source_inputs': source_inputs, 'options': options}
    ri = review_inputs['relevance_inputs']
    _verify(roots, frozen, preparation, policies, plan, plan_pin, ri, **opts)
    _isolation(preparation, evidence_dir, entries, source_data)
    before = custody._statuses(roots, frozen)
    old_pins = review_inputs['result_pins']
    gate.exact(old_pins, handoff.PIN_FIELDS, 'original operational result pins')
    receipt = custody.review(
        roots, frozen, plan['suite_sha256'], policies['history_policy'],
        policies['history_policy_sha256'], review_inputs['history_specification'],
        review_inputs['history_specification_sha256'], entries, review_inputs['history_review_sha256'],
        suite_inputs, old_pins['suite_review_sha256'], source_data=source_data, options=options,
        reconcile=reconcile, confirmed=True)
    require(receipt['history_acceptance_sha256'] == pins['history_acceptance_sha256'],
            'Original receipt acceptance differs from independently retained digest')
    operational = handoff.review(
        roots, frozen, preparation, policies['evidence_handoff_plan'],
        policies['evidence_handoff_plan_sha256'], policies['evidence_policy'],
        policies['evidence_policy_sha256'], policies['handoff_plan'], policies['handoff_plan_sha256'],
        ri, suite_inputs, old_pins, review_inputs['handoff_inputs'], evidence_dir,
        source_data=source_data, options=options, reconcile=reconcile, confirmed=True)
    require(operational['evidence_handoff_review_sha256'] == pins['evidence_handoff_review_sha256']
            and operational['suite_review_sha256'] == receipt['original_suite_review_sha256']
            == old_pins['suite_review_sha256']
            and operational['original_suite_decision'] == receipt['original_suite_decision'],
            'Original handoff or suite decision differs from independently retained digest')
    ids = plan['required_member_ids']
    require([m['member_id'] for m in operational['members']] == ids
            and [m['member_id'] for m in receipt['members']] == ids
            and all(m['current_inventory_sha256'] == before[m['member_id']]['external_inventory_sha256']
                    for m in receipt['members']), 'Original member or attempt inventory changed')
    require(operational['execution_authorized'] is False and receipt['execution_authorized'] is False,
            'Original reviews may not grant execution authority')
    members = [_member(a, b) for a, b in zip(operational['members'], receipt['members'])]
    state = _disposition(operational['combined_handoff_disposition'], receipt['decision'])
    states = [m['delivery_handoff_disposition'] for m in members]
    require(state == ('blocked' if 'blocked' in states else
                      'additional_evidence_required' if 'additional_evidence_required' in states
                      else 'independent_implementation_review_required'),
            'Original aggregate and member dispositions disagree')
    counts = dict.fromkeys((*handoff.ACTIONS, *CUSTODY_ACTIONS.values(), HISTORY_ACTION), 0)
    for row in operational['shared_review_actions']:
        counts[row['action']] += 1
    for m in members:
        for row in m['operational_review_actions'] + m['receipt_review_actions']:
            counts[row['action']] += 1
    _verify(roots, frozen, preparation, policies, plan, plan_pin, ri, **opts)
    require(custody._statuses(roots, frozen) == before, 'Attempt inventory changed during delivery handoff')
    body = {
        'format': FORMAT, 'delivery_handoff_plan_sha256': plan_pin,
        'suite_sha256': plan['suite_sha256'], 'suite_review_sha256': old_pins['suite_review_sha256'],
        **pins, 'evidence_scope': plan['evidence_scope'],
        'required_receipt_scope': plan['required_receipt_scope'],
        'original_suite_decision': operational['original_suite_decision'],
        'original_relevance_decision': operational['original_relevance_decision'],
        'original_evidence_handoff_disposition': operational['combined_handoff_disposition'],
        'original_receipt_acceptance_decision': receipt['decision'],
        'delivery_handoff_disposition': state,
        'required_receipt_counts': receipt['required_counts'],
        'all_planned_receipt_counts': receipt['all_planned_counts'],
        'shared_review_actions': operational['shared_review_actions'],
        'members': members, 'action_counts': counts,
        'original_reviews_overridden': False, 'original_reviews_recomputed': True,
        'trusted_chronology_verified': False, 'provider_transmission_verified': False,
        'permissions_verified': False, 'business_outcomes_verified': False,
        'deployment_readiness_verified': False, 'execution_authorized': False,
        'interpretation': 'Read-only combined delivery worklist. Known original failures remain blocked; '
                          'unresolved receipt custody prevents a favorable implementation review state. '
                          'No recommendation to resend requests or resolve interruptions automatically.',
    }
    result = {**body, 'delivery_handoff_review_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('freeze', 'review'):
        p = sub.add_parser(name)
        for flag in ('members', 'suite', 'enrollment-spec', 'evidence-spec', 'context-plan',
                     'request-plan', 'enrollment-plan', 'pins', *lineage.PATH_FIELDS, 'policies'):
            p.add_argument('--' + flag, type=Path, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'freeze':
            p.add_argument('--criteria', type=Path, required=True)
            p.add_argument('--criteria-sha256', required=True)
            p.add_argument('--adjudication-plan', type=Path)
            p.add_argument('--adjudication-plan-sha256')
            p.add_argument('--output', type=Path, required=True)
        else:
            for flag in ('delivery-plan', 'review-inputs', 'closure-index', 'operational-evidence'):
                p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--delivery-plan-sha256', required=True)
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
        policies = lineage._json(a.policies)
        protected = [a.members, a.suite, a.policies, *prep['paths'].values(),
                     *(getattr(a, k) for k in acceptance.PREPARATION if k != 'paths')]
        for name in ('criteria', 'adjudication_plan', 'delivery_plan', 'review_inputs',
                     'closure_index', 'operational_evidence'):
            if getattr(a, name, None) is not None:
                protected.append(getattr(a, name))
        target = a.output or getattr(a, 'verify_report', None)
        if a.command == 'freeze':
            output.disjoint_outputs([target], protected)
            ap = None if a.adjudication_plan is None else lineage._json(a.adjudication_plan)
            result = freeze(roots, frozen, prep, policies, lineage._json(a.criteria),
                            a.criteria_sha256, ap, a.adjudication_plan_sha256,
                            source_inputs=data, options=options, confirmed=True)
            digest = result['delivery_handoff_plan_sha256']
        else:
            ri = lineage._json(a.review_inputs)
            entries, extra_paths = history._load_entries(a.closure_index, ri['history_specification'])
            output.disjoint_outputs([target], [*protected, *extra_paths])
            result = review(roots, frozen, prep, policies, lineage._json(a.delivery_plan),
                            a.delivery_plan_sha256, ri, inputs, entries, a.operational_evidence,
                            source_data=data, options=options, reconcile=reconcile, confirmed=True)
            digest = result['delivery_handoff_review_sha256']
        raw = ws.json_bytes(result)
        if a.output:
            ws.private_dir(target.parent)
            require(not target.exists() and not target.is_symlink(), 'Use a new exclusive delivery report')
            collector.save(target, raw)
        else:
            require(batch._private_bytes(target, ws.MAX_JSON) == raw,
                    'Saved delivery report differs from exact recomputation')
        print(digest)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Delivery handoff refused; inspect exact original policies and retained reviews.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
