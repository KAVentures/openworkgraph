"""Private enterprise pilot handoff: review-only, never an execution grant.

Recompute the original multi-provider suite, retain every declared operational
obligation, verify exact local evidence bytes, and preserve expired/blocked
declarations. Evidence content and reviewer identities are not authenticated.
"""
import argparse
from collections import Counter
from datetime import date
from pathlib import Path
import re

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_gate as gate
from . import task_context_pilot_provider_suite as suite
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output
from . import task_context_pilot_review_assembly as assembly
from . import task_context_pilot_replay as replay

SPEC = 'openworkgraph.task-context-handoff-spec.v1'
PLAN = 'openworkgraph.task-context-handoff-plan.v1'
DECLARATIONS = 'openworkgraph.task-context-handoff-declarations.v1'
FORMAT = 'openworkgraph.task-context-handoff-review.v1'
OBLIGATIONS = (
    'permission_and_security_review',
    'source_state_isolation',
    'independent_business_outcome_review',
    'rollback_and_human_override',
    'drift_monitoring_and_stop_conditions',
    'operational_ownership_and_support',
)
DISPOSITIONS = ('pending', 'declared_satisfied', 'declared_blocked')
STATES = ('pending', 'declared_satisfied_current', 'declared_satisfied_expired', 'declared_blocked')
MAX_EVIDENCE_BYTES = 2 * 1024 * 1024
MAX_TOTAL_BYTES = 48 * 1024 * 1024
require = ab.require


def _identifier(value):
    return isinstance(value, str) and bool(ab.ID.fullmatch(value))


def _date(value):
    require(isinstance(value, str) and bool(re.fullmatch(r'\d{4}-\d{2}-\d{2}', value)),
            'Use an explicit ISO calendar date')
    parsed = date.fromisoformat(value)
    require(parsed.isoformat() == value, 'Invalid date')
    return parsed


def _source_inputs(frozen, source_data):
    if frozen['specification']['evidence_scope'] == 'output_only':
        require(source_data is None, 'Output-only suite cannot accept joint evidence')
        return None
    ids = {m['member_id'] for m in frozen['members']}
    require(isinstance(source_data, dict) and set(source_data) == ids,
            'Every joint member must retain source inputs')
    return {mid: {k: v[k] for k in ('source_plan', 'joint_criteria')}
            for mid, v in source_data.items()}


def _normalize(frozen, specification):
    gate.exact(specification, ('format', 'suite_sha256', 'declared_freeze_date', 'members'),
               'handoff specification')
    require(specification['format'] == SPEC and specification['suite_sha256'] == frozen['suite_sha256'],
            'Handoff specification belongs to a different suite')
    _date(specification['declared_freeze_date'])
    members = specification['members']
    ids = [m['member_id'] for m in frozen['members']]
    require(isinstance(members, list) and len(members) == len(ids),
            'All provider members require an operational handoff')
    indexed = {}
    for member in members:
        gate.exact(member, ('member_id', 'operational_owner_id', 'obligations'), 'handoff member')
        mid, owner = member['member_id'], member['operational_owner_id']
        require(mid in ids and mid not in indexed and _identifier(owner), 'Invalid member or owner')
        controls = member['obligations']
        require(isinstance(controls, list) and len(controls) == len(OBLIGATIONS),
                'Every required operational obligation must be declared')
        by_key = {}
        for control in controls:
            gate.exact(control, ('obligation', 'reviewer_id', 'maximum_age_days'), 'handoff obligation')
            key, reviewer = control['obligation'], control['reviewer_id']
            require(key in OBLIGATIONS and key not in by_key and _identifier(reviewer)
                    and reviewer.casefold() != owner.casefold()
                    and gate.integer(control['maximum_age_days'], 1, 366),
                    'Invalid obligation, independent reviewer declaration or expiry')
            by_key[key] = dict(control)
        indexed[mid] = {'member_id': mid, 'operational_owner_id': owner,
                        'obligations': [by_key[key] for key in OBLIGATIONS]}
    return {'format': SPEC, 'suite_sha256': frozen['suite_sha256'],
            'declared_freeze_date': specification['declared_freeze_date'],
            'members': [indexed[mid] for mid in ids]}


