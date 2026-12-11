"""Private read-only readiness and review worklist for matched pilot coordinators.

Incomplete member artifacts are explicit, not inferred from invalid data.
Recompute the original review contracts wherever available, retain all known
failures, and only compute the full suite when every required input exists.
No model invocation, source action, or deployment authorization.
"""
import argparse
from collections import Counter
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_effort as effort
from . import task_context_pilot_gate as gate
from . import task_context_pilot_provider_suite as suite
from . import task_context_pilot_review_assembly as assembly
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

STAGE = 'openworkgraph.task-context-coordinator-stage.v1'
FORMAT = 'openworkgraph.task-context-coordinator-readiness.v1'
MAX_STAGING_BYTES = 64 * 1024 * 1024
SESSION_FIELDS = ('packet', 'key', 'key_sha256', 'session', 'session_sha256')
STAGE_FIELDS = ('format', 'member_id', 'workspace_sha256', 'session_sha256',
                'key_sha256', 'review_input_sha256', 'source_assignments_sha256')
DECISIONS = ('criteria_not_met', 'additional_evidence_required',
             'declared_criteria_met_review_required')
ACTIONS = ('investigate_interrupted_attempts', 'collect_missing_attempts',
           'prepare_review_session', 'assemble_independent_review',
           'retain_source_documents', 'review_known_failure',
           'resolve_unmet_evidence', 'await_other_members',
           'independent_suite_review')
require = ab.require


def stage_template(member):
    return {'format': STAGE, 'member_id': member['member_id'],
            'workspace_sha256': member['workspace_sha256'],
            'session_sha256': None, 'key_sha256': None,
            'review_input_sha256': None, 'source_assignments_sha256': None}


def _validate_stage(member, stage, stage_pin, scope):
    gate.exact(stage, STAGE_FIELDS, 'coordinator stage declaration')
    require(ab.pin(stage_pin) and ab.digest(stage) == stage_pin
            and stage['format'] == STAGE and stage['member_id'] == member['member_id']
            and stage['workspace_sha256'] == member['workspace_sha256'],
            'Stage declaration identity or independent digest changed')
    for key in STAGE_FIELDS[3:]:
        require(stage[key] is None or ab.pin(stage[key]), 'Invalid stage artifact digest')
    require((stage['session_sha256'] is None) == (stage['key_sha256'] is None),
            'Session and key digests must be declared together')
    require(stage['review_input_sha256'] is None or stage['session_sha256'] is not None,
            'Final review input requires the original session and key digests')
    require(scope == 'joint_required' or stage['source_assignments_sha256'] is None,
            'Output-only suite cannot accept joint source declarations')


def _session_from(value):
    gate.exact(value, SESSION_FIELDS, 'coordinator session inputs')
    return tuple(value[k] for k in SESSION_FIELDS)


def _session_projection(root, member, stage, evidence, mode):
    declared = stage['session_sha256'] is not None
    separate, complete = evidence['session'], evidence['review_input']
    require(declared == (separate is not None or complete is not None),
            'Missing or unexpected original review session artifacts')
    if not declared:
        return None, None
    if complete is not None:
        require(isinstance(complete, dict), 'Invalid original review input')
        embedded = {k: complete[k] for k in SESSION_FIELDS}
        if separate is not None:
            _session_from(separate)
            require(ws.same_json(embedded, separate), 'Separate and assembled session artifacts differ')
        separate = embedded
    packet, key, key_pin, saved, saved_pin = _session_from(separate)
    require(saved_pin == stage['session_sha256'] and key_pin == stage['key_sha256'],
            'Original session or key differs from independently declared digest')
    output.verify_session(root, member['workspace_sha256'], packet, key, key_pin, saved, saved_pin)
    require(saved['review_mode'] == mode, 'Original review mode differs from frozen suite')
    projection = {
        'session_sha256': saved_pin, 'packet_sha256': saved['packet_sha256'],
        'retained_inventory_sha256': saved['external_inventory_sha256'],
        'review_mode': mode, 'review_entry_count': len(packet['entries']),
        'incomplete_inventory_explicitly_allowed': saved['incomplete_inventory_explicitly_allowed'],
        'all_slots_have_terminal_receipts': saved['all_slots_have_terminal_receipts'],
        'reviewer_identity_verified': False,
    }
    return projection, separate


