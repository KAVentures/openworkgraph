"""Private assignment queue for the exact original delivery review actions.

Assignments and submitted evidence are operator declarations, not closure
of a gate. Recompute the complete delivery handoff before every inspection.
No automatic retry, provider invocation, business action or authorization.
"""
import argparse
from collections import Counter
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_brief as brief
from . import task_context_pilot_delivery_handoff as delivery
from . import task_context_pilot_evidence_handoff as evidence_handoff
from . import task_context_pilot_gate as gate
from . import task_context_pilot_handoff as handoff
from . import task_context_pilot_history_acceptance as custody
from . import task_context_pilot_input_lineage as lineage
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output
from . import task_context_pilot_replay as replay

TEMPLATE = 'openworkgraph.task-context-delivery-action-template.v1'
DECLARATIONS = 'openworkgraph.task-context-delivery-action-declarations.v1'
FORMAT = 'openworkgraph.task-context-delivery-action-queue.v1'
STATUSES = ('unassigned', 'queued', 'in_progress', 'review_submitted')
PRIORITIES = ('known_failure_review', 'missing_evidence_review', 'independent_review')
ACTIONS = (*evidence_handoff.ACTIONS, *delivery.CUSTODY_ACTIONS.values(), delivery.HISTORY_ACTION)
FAILURES = ('review_failed_relevance_gate', 'review_original_suite_failure',
            'resolve_declared_operational_block')
ROW_FIELDS = ('action_id', 'responsible_owner_id', 'reviewer_id', 'due_date',
              'status', 'submitted_date', 'submission_sha256')
MAX_ACTIONS = 48000
require = ab.require


def _digest(body, field):
    result = {**body, field: ab.digest(body)}
    ws.json_bytes(result)
    return result


def _priority(action):
    require(action in ACTIONS, 'Unknown original delivery action')
    if action in FAILURES:
        return 'known_failure_review'
    if action == 'independent_implementation_review':
        return 'independent_review'
    return 'missing_evidence_review'


def _derive(original, operational_plan, as_of):
    require(original['format'] == delivery.FORMAT
            and original['execution_authorized'] is False
            and original['original_reviews_overridden'] is False
            and original['original_reviews_recomputed'] is True
            and original['delivery_handoff_review_sha256'] == ab.digest({
                k: v for k, v in original.items() if k != 'delivery_handoff_review_sha256'}),
            'Expected exact original delivery review')
    require(operational_plan['suite_sha256'] == original['suite_sha256'],
            'Original operational plan scope differs')
    handoff._date(as_of)
    declared = operational_plan['specification']['members']
    ids = [m['member_id'] for m in declared]
    require(len(set(ids)) == len(ids)
            and [m['member_id'] for m in original['members']] == ids,
            'Original delivery member population differs')
    rows = []
    counts = dict.fromkeys(ACTIONS, 0)
    seen = set()

    def add(mid, source, action, owner=None, reviewer=None):
        require(isinstance(action, dict) and action.get('action') in ACTIONS,
                'Unknown original action')
        key = {'member_id': mid, 'source': source, 'original_action': action}
        action_id = ab.digest({'delivery_handoff_review_sha256':
                               original['delivery_handoff_review_sha256'], **key})
        require(action_id not in seen and len(rows) < MAX_ACTIONS,
                'Duplicate or excessive original delivery actions')
        seen.add(action_id)
        counts[action['action']] += 1
        rows.append({
            'action_id': action_id, **key, 'priority': _priority(action['action']),
            'required_owner_id': owner, 'required_reviewer_id': reviewer,
            'original_gate_remains_open': action['action'] != 'independent_implementation_review',
            'review_only': True,
        })

    for action in original['shared_review_actions']:
        add(None, 'shared_relevance', action)
    for member, plan in zip(original['members'], declared):
        mid = member['member_id']
        owner = plan['operational_owner_id']
        require(handoff._identifier(owner), 'Invalid original declared owner')
        controls = {r['obligation']: r['reviewer_id'] for r in plan['obligations']}
        require(set(controls) == set(handoff.OBLIGATIONS), 'Original obligation population differs')
        for action in member['operational_review_actions']:
            obligation = action['obligation']
            require(obligation is None or obligation in controls,
                    'Unknown original operational obligation')
            add(mid, 'member_operational', action, owner, controls.get(obligation))
        for action in member['receipt_review_actions']:
            require(ab.pin(action['slot_id']), 'Invalid original receipt action slot')
            add(mid, 'member_receipt_custody', action, owner)
    require(counts == original['action_counts'], 'Original action population differs')
    require(bool(rows), 'Original delivery review has no action population')
    rows.sort(key=lambda r: (PRIORITIES.index(r['priority']), r['member_id'] or '',
                            r['source'], r['action_id']))
    body = {
        'format': TEMPLATE, 'suite_sha256': original['suite_sha256'],
        'suite_review_sha256': original['suite_review_sha256'],
        'delivery_handoff_review_sha256': original['delivery_handoff_review_sha256'],
        'original_operational_plan_sha256': operational_plan['handoff_sha256'],
        'original_declared_review_date': as_of,
        'original_delivery_disposition': original['delivery_handoff_disposition'],
        'original_action_counts': counts, 'actions': rows,
        'execution_authorized': False,
    }
    return _digest(body, 'action_template_sha256')