def freeze(roots, frozen_suite, suite_pin, specification, *, source_inputs=None,
           options=None, confirmed=False):
    require(confirmed is True, 'Explicit handoff obligations approval required')
    suite.verify(roots, frozen_suite, suite_pin, source_inputs=source_inputs, options=options)
    normalized = _normalize(frozen_suite, specification)
    body = {
        'format': PLAN, 'suite_sha256': suite_pin, 'specification': normalized,
        'evidence_scope': frozen_suite['specification']['evidence_scope'],
        'primary_arm': frozen_suite['primary_arm'],
        'required_member_ids': [m['member_id'] for m in frozen_suite['members']],
        'required_obligation_count': len(frozen_suite['members']) * len(OBLIGATIONS),
        'prospective_registration_verified': False, 'reviewer_independence_verified': False,
        'permissions_verified': False, 'business_outcomes_verified': False,
        'execution_authorized': False,
    }
    result = {**body, 'handoff_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def verify(roots, frozen_suite, suite_pin, plan, plan_pin, *, source_inputs=None, options=None):
    require(isinstance(plan, dict) and ab.pin(plan_pin) and plan.get('handoff_sha256') == plan_pin
            and ab.digest({k: v for k, v in plan.items() if k != 'handoff_sha256'}) == plan_pin,
            'Handoff plan or independent digest changed')
    expected = freeze(roots, frozen_suite, suite_pin, plan['specification'],
                      source_inputs=source_inputs, options=options, confirmed=True)
    require(ws.same_json(expected, plan), 'Handoff plan no longer reproduces')
    return expected


def template(plan, suite_review_pin):
    require(isinstance(plan, dict) and plan.get('format') == PLAN and ab.pin(suite_review_pin),
            'Exact frozen handoff plan and independently retained suite review digest required')
    return {
        'format': DECLARATIONS, 'handoff_sha256': plan['handoff_sha256'],
        'suite_review_sha256': suite_review_pin,
        'rows': [{'member_id': m['member_id'], 'obligation': c['obligation'],
                  'disposition': 'pending', 'reviewer_id': None, 'review_date': None,
                  'evidence_sha256': None}
                 for m in plan['specification']['members'] for c in m['obligations']],
    }


def _declarations(plan, declarations, declaration_pin, suite_review_pin, as_of):
    gate.exact(declarations, ('format', 'handoff_sha256', 'suite_review_sha256', 'rows'),
               'handoff declarations')
    require(ab.pin(declaration_pin) and ab.digest(declarations) == declaration_pin
            and declarations['format'] == DECLARATIONS
            and declarations['handoff_sha256'] == plan['handoff_sha256']
            and declarations['suite_review_sha256'] == suite_review_pin,
            'Handoff declarations or independent digest changed')
    current = _date(as_of)
    start = _date(plan['specification']['declared_freeze_date'])
    require(current >= start, 'Review date precedes declared freeze date')
    controls = {(m['member_id'], c['obligation']): c
                for m in plan['specification']['members'] for c in m['obligations']}
    rows = declarations['rows']
    require(isinstance(rows, list) and len(rows) == len(controls),
            'Every operational obligation requires an explicit declaration')
    found, pins = {}, set()
    for row in rows:
        gate.exact(row, ('member_id', 'obligation', 'disposition', 'reviewer_id',
                         'review_date', 'evidence_sha256'), 'handoff declaration')
        key = row['member_id'], row['obligation']
        require(key in controls and key not in found and row['disposition'] in DISPOSITIONS,
                'Invalid or duplicate operational obligation')
        control = controls[key]
        pin = row['evidence_sha256']
        age = None
        if row['disposition'] == 'pending':
            require(all(row[k] is None for k in ('reviewer_id', 'review_date', 'evidence_sha256')),
                    'Pending obligation cannot claim reviewed evidence')
            state = 'pending'
        else:
            require(row['reviewer_id'] == control['reviewer_id'] and ab.pin(pin) and pin not in pins,
                    'Expected declared reviewer and unique retained evidence document')
            reviewed = _date(row['review_date'])
            require(start <= reviewed <= current, 'Review date is outside declared review window')
            age = (current - reviewed).days
            pins.add(pin)
            state = ('declared_blocked' if row['disposition'] == 'declared_blocked'
                     else 'declared_satisfied_expired' if age > control['maximum_age_days']
                     else 'declared_satisfied_current')
        found[key] = {
            'member_id': key[0], 'obligation': key[1],
            'declared_reviewer_id': control['reviewer_id'],
            'maximum_age_days': control['maximum_age_days'], 'review_age_days': age,
            'review_date': row['review_date'], 'evidence_sha256': pin, 'state': state,
            'evidence_content_verified': False, 'reviewer_identity_verified': False,
        }
    require(set(found) == set(controls), 'Handoff declaration population changed')
    return [found[key] for key in controls], pins


def _evidence_inventory(directory, pins):
    directory = ws.private_dir(directory)
    ws.exact_names(directory, [pin + '.bin' for pin in pins])
    inventory, total = {}, 0
    for pin in sorted(pins):
        raw = assembly._private_file(directory / (pin + '.bin'))
        total += len(raw)
        require(len(raw) <= MAX_EVIDENCE_BYTES and total <= MAX_TOTAL_BYTES
                and collector.sha(raw) == pin, 'Evidence bytes changed or exceed local budget')
        inventory[pin] = len(raw)
    return inventory


def _isolated(directory, roots, source_data):
    protected = list(roots.values())
    if source_data is not None:
        protected.extend(data['documents_dir'] for data in source_data.values())
    output.disjoint_outputs([directory], protected)


def _member_state(member_decision, rows):
    if member_decision == 'criteria_not_met' or any(r['state'] == 'declared_blocked' for r in rows):
        return 'blocked'
    if member_decision == 'additional_evidence_required' or any(
            r['state'] != 'declared_satisfied_current' for r in rows):
        return 'additional_evidence_required'
    require(member_decision == 'declared_criteria_met_review_required', 'Unknown original suite decision')
    return 'independent_implementation_review_required'


@replay.unchanged_sources
def review(roots, frozen_suite, suite_pin, plan, plan_pin, inputs, suite_review_pin,
           declarations, declaration_pin, evidence_dir, as_of, *, source_data=None,
           options=None, reconcile=None, confirmed=False):
    """Recompute original suite, verify exact declared evidence, preserve blockers."""
    require(confirmed is True and ab.pin(suite_review_pin),
            'Explicit local review and independently retained suite result digest required')
    source_inputs = _source_inputs(frozen_suite, source_data)
    verify(roots, frozen_suite, suite_pin, plan, plan_pin, source_inputs=source_inputs, options=options)
    _isolated(evidence_dir, roots, source_data)
    rows, pins = _declarations(plan, declarations, declaration_pin, suite_review_pin, as_of)
    inventory = _evidence_inventory(evidence_dir, pins)
    original = suite.review(roots, frozen_suite, suite_pin, inputs,
                            source_data=source_data, options=options, reconcile=reconcile, confirmed=True)
    require(original['suite_review_sha256'] == suite_review_pin
            and original['execution_authorized'] is False
            and original['business_outcomes_verified'] is False,
            'Original recomputed suite decision differs from the independently retained digest')
    # A handoff is a separate layer: neither an expired nor a blocked control
    # can be made current by favorable quality or financial metrics.
    members = []
    for member in plan['specification']['members']:
        mid = member['member_id']
        previous = next(m for m in original['members'] if m['member_id'] == mid)
        obligations = [r for r in rows if r['member_id'] == mid]
        counts = dict.fromkeys(STATES, 0)
        counts.update(Counter(r['state'] for r in obligations))
        members.append({
            'member_id': mid, 'operational_owner_id': member['operational_owner_id'],
            'original_member_decision': previous['decision'],
            'workspace_review_sha256': previous['workspace_review_sha256'],
            'joint_review_sha256': previous['joint_review_sha256'],
            'effort_gate': previous['effort_gate'],
            'obligation_counts': counts, 'obligations': obligations,
            'handoff_disposition': _member_state(previous['decision'], obligations),
        })
    dispositions = [m['handoff_disposition'] for m in members]
    decision = ('blocked' if 'blocked' in dispositions else
                'additional_evidence_required' if 'additional_evidence_required' in dispositions
                else 'independent_implementation_review_required')
    require(_evidence_inventory(evidence_dir, pins) == inventory
            and _declarations(plan, declarations, declaration_pin, suite_review_pin, as_of) == (rows, pins),
            'Handoff evidence or declarations changed during recomputation')
    verify(roots, frozen_suite, suite_pin, plan, plan_pin, source_inputs=source_inputs, options=options)
    body = {
        'format': FORMAT, 'suite_sha256': suite_pin, 'handoff_sha256': plan_pin,
        'suite_review_sha256': suite_review_pin, 'declarations_sha256': declaration_pin,
        'declared_as_of_date': as_of, 'original_suite_decision': original['decision'],
        'members': members, 'required_obligation_count': len(rows),
        'retained_evidence_inventory': [{'sha256': pin, 'bytes': size} for pin, size in inventory.items()],
        'handoff_disposition': decision, 'evidence_bytes_checked': True,
        'review_date_attested': False, 'reviewer_identity_verified': False,
        'reviewer_independence_verified': False, 'evidence_content_verified': False,
        'permissions_verified': False, 'rollback_test_verified': False,
        'drift_monitoring_verified': False, 'business_outcomes_verified': False,
        'deployment_readiness_verified': False, 'execution_authorized': False,
        'interpretation': 'Original suite recomputed and exact declared evidence retained. '
                          'Current declarations are not authenticated or semantically validated. '
                          'Independent implementation review remains mandatory; no deployment grant.',
    }
    result = {**body, 'handoff_review_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('freeze', 'template', 'review'):
        p = sub.add_parser(name)
        for arg in ('members', 'suite'):
            p.add_argument('--' + arg, type=Path, required=True)
        p.add_argument('--suite-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'freeze':
            p.add_argument('--specification', type=Path, required=True)
            p.add_argument('--output', type=Path, required=True)
        else:
            p.add_argument('--handoff', type=Path, required=True)
            p.add_argument('--handoff-sha256', required=True)
            p.add_argument('--suite-review-sha256', required=True)
            if name == 'template':
                p.add_argument('--output', type=Path, required=True)
            else:
                p.add_argument('--declarations', type=Path, required=True)
                p.add_argument('--declarations-sha256', required=True)
                p.add_argument('--evidence', type=Path, required=True)
                p.add_argument('--as-of', required=True)
                group = p.add_mutually_exclusive_group(required=True)
                group.add_argument('--output', type=Path)
                group.add_argument('--verify-report', type=Path)
    a = parser.parse_args(argv)
    try:
        frozen = ws.load_json(a.suite)
        roots, inputs, sources = suite._load_members(frozen['specification'], a.members,
                                                     reviewing=a.command != 'freeze')
        options, reconcile = source._local_checkers() if sources is not None else (None, None)
        source_inputs = _source_inputs(frozen, sources)
        base = (roots, frozen, a.suite_sha256)
        if a.command == 'freeze':
            result = freeze(*base, ws.load_json(a.specification), source_inputs=source_inputs,
                            options=options, confirmed=True)
            pin = result['handoff_sha256']
        else:
            plan = ws.load_json(a.handoff)
            if a.command == 'template':
                verify(*base, plan, a.handoff_sha256, source_inputs=source_inputs, options=options)
                # Recompute the review before generating declarations bound to it.
                original = suite.review(*base, inputs, source_data=sources,
                                        options=options, reconcile=reconcile, confirmed=True)
                require(original['suite_review_sha256'] == a.suite_review_sha256,
                        'Original recomputed suite decision changed')
                result = template(plan, a.suite_review_sha256)
                pin = ab.digest(result)
            else:
                result = review(*base, plan, a.handoff_sha256, inputs, a.suite_review_sha256,
                                ws.load_json(a.declarations), a.declarations_sha256,
                                a.evidence, a.as_of, source_data=sources, options=options,
                                reconcile=reconcile, confirmed=True)
                pin = result['handoff_review_sha256']
        protected = [a.members]
        if a.command == 'review':
            protected.append(a.evidence)
        if a.output:
            output.disjoint_outputs([a.output], protected)
            require(not a.output.exists() and not a.output.is_symlink(),
                    'Use new exclusive private output')
            ws.private_dir(a.output.parent)
            collector.save(a.output, ws.json_bytes(result))
        else:
            output.disjoint_outputs([a.verify_report], protected)
            require(assembly._private_file(a.verify_report) == ws.json_bytes(result),
                    'Saved handoff report differs from exact recomputation')
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Pilot handoff refused; check exact suite, declarations, evidence and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