def _output_projection(root, member, stage, evidence, frozen, session):
    value = evidence['review_input']
    pin = stage['review_input_sha256']
    require((value is None) == (pin is None), 'Missing or unexpected assembled review input')
    if value is None:
        return None
    require(ab.digest(value) == pin and session is not None, 'Assembled review input digest changed')
    mode = frozen['specification']['review_mode']
    validated = assembly._validate(root, member['workspace_sha256'], value, mode)
    plan = ws.open_workspace(root, member['workspace_sha256'])[1]['plan']
    effort_report = effort.evaluate(plan, member['workspace_sha256'], value['effort'], value['effort_sha256'])
    threshold = frozen['specification']['minimum_effort_reduction_bps']
    effort_gate = None if threshold is None else effort.criterion(
        effort_report, frozen['primary_arm'], threshold)
    require(validated['review_input_sha256'] == pin
            and validated['retained_inventory_sha256'] == session['retained_inventory_sha256'],
            'Review input differs from verified session inventory')
    return {'review_input_sha256': pin, 'workspace_review_sha256': validated['workspace_review_sha256'],
            'effort_report_sha256': validated['effort_report_sha256'],
            'output_only_decision': validated['output_only_decision'], 'effort_gate': effort_gate}


def _source_projection(root, member, stage, evidence, frozen, source_inputs, options, reconcile):
    value = evidence['source_return']
    pin = stage['source_assignments_sha256']
    require((value is None) == (pin is None), 'Missing or unexpected source document declaration')
    if value is None:
        return None, None, None
    require(frozen['specification']['evidence_scope'] == 'joint_required'
            and callable(reconcile), 'Joint source evidence requires original local checker')
    gate.exact(value, ('assignments', 'assignments_sha256', 'documents_dir'), 'source return')
    require(value['assignments_sha256'] == pin and ab.digest(value['assignments']) == pin,
            'Source assignment digest changed')
    mid = member['member_id']
    inputs = source_inputs[mid]
    data = {**inputs, **value}
    mapping, documents = source._document_inventory(inputs['source_plan'], value['assignments'],
                                                    value['documents_dir'])
    verified = source.review(root, member['workspace_sha256'], inputs['source_plan'],
                             member['source_plan_sha256'], value['assignments'], pin,
                             value['documents_dir'], options=options, reconcile=reconcile, confirmed=True)
    counts = dict.fromkeys(source.STATUSES, 0)
    counts.update(Counter(row['status'] for row in verified['slots']))
    result = {
        'source_review_sha256': verified['source_review_sha256'],
        'source_assignments_sha256': pin, 'retained_inventory_sha256': verified['external_inventory_sha256'],
        'status_counts': counts, 'planned_holdout_slots': verified['planned_holdout_slots'],
        'historical_source_review_only': True, 'current_source_state_verified': False,
        'business_outcomes_verified': False,
    }
    return result, data, (mapping, documents)


def _actions(status, session, reviewed, src, member_result, scope):
    actions = []
    if status['dispositions']['interrupted']:
        actions.append('investigate_interrupted_attempts')
    if status['dispositions']['missing']:
        actions.append('collect_missing_attempts')
    if session is None:
        actions.append('prepare_review_session')
    elif reviewed is None:
        actions.append('assemble_independent_review')
    if scope == 'joint_required' and src is None:
        actions.append('retain_source_documents')
    decision = None if member_result is None else member_result['decision']
    known_failure = decision == 'criteria_not_met' or (
        reviewed is not None and (reviewed['output_only_decision'] == 'criteria_not_met'
                                  or reviewed['effort_gate'] == 'not_met'))
    if known_failure:
        actions.append('review_known_failure')
    elif decision == 'additional_evidence_required' or (
            reviewed is not None and (reviewed['output_only_decision'] == 'additional_evidence_required'
                                      or reviewed['effort_gate'] == 'unresolved')):
        actions.append('resolve_unmet_evidence')
    return actions, known_failure