def _original(args, *, source_data, options, reconcile):
    roots, frozen, preparation, policies, plan, plan_pin, review_inputs, suite_inputs, entries, evidence_dir, pin = args
    require(ab.pin(pin), 'Independent original delivery review digest required')
    result = delivery.review(roots, frozen, preparation, policies, plan, plan_pin,
                             review_inputs, suite_inputs, entries, evidence_dir,
                             source_data=source_data, options=options, reconcile=reconcile,
                             confirmed=True)
    require(result['delivery_handoff_review_sha256'] == pin,
            'Original delivery review differs from independently retained digest')
    return _derive(result, policies['handoff_plan'], review_inputs['handoff_inputs']['as_of'])


def template(*args, source_data=None, options=None, reconcile=None, confirmed=False):
    require(confirmed is True, 'Explicit private original action inspection required')
    return _original(args, source_data=source_data, options=options, reconcile=reconcile)


def declaration_template(original, original_pin):
    """Provide explicit unassigned rows; no invented owner, date or evidence."""
    require(original['format'] == TEMPLATE
            and ab.pin(original_pin) and original['action_template_sha256'] == original_pin
            and ab.digest({k: v for k, v in original.items() if k != 'action_template_sha256'}) == original_pin,
            'Expected exact independently retained original action template')
    return {'format': DECLARATIONS, 'action_template_sha256': original_pin,
            'rows': [{'action_id': r['action_id'], 'responsible_owner_id': r['required_owner_id'],
                      'reviewer_id': r['required_reviewer_id'], 'due_date': None,
                      'status': 'unassigned', 'submitted_date': None, 'submission_sha256': None}
                     for r in original['actions']]}


def _assignments(original, original_pin, declarations, declaration_pin, as_of):
    gate.exact(declarations, ('format', 'action_template_sha256', 'rows'), 'action declarations')
    require(declarations['format'] == DECLARATIONS
            and declarations['action_template_sha256'] == original_pin
            and ab.pin(declaration_pin) and ab.digest(declarations) == declaration_pin,
            'Original assignment declaration or independent digest changed')
    current = handoff._date(as_of)
    start = handoff._date(original['original_declared_review_date'])
    require(current >= start, 'Assignment inspection predates original declared review')
    actions = {r['action_id']: r for r in original['actions']}
    require(isinstance(declarations['rows'], list) and len(declarations['rows']) == len(actions),
            'Every original action requires an explicit assignment row')
    found, pins = {}, set()
    for row in declarations['rows']:
        gate.exact(row, ROW_FIELDS, 'action assignment')
        aid = row['action_id']
        require(aid in actions and aid not in found and row['status'] in STATUSES,
                'Unknown or duplicate original action assignment')
        action = actions[aid]
        owner, reviewer = row['responsible_owner_id'], row['reviewer_id']
        if action['required_owner_id'] is not None:
            require(owner == action['required_owner_id'], 'Original declared operational owner changed')
        if action['required_reviewer_id'] is not None:
            require(reviewer == action['required_reviewer_id'], 'Original declared control reviewer changed')
        require(owner is None or handoff._identifier(owner), 'Invalid declared action owner')
        require(reviewer is None or handoff._identifier(reviewer), 'Invalid declared action reviewer')
        require(owner is None or reviewer is None or owner.casefold() != reviewer.casefold(),
                'Declared owner and reviewer must be distinct')
        due, submitted, pin = row['due_date'], row['submitted_date'], row['submission_sha256']
        status = row['status']
        if status == 'unassigned':
            require(due is None and submitted is None and pin is None,
                    'Unassigned action cannot claim deadline or submitted evidence')
            overdue, days = None, None
        else:
            require(owner is not None and reviewer is not None,
                    'Assigned action requires declared responsible owner and distinct reviewer')
            deadline = handoff._date(due)
            require(deadline >= start, 'Declared deadline predates original review')
            days = (deadline - current).days
            overdue = days < 0
            if status == 'review_submitted':
                stamp = handoff._date(submitted)
                require(start <= stamp <= current and ab.pin(pin) and pin not in pins,
                        'Submitted action requires unique retained evidence and valid declared date')
                pins.add(pin)
            else:
                require(submitted is None and pin is None,
                        'Action not submitted cannot claim submitted evidence')
        found[aid] = {**action, **row, 'days_until_declared_due': days,
                      'declared_due_date_passed': overdue,
                      'submission_bytes_checked': status == 'review_submitted',
                      'submission_content_verified': False,
                      'reviewer_identity_verified': False,
                      'original_action_resolved': False}
    require(set(found) == set(actions), 'Original assignment population changed')
    rows = [found[r['action_id']] for r in original['actions']]
    rows.sort(key=lambda r: (PRIORITIES.index(r['priority']),
                            r['status'] == 'unassigned',
                            r['due_date'] or '9999-12-31', r['action_id']))
    return rows, pins


