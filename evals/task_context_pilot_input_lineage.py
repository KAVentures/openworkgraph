"""Read-only end-to-end verification of exact retained pilot input lineage.

The optional approved excerpt and request preparation path is connected to
the original enrolled workspaces and frozen matched suite. Existing attempts
are not read, mutated, or certified. Byte accounting is not semantic coverage,
provider token usage, proof of source truth, or deployment authority.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_context_evidence as evidence
from . import task_context_pilot_enrollment as enrollment
from . import task_context_pilot_gate as gate
from . import task_context_pilot_provider_suite as suite
from . import task_context_pilot_requests as requests
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

FORMAT = 'openworkgraph.task-context-input-lineage.v1'
PIN_FIELDS = ('context_sha256', 'request_sha256', 'enrollment_sha256', 'suite_sha256')
PATH_FIELDS = ('artifacts', 'contexts', 'instruction', 'requests', 'sources')
require = ab.require


def _paths(paths, roots):
    gate.exact(paths, PATH_FIELDS, 'input lineage paths')
    normalized = {k: Path(v) for k, v in paths.items()}
    for key, path in normalized.items():
        others = [v for k, v in normalized.items() if k != key]
        output.disjoint_outputs([path], [*others, *roots.values()])
    return normalized


def _pins(pins):
    gate.exact(pins, PIN_FIELDS, 'independent input lineage pins')
    require(all(ab.pin(v) for v in pins.values()), 'All four independent lineage digests required')


def _plans(enrollment_spec, evidence_spec, context_plan, request_plan, enrollment_plan, pins, paths):
    context_result = evidence.verify(
        enrollment_spec, evidence_spec, paths['artifacts'], context_plan,
        pins['context_sha256'], paths['contexts'], confirmed=True)
    request_result = requests.verify(
        enrollment_spec, paths['instruction'], paths['contexts'], request_plan,
        pins['request_sha256'], paths['requests'], confirmed=True)
    enrollment._check_plan(enrollment_plan, pins['enrollment_sha256'])
    current = enrollment.preflight(enrollment_spec, paths['sources'], paths['requests'], confirmed=True)
    require(ws.same_json(current, enrollment_plan),
            'Enrollment does not reproduce from verified exact requests and common source corpus')
    context_by_case = {r['case_id']: {a['arm']: a['context_sha256'] for a in r['arms']}
                       for r in context_plan['cases']}
    request_by_case = {r['case_id']: {a['arm']: a['sha256'] for a in r['contexts']}
                       for r in request_plan['cases']}
    require(ws.same_json(context_by_case, request_by_case),
            'Request context inventory differs from original selected excerpts')
    return context_result, request_result


def _verify_members(roots, frozen, enrollment_spec, enrollment_plan, request_plan, pins, paths,
                    source_inputs, options):
    suite.verify(roots, frozen, pins['suite_sha256'], source_inputs=source_inputs, options=options)
    require(frozen['matched_case_basis_sha256'] == enrollment_plan['matched_case_basis_sha256']
            and frozen['planned_provider_slots'] == enrollment_plan['planned_provider_slots']
            and frozen['replicates'] == enrollment_spec['replicates'],
            'Frozen suite differs from original common enrollment')
    specification = frozen['specification']
    require(all(ws.same_json(specification[k], enrollment_spec[k]) for k in
                ('evidence_scope', 'review_mode', 'minimum_effort_reduction_bps')),
            'Frozen suite scope or thresholds differ from approved enrollment')
    planned, rendered, members = enrollment_plan['members'], request_plan['members'], frozen['members']
    require([m['member_id'] for m in planned] == [m['member_id'] for m in rendered]
            == [m['member_id'] for m in members], 'Original member population or order differs')
    result = []
    for expected, request_member, member in zip(planned, rendered, members):
        mid = member['member_id']
        require(all(member[k] == expected[k] for k in ('workspace_sha256', 'plan_sha256',
                                                       'profile_sha256', 'criteria_sha256', 'strata_sha256'))
                and member['planned_slots'] == expected['planned_slots'],
                'Member workspace differs from original enrollment')
        manifest, artifacts, inputs = ws.open_workspace(roots[mid], member['workspace_sha256'])
        require(ab.digest(manifest['inputs']) == expected['input_inventory_sha256'],
                'Member input inventory differs from original enrollment')
        require(member['request_encoding'] == request_member['request_encoding']
                and member['settings_sha256'] == request_member['settings_sha256'],
                'Original rendered request settings differ from suite')
        by_case = {row['case_id']: row for row in request_member['requests']}
        require(set(by_case) == set(inputs), 'Original rendered request case population differs')
        by_arm = dict.fromkeys(ab.ARMS, 0)
        source_bytes = 0
        for cid, files in inputs.items():
            raw_source = batch._private_bytes(paths['sources'] / cid / 'source.bin', ws.MAX_SOURCE)
            require(files['source.bin'] == raw_source, 'Workspace source differs from original retained corpus')
            source_bytes += len(raw_source)
            expected_requests = by_case[cid]['requests']
            require([r['arm'] for r in expected_requests] == list(ab.ARMS),
                    'Original rendered request arm population differs')
            for row in expected_requests:
                arm = row['arm']
                name = arm + '.request'
                raw = batch._private_bytes(paths['requests'] / mid / cid / name, collector.MAX_REQUEST)
                require(files[name] == raw and collector.sha(raw) == row['sha256']
                        and len(raw) == row['bytes'], 'Workspace request differs from original rendered bytes')
                by_arm[arm] += len(raw)
        require(sum(by_arm.values()) == request_member['request_bytes'],
                'Original member request byte accounting differs')
        result.append({'member_id': mid, 'workspace_sha256': member['workspace_sha256'],
                       'input_inventory_sha256': expected['input_inventory_sha256'],
                       'planned_slots': member['planned_slots'],
                       'retained_source_bytes': source_bytes,
                       'prepared_request_bytes_by_arm': by_arm,
                       'prepared_request_bytes': sum(by_arm.values())})
    return result


def _count_template():
    return {'cases': 0, 'retained_artifacts': 0, 'unavailable_artifacts': 0,
            'retained_artifact_bytes': 0,
            'arms': {arm: {'included': 0, 'omitted': 0, 'unavailable': 0,
                           'selected_excerpt_bytes': 0, 'rendered_context_bytes': 0,
                           'by_declared_role': {role: dict.fromkeys(evidence.STATES, 0)
                                                for role in evidence.ROLES}}
                     for arm in ab.ARMS}}


def _account(enrollment_spec, context_plan):
    folds = {row['case_id']: row['fold'] for row in enrollment_spec['cases']}
    result = {fold: _count_template() for fold in ('development', 'holdout')}
    require(set(folds) == {row['case_id'] for row in context_plan['cases']},
            'Original context case population differs')
    for row in context_plan['cases']:
        group = result[folds[row['case_id']]]
        group['cases'] += 1
        for item in row['artifact_inventory']:
            if item['bytes'] is None:
                group['unavailable_artifacts'] += 1
            else:
                group['retained_artifacts'] += 1
                group['retained_artifact_bytes'] += item['bytes']
        for arm in row['arms']:
            current = group['arms'][arm['arm']]
            for status, count in arm['artifact_dispositions'].items():
                current[status] += count
            current['selected_excerpt_bytes'] += arm['selected_excerpt_bytes']
            current['rendered_context_bytes'] += arm['context_bytes']
            for decision in arm['decisions']:
                current['by_declared_role'][decision['declared_role']][decision['state']] += 1
    return result


def audit(roots, frozen, enrollment_spec, evidence_spec, context_plan, request_plan,
          enrollment_plan, pins, paths, *, source_inputs=None, options=None, confirmed=False):
    """Recompute every immutable stage against independently retained digests."""
    require(confirmed is True, 'Explicit private retained lineage inspection required')
    _pins(pins)
    paths = _paths(paths, roots)
    before = _plans(enrollment_spec, evidence_spec, context_plan, request_plan,
                    enrollment_plan, pins, paths)
    members = _verify_members(roots, frozen, enrollment_spec, enrollment_plan, request_plan,
                              pins, paths, source_inputs, options)
    counts = _account(enrollment_spec, context_plan)
    require(_plans(enrollment_spec, evidence_spec, context_plan, request_plan,
                   enrollment_plan, pins, paths) == before,
            'Original retained preparation chain changed during audit')
    require(_verify_members(roots, frozen, enrollment_spec, enrollment_plan, request_plan,
                            pins, paths, source_inputs, options) == members,
            'Original member inputs changed during audit')
    require(sum(m['prepared_request_bytes'] + m['retained_source_bytes'] for m in members)
            == enrollment_plan['replicated_input_bytes'], 'Original replicated input accounting differs')
    body = {
        'format': FORMAT, 'suite_sha256': pins['suite_sha256'],
        'enrollment_specification_sha256': ab.digest(enrollment_spec),
        'evidence_specification_sha256': ab.digest(evidence_spec),
        'context_plan_sha256': pins['context_sha256'], 'request_plan_sha256': pins['request_sha256'],
        'enrollment_sha256': pins['enrollment_sha256'],
        'context_export_sha256': before[0]['context_export_sha256'],
        'request_export_sha256': before[1]['request_export_sha256'],
        'matched_case_basis_sha256': frozen['matched_case_basis_sha256'],
        'evidence_scope': frozen['specification']['evidence_scope'],
        'review_mode': frozen['specification']['review_mode'],
        'unique_case_count': enrollment_plan['common_case_count'],
        'unique_holdout_cases': enrollment_plan['unique_holdout_cases'],
        'planned_provider_slots': frozen['planned_provider_slots'],
        'unique_case_context_accounting_by_fold': counts, 'members': members,
        'replicated_workspace_input_bytes': enrollment_plan['replicated_input_bytes'],
        'exact_retained_input_lineage_verified': True,
        'declared_baseline_ranges_matched': True,
        'actual_capture_provenance_verified': False, 'semantic_coverage_verified': False,
        'provider_token_usage_measured': False, 'provider_transmission_verified': False,
        'attempt_inventory_verified': False, 'source_state_verified': False,
        'consent_verified': False, 'business_outcomes_verified': False,
        'execution_authorized': False,
        'interpretation': 'Byte and disposition accounting over unique declared cases; '
                          'provider request bytes are separate, not token usage or cost. '
                          'Exact local lineage is not source truth, semantic coverage, '
                          'actual provider transmission or deployment permission.',
    }
    result = {**body, 'input_lineage_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def _json(path):
    return collector.decode(batch._private_bytes(path, ws.MAX_JSON))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('members', 'suite', 'enrollment-spec', 'evidence-spec',
                  'context-plan', 'request-plan', 'enrollment-plan', 'pins', *PATH_FIELDS):
        parser.add_argument('--' + field, type=Path, required=True)
    parser.add_argument('--review-ready', action='store_true',
                        help='Use the existing complete review-ready member layout; do not score attempts')
    parser.add_argument('--confirm-local', action='store_true', required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--output', type=Path)
    group.add_argument('--verify-report', type=Path)
    a = parser.parse_args(argv)
    try:
        frozen = _json(a.suite)
        roots, _, loaded_source = suite._load_members(frozen['specification'], a.members,
                                                     reviewing=a.review_ready)
        source_inputs = None if loaded_source is None else {
            mid: {k: row[k] for k in ('source_plan', 'joint_criteria')}
            for mid, row in loaded_source.items()}
        options, _ = source._local_checkers() if source_inputs is not None else (None, None)
        paths = {field: getattr(a, field) for field in PATH_FIELDS}
        fields = ('enrollment_spec', 'evidence_spec', 'context_plan', 'request_plan', 'enrollment_plan', 'pins')
        values = [_json(getattr(a, field)) for field in fields]
        protected = [a.members, a.suite, *paths.values(), *(getattr(a, field) for field in fields)]
        target = a.output or a.verify_report
        output.disjoint_outputs([target], protected)
        result = audit(roots, frozen, *values, paths, source_inputs=source_inputs,
                       options=options, confirmed=True)
        require([_json(getattr(a, field)) for field in fields] == values
                and ws.same_json(_json(a.suite), frozen), 'Input lineage declarations changed during audit')
        raw = ws.json_bytes(result)
        if a.output:
            ws.private_dir(target.parent)
            require(not target.exists() and not target.is_symlink(), 'Use a new exclusive report')
            collector.save(target, raw)
        else:
            require(batch._private_bytes(target, ws.MAX_JSON) == raw,
                    'Saved input lineage report differs from exact recomputation')
        print(result['input_lineage_sha256'])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Input lineage refused; inspect exact retained preparation stages and independent digests.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
