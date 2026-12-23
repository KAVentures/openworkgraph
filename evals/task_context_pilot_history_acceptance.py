"""Optional pre-attempt receipt-custody policy for enterprise pilot acceptance.

Recompute the original matched suite and closed-exchange history over the
same current attempt inventories. Complete coverage of terminal receipts
alone is not complete coverage of planned attempts. No outcome attestation,
provider invocation, source write, or deployment authority is introduced.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_batch_history as history
from . import task_context_pilot_batch_planner as planner
from . import task_context_pilot_gate as gate
from . import task_context_pilot_provider_suite as suite
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output
from . import task_context_pilot_replay as replay

SPEC = 'openworkgraph.task-context-history-acceptance-spec.v1'
POLICY = 'openworkgraph.task-context-history-acceptance-policy.v1'
FORMAT = 'openworkgraph.task-context-history-acceptance-review.v1'
SCOPES = ('holdout', 'all_planned')
FOLDS = ('development', 'holdout')
TERMINAL = ('completed', 'failed', 'timeout')
COUNTS = ('planned', 'covered_terminal', 'uncovered_terminal', 'missing', 'interrupted')
DECISIONS = ('criteria_not_met', 'additional_evidence_required',
             'declared_criteria_met_review_required')
require = ab.require


def specification(suite_pin, required_scope):
    require(ab.pin(suite_pin) and required_scope in SCOPES,
            'Explicit complete planned receipt scope required')
    return {'format': SPEC, 'suite_sha256': suite_pin, 'required_scope': required_scope}


def _statuses(roots, frozen):
    return {m['member_id']: ws.status(roots[m['member_id']], m['workspace_sha256'])
            for m in frozen['members']}


def _derive(roots, frozen, pin, spec, spec_pin, *, source_inputs, options):
    gate.exact(spec, ('format', 'suite_sha256', 'required_scope'), 'history acceptance specification')
    require(ab.pin(spec_pin) and ab.digest(spec) == spec_pin
            and ws.same_json(spec, specification(pin, spec['required_scope'])),
            'Original history acceptance specification or digest changed')
    suite.verify(roots, frozen, pin, source_inputs=source_inputs, options=options)
    members = []
    for m in frozen['members']:
        mid, wp = m['member_id'], m['workspace_sha256']
        _, artifacts, _ = ws.open_workspace(roots[mid], wp)
        plan = artifacts['plan']
        folds = {c['case_id']: c['fold'] for c in plan['cases']}
        selected = [s for s in plan['slots']
                    if spec['required_scope'] == 'all_planned' or folds[s['case_id']] == 'holdout']
        require(bool(selected) and len({s['slot_id'] for s in selected}) == len(selected),
                'Invalid required original slot population')
        members.append({'member_id': mid, 'workspace_sha256': wp,
                        'required_slot_count': len(selected),
                        'required_slot_population_sha256': ab.digest([s['slot_id'] for s in selected])})
    body = {
        'format': POLICY, 'suite_sha256': pin, 'specification': spec,
        'specification_sha256': spec_pin, 'required_scope': spec['required_scope'],
        'evidence_scope': frozen['specification']['evidence_scope'],
        'output_review_mode': frozen['specification']['review_mode'],
        'primary_arm': frozen['primary_arm'], 'members': members,
        'planned_provider_slot_count': frozen['planned_provider_slots'],
        'required_provider_slot_count': sum(m['required_slot_count'] for m in members),
        # Nonrequired folds may be incomplete but every existing receipt
        # still needs custody and any interruption remains unresolved.
        'all_current_terminal_receipts_must_be_covered': True,
        'all_current_interruptions_must_be_resolved': True,
        'prospective_registration_verified': False, 'execution_authorized': False,
    }
    result = {**body, 'history_acceptance_policy_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def freeze(roots, frozen, pin, spec, spec_pin, *, source_inputs=None, options=None,
           confirmed=False):
    require(confirmed is True, 'Explicit private pre-attempt history policy approval required')
    before = _statuses(roots, frozen)
    require(all(s['dispositions']['missing'] == s['planned_attempt_count'] for s in before.values()),
            'Freeze history acceptance before collecting any attempts')
    result = _derive(roots, frozen, pin, spec, spec_pin, source_inputs=source_inputs, options=options)
    require(_statuses(roots, frozen) == before, 'Attempt inventory changed during policy freeze')
    return result


def verify_policy(roots, frozen, pin, policy, policy_pin, *, source_inputs=None, options=None):
    require(isinstance(policy, dict) and ab.pin(policy_pin)
            and policy.get('history_acceptance_policy_sha256') == policy_pin
            and ab.digest({k: v for k, v in policy.items() if k != 'history_acceptance_policy_sha256'})
            == policy_pin, 'History policy or independent digest changed')
    expected = _derive(roots, frozen, pin, policy['specification'], policy['specification_sha256'],
                       source_inputs=source_inputs, options=options)
    require(ws.same_json(expected, policy), 'Original history policy does not reproduce')
    return expected


def _source_inputs(frozen, source_data):
    if frozen['specification']['evidence_scope'] == 'output_only':
        require(source_data is None, 'Output-only suite does not review joint source evidence')
        return None
    require(isinstance(source_data, dict) and set(source_data) == {
        m['member_id'] for m in frozen['members']}, 'Complete joint source evidence required')
    return {mid: {k: row[k] for k in ('source_plan', 'joint_criteria')}
            for mid, row in source_data.items()}


def _counts(rows):
    result = dict.fromkeys(COUNTS, 0)
    for row in rows:
        result['planned'] += 1
        result[row['custody']] += 1
    require(result['planned'] == sum(result[k] for k in COUNTS if k != 'planned'),
            'Original slot coverage does not reconcile')
    return result


def _member(roots, policy, member, original, custody, status):
    mid, wp = member['member_id'], member['workspace_sha256']
    require(original['member_id'] == custody['member_id'] == mid
            and original['retained_inventory_sha256'] == custody['current_inventory_sha256']
            == status['external_inventory_sha256'],
            'Original suite review and closure history use different attempt inventories')
    _, artifacts, _ = ws.open_workspace(roots[mid], wp)
    plan = artifacts['plan']
    folds = {c['case_id']: c['fold'] for c in plan['cases']}
    uncovered = {}
    for key in ('initial_baseline_untracked_receipts', 'between_exchanges_untracked_receipts',
                'after_last_exchange_untracked_receipts'):
        for row in custody[key]:
            sid = row['slot_id']
            require(sid not in uncovered, 'Uncovered receipt appears in multiple categories')
            uncovered[sid] = key
    rows = []
    terminal_ids, interrupted_ids = set(), set()
    for slot in status['slots']:
        sid, disposition = slot['slot_id'], slot['status']
        if disposition in TERMINAL:
            terminal_ids.add(sid)
            state = 'uncovered_terminal' if sid in uncovered else 'covered_terminal'
        elif disposition in ('missing', 'interrupted'):
            state = disposition
            if disposition == 'interrupted':
                interrupted_ids.add(sid)
        else:
            raise ValueError('Unknown original slot disposition')
        rows.append({'slot_id': sid, 'case_id': slot['case_id'], 'arm': slot['arm'],
                     'replicate': slot['replicate'], 'fold': folds[slot['case_id']],
                     'original_status': disposition, 'custody': state,
                     'uncovered_category': uncovered.get(sid)})
    require(set(uncovered) <= terminal_ids
            and interrupted_ids == set(custody['current_interrupted_slot_ids']),
            'Original receipt history does not match planned slot dispositions')
    counts = _counts(rows)
    require(counts['planned'] == status['planned_attempt_count']
            and counts['covered_terminal'] == custody['covered_terminal_receipt_count']
            and counts['uncovered_terminal'] == custody['uncovered_terminal_receipt_count']
            and len(terminal_ids) == custody['current_terminal_receipt_count'],
            'Original member history counts do not reconcile')
    required = [row for row in rows if policy['required_scope'] == 'all_planned'
                or row['fold'] == 'holdout']
    declared = next(m for m in policy['members'] if m['member_id'] == mid)
    require(len(required) == declared['required_slot_count']
            and ab.digest([r['slot_id'] for r in required]) == declared['required_slot_population_sha256'],
            'Original required planned slot population changed')
    by_fold_arm = {fold: {arm: _counts([r for r in rows if r['fold'] == fold and r['arm'] == arm])
                         for arm in ab.ARMS} for fold in FOLDS}
    required_counts = _counts(required)
    historical = custody['previously_declared_interrupted_selected_later']
    complete = required_counts['covered_terminal'] == required_counts['planned']
    unresolved = not complete or counts['uncovered_terminal'] or counts['interrupted'] or historical
    decision = ('criteria_not_met' if original['decision'] == 'criteria_not_met'
                else 'additional_evidence_required' if unresolved or
                original['decision'] == 'additional_evidence_required'
                else 'declared_criteria_met_review_required')
    require(original['decision'] in DECISIONS, 'Unknown original suite decision')
    return {
        'member_id': mid, 'original_decision': original['decision'], 'decision': decision,
        'current_inventory_sha256': status['external_inventory_sha256'],
        'counts': counts, 'required_counts': required_counts, 'by_fold_and_arm': by_fold_arm,
        'required_planned_slots_covered': complete,
        'previously_declared_interrupted_selected_later': historical,
        'unresolved_slots': [r for r in rows if r['custody'] in ('uncovered_terminal', 'interrupted')
                             or (r['custody'] == 'missing' and
                                 (policy['required_scope'] == 'all_planned' or r['fold'] == 'holdout'))],
    }


@replay.unchanged_sources
def review(roots, frozen, pin, policy, policy_pin, history_spec, history_spec_pin,
           entries, history_review_pin, suite_inputs, suite_review_pin, *,
           source_data=None, options=None, reconcile=None, confirmed=False):
    """Recompute original reviews; a custody gap never turns into a pass."""
    require(confirmed is True and ab.pin(history_review_pin) and ab.pin(suite_review_pin),
            'Explicit review with both independently retained result digests required')
    source_inputs = _source_inputs(frozen, source_data)
    opts = {'source_inputs': source_inputs, 'options': options}
    verify_policy(roots, frozen, pin, policy, policy_pin, **opts)
    before = _statuses(roots, frozen)
    original_history = history.audit(roots, frozen, pin, history_spec, history_spec_pin,
                                     entries, confirmed=True, **opts)
    require(original_history['closed_exchange_history_sha256'] == history_review_pin,
            'Original history differs from independently retained review digest')
    original = suite.review(roots, frozen, pin, suite_inputs, source_data=source_data,
                            options=options, reconcile=reconcile, confirmed=True)
    require(original['suite_review_sha256'] == suite_review_pin,
            'Original suite differs from independently retained review digest')
    require(original['execution_authorized'] is False
            and original_history['execution_authorized'] is False,
            'Original reviews may not grant execution authority')
    ids = [m['member_id'] for m in frozen['members']]
    require([m['member_id'] for m in original['members']] == ids
            and [m['member_id'] for m in original_history['members']] == ids,
            'Original review member population changed')
    members = [_member(roots, policy, m, o, h, before[m['member_id']])
               for m, o, h in zip(frozen['members'], original['members'], original_history['members'])]
    required = {key: sum(m['required_counts'][key] for m in members) for key in COUNTS}
    total = {key: sum(m['counts'][key] for m in members) for key in COUNTS}
    require(total['planned'] == original['planned_provider_slots'] == policy['planned_provider_slot_count']
            and required['planned'] == policy['required_provider_slot_count']
            and total['covered_terminal'] == original_history['covered_terminal_provider_slots']
            and total['uncovered_terminal'] == original_history['uncovered_terminal_provider_slots']
            and total['interrupted'] == original_history['current_interrupted_provider_slots'],
            'Original total planned and receipt populations do not reconcile')
    require(history.audit(roots, frozen, pin, history_spec, history_spec_pin,
                          entries, confirmed=True, **opts) == original_history,
            'Original closed exchange history changed during review')
    verify_policy(roots, frozen, pin, policy, policy_pin, **opts)
    require(_statuses(roots, frozen) == before, 'Attempt inventory changed during combined review')
    dispositions = [m['decision'] for m in members]
    decision = ('criteria_not_met' if 'criteria_not_met' in dispositions else
                'additional_evidence_required' if 'additional_evidence_required' in dispositions
                else 'declared_criteria_met_review_required')
    body = {
        'format': FORMAT, 'suite_sha256': pin, 'history_acceptance_policy_sha256': policy_pin,
        'history_specification_sha256': history_spec_pin,
        'closed_exchange_history_sha256': history_review_pin,
        'original_suite_review_sha256': suite_review_pin, 'original_suite_decision': original['decision'],
        'original_history_decision': original_history['decision'],
        'evidence_scope': policy['evidence_scope'], 'required_scope': policy['required_scope'],
        'output_review_mode': policy['output_review_mode'], 'primary_arm': policy['primary_arm'],
        'members': members, 'required_counts': required, 'all_planned_counts': total,
        'all_required_planned_slots_covered': required['covered_terminal'] == required['planned'],
        'all_current_terminal_receipts_covered': total['uncovered_terminal'] == 0,
        'decision': decision, 'original_suite_overridden': False,
        'trusted_chronology_verified': False, 'provider_transmission_verified': False,
        'business_outcomes_verified': False, 'deployment_readiness_verified': False,
        'execution_authorized': False,
        'interpretation': 'Additional exact local receipt custody gate. All existing receipts need coverage; '
                          'every required planned slot needs a terminal receipt. Failed/timeout receipts '
                          'are not successful outcomes. Original safety, quality, cost and source gates '
                          'remain unchanged. No timeline or provider execution is attested.',
    }
    result = {**body, 'history_acceptance_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('freeze', 'review'):
        p = sub.add_parser(name)
        for flag in ('members', 'suite'):
            p.add_argument('--' + flag, type=Path, required=True)
        p.add_argument('--suite-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'freeze':
            p.add_argument('--specification', type=Path, required=True)
            p.add_argument('--specification-sha256', required=True)
            p.add_argument('--output', type=Path, required=True)
        else:
            for flag in ('policy', 'history-specification', 'index'):
                p.add_argument('--' + flag, type=Path, required=True)
            for flag in ('policy', 'history-specification', 'history-review', 'suite-review'):
                p.add_argument('--' + flag + '-sha256', required=True)
            group = p.add_mutually_exclusive_group(required=True)
            group.add_argument('--output', type=Path)
            group.add_argument('--verify-report', type=Path)
    a = parser.parse_args(argv)
    try:
        frozen = planner._load(a.suite)
        roots, inputs, data = suite._load_members(frozen['specification'], a.members,
                                                reviewing=a.command == 'review')
        options, reconcile = source._local_checkers() if data is not None else (None, None)
        target = a.output or getattr(a, 'verify_report', None)
        protected = [a.members, a.suite]
        if a.command == 'freeze':
            output.disjoint_outputs([target], [*protected, a.specification])
            result = freeze(roots, frozen, a.suite_sha256, planner._load(a.specification),
                            a.specification_sha256, source_inputs=data, options=options, confirmed=True)
            digest = result['history_acceptance_policy_sha256']
        else:
            spec = planner._load(a.history_specification)
            entries, paths = history._load_entries(a.index, spec)
            output.disjoint_outputs([target], [*protected, a.policy, a.history_specification, *paths])
            result = review(roots, frozen, a.suite_sha256, planner._load(a.policy), a.policy_sha256,
                            spec, a.history_specification_sha256, entries, a.history_review_sha256,
                            inputs, a.suite_review_sha256, source_data=data, options=options,
                            reconcile=reconcile, confirmed=True)
            digest = result['history_acceptance_sha256']
        raw = ws.json_bytes(result)
        if a.output:
            ws.private_dir(target.parent)
            require(not target.exists() and not target.is_symlink(), 'Use a new exclusive report')
            collector.save(target, raw)
        else:
            require(batch._private_bytes(target, ws.MAX_JSON) == raw,
                    'Saved history acceptance differs from exact recomputation')
        print(digest)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'History acceptance refused; inspect original suite, history and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