def inspect(roots, frozen, suite_pin, evidence, stage_pins, *,
            source_inputs=None, options=None, reconcile=None, confirmed=False):
    """Read-only status; absent stages are explicit nulls, invalid stages are refused."""
    require(confirmed is True, 'Explicit private coordinator inspection required')
    suite.verify(roots, frozen, suite_pin, source_inputs=source_inputs, options=options)
    members = {m['member_id']: m for m in frozen['members']}
    require(isinstance(evidence, dict) and set(evidence) == set(members)
            and isinstance(stage_pins, dict) and set(stage_pins) == set(members),
            'Every frozen member requires an explicit stage declaration and independent digest')
    scope, mode = frozen['specification']['evidence_scope'], frozen['specification']['review_mode']
    before = {mid: ws.status(roots[mid], m['workspace_sha256']) for mid, m in members.items()}
    protected = list(roots.values())
    for mid, item in evidence.items():
        gate.exact(item, ('stage', 'session', 'review_input', 'source_return'), 'coordinator member evidence')
        _validate_stage(members[mid], item['stage'], stage_pins[mid], scope)
        ret = item['source_return']
        if ret is not None:
            path = ws.private_dir(ret['documents_dir'])
            output.disjoint_outputs([path], protected)
            protected.append(path)
    rows, ready, joint_data, source_inventories = [], {}, {}, {}
    for mid, member in members.items():
        item, stage = evidence[mid], evidence[mid]['stage']
        root, status = roots[mid], before[mid]
        session, _ = _session_projection(root, member, stage, item, mode)
        reviewed = _output_projection(root, member, stage, item, frozen, session)
        src, data, inv = _source_projection(root, member, stage, item, frozen, source_inputs,
                                           options, reconcile)
        if src is not None:
            require(src['retained_inventory_sha256'] == status['external_inventory_sha256'],
                    'Source review differs from current attempt inventory')
            joint_data[mid] = data
            source_inventories[mid] = inv
        result = None
        if reviewed is not None and (scope == 'output_only' or src is not None):
            result = suite._member_review(root, member, item['review_input'], frozen,
                                          source_data=data, options=options, reconcile=reconcile)
            require(result['retained_inventory_sha256'] == status['external_inventory_sha256']
                    and result['workspace_review_sha256'] == reviewed['workspace_review_sha256'],
                    'Original member decision differs from verified staged review')
            ready[mid] = item['review_input']
        actions, known_failure = _actions(status, session, reviewed, src, result, scope)
        rows.append({
            'member_id': mid, 'provider': member['provider'], 'workspace_sha256': member['workspace_sha256'],
            'stage_sha256': stage_pins[mid], 'attempt_status_sha256': status['status_sha256'],
            'retained_inventory_sha256': status['external_inventory_sha256'],
            'planned_attempt_count': status['planned_attempt_count'], 'dispositions': status['dispositions'],
            'all_slots_have_terminal_receipts': status['all_slots_have_terminal_receipts'],
            'next_missing_slot_id': (None if status['next_missing_slot'] is None
                                     else status['next_missing_slot']['slot_id']),
            'session': session, 'output_review': reviewed, 'source_review': src,
            'member_review': None if result is None else {
                'decision': result['decision'], 'original_decision': result['original_decision'],
                'workspace_review_sha256': result['workspace_review_sha256'],
                'joint_review_sha256': result['joint_review_sha256'],
                'economics_report_sha256': result['economics_report_sha256'],
            },
            'all_member_review_inputs_recomputed': result is not None,
            'known_review_failure': known_failure, 'recommended_review_actions': actions,
        })
    original = None
    if set(ready) == set(members):
        original = suite.review(roots, frozen, suite_pin, ready,
                                source_data=joint_data if scope == 'joint_required' else None,
                                options=options, reconcile=reconcile, confirmed=True)
        for row, verified in zip(rows, original['members']):
            require(row['member_id'] == verified['member_id']
                    and row['member_review']['decision'] == verified['decision']
                    and row['member_review']['workspace_review_sha256'] == verified['workspace_review_sha256']
                    and row['member_review']['joint_review_sha256'] == verified['joint_review_sha256'],
                    'Original suite review differs from staged member result')
    for row in rows:
        mid = row['member_id']
        if row['all_member_review_inputs_recomputed'] and not row['recommended_review_actions']:
            row['recommended_review_actions'].append(
                'independent_suite_review' if original is not None else 'await_other_members')
        require(all(a in ACTIONS for a in row['recommended_review_actions']), 'Unknown coordinator action')
        item = evidence[mid]
        _validate_stage(members[mid], item['stage'], stage_pins[mid], scope)
        require(ws.status(roots[mid], members[mid]['workspace_sha256']) == before[mid],
                'Member attempt inventory changed during coordinator inspection')
        if item['review_input'] is not None:
            require(ab.digest(item['review_input']) == item['stage']['review_input_sha256'],
                    'Assembled review input changed during inspection')
        _session_projection(roots[mid], members[mid], item['stage'], item, mode)
        if mid in source_inventories:
            data = joint_data[mid]
            require(ab.digest(data['assignments']) == data['assignments_sha256']
                    and source._document_inventory(data['source_plan'], data['assignments'],
                                                   data['documents_dir']) == source_inventories[mid],
                    'Source documents changed during inspection')
    suite.verify(roots, frozen, suite_pin, source_inputs=source_inputs, options=options)
    known_failure = any(r['known_review_failure'] for r in rows)
    decision = ('known_review_failure' if known_failure else
                'suite_inputs_incomplete' if original is None else original['decision'])
    actions = dict.fromkeys(ACTIONS, 0)
    actions.update(Counter(a for row in rows for a in row['recommended_review_actions']))
    body = {
        'format': FORMAT, 'suite_sha256': suite_pin, 'review_mode': mode, 'evidence_scope': scope,
        'member_count': len(rows), 'member_reviews_recomputed': len(ready),
        'planned_provider_slots': frozen['planned_provider_slots'],
        'unique_holdout_cases': len(frozen['holdout_case_ids']),
        'members': rows, 'action_counts': actions, 'coordinator_disposition': decision,
        'original_suite_decision': None if original is None else original['decision'],
        'suite_review_sha256': None if original is None else original['suite_review_sha256'],
        'full_suite_review_recomputed': original is not None,
        'provider_transmission_verified': False, 'reviewer_independence_verified': False,
        'business_outcomes_verified': False, 'deployment_readiness_verified': False,
        'execution_authorized': False,
        'interpretation': 'Read-only partial coordinator worklist; missing artifacts are not passing '
                          'results. Original complete suite review remains mandatory. Known failures '
                          'remain visible. No deployment approval or business-outcome attestation.',
    }
    result = {**body, 'coordinator_readiness_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def _load_staging(directory, frozen, pins):
    directory = ws.private_dir(directory)
    members = {m['member_id']: m for m in frozen['members']}
    require(isinstance(pins, dict) and set(pins) == set(members), 'Exact stage pin population required')
    ws.exact_names(directory, members)
    result, total = {}, 0

    def read(path):
        nonlocal total
        raw = assembly._private_file(path)
        total += len(raw)
        require(total <= MAX_STAGING_BYTES, 'Coordinator staging byte budget exceeded')
        return collector.decode(raw)

    for mid, member in members.items():
        folder = ws.private_dir(directory / mid)
        stage = read(folder / 'stage.json')
        _validate_stage(member, stage, pins[mid], frozen['specification']['evidence_scope'])
        names = {'stage.json'}
        session = complete = src = None
        if stage['review_input_sha256'] is not None:
            names.add('review.json')
            complete = read(folder / 'review.json')
        if stage['session_sha256'] is not None and complete is None:
            names.update(('packet.json', 'key.json', 'session.json'))
            session = {'packet': read(folder / 'packet.json'), 'key': read(folder / 'key.json'),
                       'session': read(folder / 'session.json'),
                       'key_sha256': stage['key_sha256'], 'session_sha256': stage['session_sha256']}
        if stage['source_assignments_sha256'] is not None:
            names.update(('assignments.json', 'source-documents'))
            src = {'assignments': read(folder / 'assignments.json'),
                   'assignments_sha256': stage['source_assignments_sha256'],
                   'documents_dir': ws.private_dir(folder / 'source-documents')}
        ws.exact_names(folder, names)
        result[mid] = {'stage': stage, 'session': session, 'review_input': complete, 'source_return': src}
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('template', 'inspect'):
        p = sub.add_parser(name)
        p.add_argument('--members', type=Path, required=True)
        p.add_argument('--suite', type=Path, required=True)
        p.add_argument('--suite-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'template':
            p.add_argument('--output', type=Path, required=True)
        else:
            p.add_argument('--staging', type=Path, required=True)
            p.add_argument('--stage-pins', type=Path, required=True)
            g = p.add_mutually_exclusive_group(required=True)
            g.add_argument('--output', type=Path)
            g.add_argument('--verify-report', type=Path)
    a = parser.parse_args(argv)
    try:
        frozen = ws.load_json(a.suite)
        roots, _, source_inputs = suite._load_members(frozen['specification'], a.members)
        options, reconcile = source._local_checkers() if source_inputs is not None else (None, None)
        protected = [a.members, a.suite]
        if a.command == 'template':
            suite.verify(roots, frozen, a.suite_sha256, source_inputs=source_inputs, options=options)
            result = {m['member_id']: stage_template(m) for m in frozen['members']}
            pin = ab.digest(result)
        else:
            protected.extend((a.staging, a.stage_pins))
            output.disjoint_outputs([a.staging], [a.members])
            pins = ws.load_json(a.stage_pins)
            evidence = _load_staging(a.staging, frozen, pins)
            result = inspect(roots, frozen, a.suite_sha256, evidence, pins,
                             source_inputs=source_inputs, options=options, reconcile=reconcile, confirmed=True)
            require(_load_staging(a.staging, frozen, pins) == evidence
                    and ws.same_json(ws.load_json(a.stage_pins), pins),
                    'Coordinator staging changed during inspection')
            pin = result['coordinator_readiness_sha256']
        if a.output:
            output.disjoint_outputs([a.output], protected)
            require(not a.output.exists() and not a.output.is_symlink(), 'Use a new exclusive report file')
            ws.private_dir(a.output.parent)
            collector.save(a.output, ws.json_bytes(result))
        else:
            output.disjoint_outputs([a.verify_report], protected)
            require(assembly._private_file(a.verify_report) == ws.json_bytes(result),
                    'Saved coordinator report differs from exact recomputation')
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Coordinator inspection refused; inspect exact stage, member and artifact digests.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