@replay.unchanged_sources
def review(*args, original, original_pin, declarations, declaration_pin, submission_dir,
           as_of, source_data=None, options=None, reconcile=None, confirmed=False):
    require(confirmed is True and ab.pin(original_pin),
            'Explicit private queue review and independent original template required')
    opts = {'source_data': source_data, 'options': options, 'reconcile': reconcile}
    roots, frozen = args[:2]
    before = custody._statuses(roots, frozen)
    expected = _original(args, **opts)
    require(expected['action_template_sha256'] == original_pin and ws.same_json(expected, original),
            'Original action template differs from independently retained digest')
    output.disjoint_outputs([submission_dir], brief._protected(args, source_data))
    rows, pins = _assignments(expected, original_pin, declarations, declaration_pin, as_of)
    inventory = handoff._evidence_inventory(submission_dir, pins)
    require(all(v > 0 for v in inventory.values()), 'Submitted evidence must not be empty')
    require(_original(args, **opts) == expected
            and _assignments(expected, original_pin, declarations, declaration_pin, as_of) == (rows, pins)
            and handoff._evidence_inventory(submission_dir, pins) == inventory
            and custody._statuses(roots, frozen) == before,
            'Original delivery actions, assignments or evidence changed during review')
    counts = dict.fromkeys(STATUSES, 0)
    counts.update(Counter(r['status'] for r in rows))
    body = {
        'format': FORMAT, 'suite_sha256': expected['suite_sha256'],
        'suite_review_sha256': expected['suite_review_sha256'],
        'delivery_handoff_review_sha256': expected['delivery_handoff_review_sha256'],
        'action_template_sha256': original_pin, 'declarations_sha256': declaration_pin,
        'declared_as_of_date': as_of,
        'original_delivery_disposition': expected['original_delivery_disposition'],
        'original_action_counts': expected['original_action_counts'],
        'assignment_status_counts': counts, 'original_action_count': len(rows),
        'declared_due_date_passed_count': sum(r['declared_due_date_passed'] is True for r in rows),
        'submitted_for_review_count': counts['review_submitted'],
        'resolved_original_action_count': 0,
        'actions': rows,
        'retained_submission_inventory': [{'sha256': pin, 'bytes': size} for pin, size in inventory.items()],
        'original_decisions_overridden': False, 'original_reviews_recomputed': True,
        'reviewer_identity_verified': False, 'reviewer_independence_verified': False,
        'submission_content_verified': False, 'trusted_chronology_verified': False,
        'provider_transmission_verified': False, 'business_outcomes_verified': False,
        'deployment_readiness_verified': False, 'execution_authorized': False,
        'interpretation': 'Private declared assignment queue only. Submitted evidence awaits separate '
                          'independent review and does not resolve any original action or gate. '
                          'No automatic retry, source change or implementation authorization.',
    }
    return _digest(body, 'delivery_action_queue_sha256')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('template', 'review'):
        p = sub.add_parser(name)
        brief.add_review_arguments(p)
        if name == 'template':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--declaration-template', type=Path, required=True)
        else:
            for flag in ('action-template', 'declarations', 'submissions'):
                p.add_argument('--' + flag, type=Path, required=True)
            for flag in ('action-template', 'declarations'):
                p.add_argument('--' + flag + '-sha256', required=True)
            p.add_argument('--as-of', required=True)
            group = p.add_mutually_exclusive_group(required=True)
            group.add_argument('--output', type=Path)
            group.add_argument('--verify-report', type=Path)
    a = parser.parse_args(argv)
    try:
        args, opts, protected = brief.load_review_arguments(a)
        if a.command == 'template':
            output.disjoint_outputs([a.output], [*protected, a.declaration_template])
            output.disjoint_outputs([a.declaration_template], protected)
            for path in (a.output, a.declaration_template):
                ws.private_dir(path.parent)
                require(not path.exists() and not path.is_symlink(), 'Use new exclusive action files')
            result = template(*args, **opts)
            pin = result['action_template_sha256']
            collector.save(a.output, ws.json_bytes(result))
            collector.save(a.declaration_template, ws.json_bytes(declaration_template(result, pin)))
        else:
            target = a.output or a.verify_report
            output.disjoint_outputs([target], [*protected, a.action_template, a.declarations, a.submissions])
            output.disjoint_outputs([a.submissions], protected)
            result = review(*args, original=lineage._json(a.action_template),
                            original_pin=a.action_template_sha256, declarations=lineage._json(a.declarations),
                            declaration_pin=a.declarations_sha256, submission_dir=a.submissions,
                            as_of=a.as_of, **opts)
            pin = result['delivery_action_queue_sha256']
            raw = ws.json_bytes(result)
            if a.output:
                ws.private_dir(target.parent)
                require(not target.exists() and not target.is_symlink(), 'Use a new exclusive queue report')
                collector.save(target, raw)
            else:
                require(batch._private_bytes(target, ws.MAX_JSON) == raw,
                        'Saved queue differs from exact current recomputation')
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Delivery action queue refused; inspect exact original review and assignment pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
