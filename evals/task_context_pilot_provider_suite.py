"""Matched multi-provider pilot review over independently pinned workspaces.

Compare OWG versus control within each declared provider on the same finite
case population. Do not pool repeated cases, infer provider superiority,
invoke providers, or authorize deployment.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_effort as effort
from . import task_context_pilot_gate as gate
from . import task_context_pilot_joint_evidence as joint
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output
from . import task_context_pilot_replay as replay

SPEC = 'openworkgraph.task-context-provider-suite-spec.v1'
PLAN = 'openworkgraph.task-context-provider-suite-plan.v1'
FORMAT = 'openworkgraph.task-context-provider-suite-review.v1'
SCOPES = ('output_only', 'joint_required')
MEMBER = ('member_id', 'workspace_sha256', 'source_plan_sha256', 'joint_criteria_sha256')
MAX_MEMBERS = 8
MAX_SLOTS = 12000
require = ab.require


def _match_basis(artifacts):
    plan = artifacts['plan']
    return {
        'cases': [{k: c[k] for k in ('case_id', 'fold', 'source_state_sha256', 'task_sha256')}
                  for c in plan['cases']],
        'materials_sha256': ab.digest(artifacts['materials']),
        'replicates': plan['replicates'],
        'thresholds': artifacts['criteria']['thresholds'],
        'strata_specification': artifacts['strata']['specification'] if 'strata' in artifacts else None,
    }


def _source_basis(plan, criteria, source_plan):
    slots = {s['slot_id']: s for s in plan['slots']}
    targets = source_plan['specification']['targets']
    return {
        'scope': source_plan['specification']['case_scope'],
        'operations': [{'case_id': slots[t['slot_id']]['case_id'],
                        'arm': slots[t['slot_id']]['arm'],
                        'replicate': slots[t['slot_id']]['replicate'],
                        'operation': t['expected_operation']} for t in targets],
        'thresholds': criteria['thresholds'],
    }


def _member_roots(roots, ids):
    require(isinstance(roots, dict) and set(roots) == set(ids),
            'Provide exactly the declared workspace roots')
    paths = {mid: ws.private_dir(roots[mid]).resolve() for mid in ids}
    for i, a in enumerate(paths.values()):
        for b in list(paths.values())[i+1:]:
            require(a != b and a not in b.parents and b not in a.parents,
                    'Provider workspace roots must be distinct and nonnested')
    return paths


def freeze(roots, specification, *, source_inputs=None, options=None, confirmed=False):
    require(confirmed is True, 'Explicit matched provider suite approval required')
    gate.exact(specification, ('format', 'members', 'review_mode', 'evidence_scope',
                               'minimum_effort_reduction_bps'), 'provider suite specification')
    scope, mode = specification['evidence_scope'], specification['review_mode']
    require(specification['format'] == SPEC and mode in output.MODES and scope in SCOPES,
            'Invalid provider suite mode or evidence scope')
    reduction = specification['minimum_effort_reduction_bps']
    require(reduction is None or gate.integer(reduction, 0, 10000), 'Invalid effort threshold')
    members = specification['members']
    require(isinstance(members, list) and 2 <= len(members) <= MAX_MEMBERS,
            'Declare two to eight matched providers')
    ids, pins = set(), set()
    for row in members:
        gate.exact(row, MEMBER, 'provider suite member')
        mid, pin = row['member_id'], row['workspace_sha256']
        require(ws.safe_case_id(mid) and mid.casefold() not in ids and ab.pin(pin) and pin not in pins,
                'Duplicate or invalid member ID or workspace digest')
        ids.add(mid.casefold())
        pins.add(pin)
        require((ab.pin(row['source_plan_sha256']) and ab.pin(row['joint_criteria_sha256']))
                if scope == 'joint_required' else
                (row['source_plan_sha256'] is None and row['joint_criteria_sha256'] is None),
                'Joint scope must pin every source plan and joint criterion; output-only pins must be null')
    ids = [r['member_id'] for r in members]
    roots = _member_roots(roots, ids)
    if scope == 'joint_required':
        require(callable(options) and isinstance(source_inputs, dict) and set(source_inputs) == set(ids),
                'Every joint member requires the exact source plan, criteria and local options checker')
    else:
        require(source_inputs is None, 'Output-only suite cannot silently accept joint evidence inputs')
    basis = source_basis = None
    profiles, resources, entries = set(), set(), []
    slot_count = 0
    for row in members:
        mid, pin = row['member_id'], row['workspace_sha256']
        manifest, artifacts, _ = ws.open_workspace(roots[mid], pin)
        plan, profile = artifacts['plan'], artifacts['profile']['profile']
        current = _match_basis(artifacts)
        if basis is None:
            basis = current
        require(ws.same_json(current, basis), 'Matched case, source state, rubric, replicates or thresholds differ')
        provider = profile['provider']
        require(provider.casefold() not in profiles, 'Suite requires distinct declared provider labels')
        profiles.add(provider.casefold())
        slot_count += len(plan['slots'])
        require(slot_count <= MAX_SLOTS, 'Provider suite attempt budget exceeded')
        if scope == 'joint_required':
            data = source_inputs[mid]
            gate.exact(data, ('source_plan', 'joint_criteria'), 'member source inputs')
            sp, jc = data['source_plan'], data['joint_criteria']
            joint.verify_criteria(roots[mid], pin, sp, row['source_plan_sha256'], jc,
                                  row['joint_criteria_sha256'], options=options)
            current_source = _source_basis(plan, jc, sp)
            if source_basis is None:
                source_basis = current_source
            require(ws.same_json(current_source, source_basis),
                    'Joint source scope, operations or thresholds differ across providers')
            for target in sp['specification']['targets']:
                ref = target['resource_ref']
                require(ref not in resources, 'Source target reused across providers')
                resources.add(ref)
        entries.append({
            **row, 'provider': provider, 'model_id': plan['settings']['model_id'],
            'settings_sha256': plan['settings']['settings_sha256'],
            'plan_sha256': manifest['plan_sha256'], 'profile_sha256': manifest['profile_sha256'],
            'criteria_sha256': manifest['criteria_sha256'], 'strata_sha256': manifest['strata_sha256'],
            'request_encoding': manifest['request_encoding'],
            'capture_profile': dict(profile),
            'planned_slots': len(plan['slots']),
        })
    body = {
        'format': PLAN, 'specification': specification, 'members': entries,
        'matched_case_basis_sha256': ab.digest(basis),
        'matched_source_basis_sha256': None if source_basis is None else ab.digest(source_basis),
        'holdout_case_ids': [r['case_id'] for r in basis['cases'] if r['fold'] == 'holdout'],
        'primary_arm': basis['thresholds']['primary_arm'], 'currency': basis['thresholds']['currency'],
        'replicates': basis['replicates'], 'planned_provider_slots': slot_count,
        'prospective_registration_verified': False, 'semantic_arm_comparability_verified': False,
        'provider_identity_verified': False, 'business_outcomes_verified': False,
        'execution_authorized': False,
    }
    result = {**body, 'suite_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def verify(roots, frozen, pin, *, source_inputs=None, options=None):
    require(isinstance(frozen, dict) and ab.pin(pin) and frozen.get('suite_sha256') == pin
            and ab.digest({k: v for k, v in frozen.items() if k != 'suite_sha256'}) == pin,
            'Frozen suite or independent digest changed')
    expected = freeze(roots, frozen['specification'], source_inputs=source_inputs,
                      options=options, confirmed=True)
    require(ws.same_json(expected, frozen), 'Provider suite no longer reproduces')
    return expected


def _review_args(data, mode):
    common = ('packet', 'key', 'key_sha256', 'session', 'session_sha256', 'costs', 'costs_sha256',
              'effort', 'effort_sha256')
    extra = ('reviews',) if mode == 'single' else (
        'first', 'second', 'dispute_packet', 'checkpoint', 'checkpoint_sha256', 'decisions')
    gate.exact(data, (*common, *extra), 'provider review inputs')
    head = tuple(data[k] for k in common[:5])
    tail = (data['costs'], data['costs_sha256'])
    return (*head, *(data[k] for k in extra), *tail)


def _member_review(root, member, data, frozen, *, source_data=None, options=None, reconcile=None):
    mode, scope = frozen['specification']['review_mode'], frozen['specification']['evidence_scope']
    pin = member['workspace_sha256']
    args = _review_args(data, mode)
    result = (output.review_single if mode == 'single' else output.review_dual)(root, pin, *args)
    economics = joint._economics(result)
    require(economics['provider_label'] == member['provider']
            and economics['model_id'] == member['model_id']
            and economics['currency'] == frozen['currency'],
            'Cost provider, model or currency differs from suite declaration')
    plan = ws.open_workspace(root, pin)[1]['plan']
    decision = gate.case_rows(plan, economics)
    evidence = None
    if scope == 'joint_required':
        require(callable(reconcile), 'Joint suite requires the existing retained source checker')
        gate.exact(source_data, ('source_plan', 'joint_criteria', 'assignments',
                                 'assignments_sha256', 'documents_dir'), 'member joint review inputs')
        evidence = (joint.review_single if mode == 'single' else joint.review_dual)(
            root, pin, source_data['source_plan'], member['source_plan_sha256'],
            source_data['joint_criteria'], member['joint_criteria_sha256'],
            source_data['assignments'], source_data['assignments_sha256'], source_data['documents_dir'],
            *args, options=options, reconcile=reconcile, confirmed=True)
        require(evidence['workspace_review_sha256'] == result['workspace_review_sha256'],
                'Output review changed during joint recomputation')
    else:
        require(source_data is None, 'Unexpected joint review inputs')
    effort_report = effort.evaluate(plan, pin, data['effort'], data['effort_sha256'])
    threshold = frozen['specification']['minimum_effort_reduction_bps']
    effort_gate = None if threshold is None else effort.criterion(effort_report, frozen['primary_arm'], threshold)
    original = result['decision'] if evidence is None else evidence['decision']
    combined = ('criteria_not_met' if original == 'criteria_not_met' or effort_gate == 'not_met'
                else 'additional_evidence_required' if original == 'additional_evidence_required'
                or effort_gate == 'unresolved' else 'declared_criteria_met_review_required')
    holdout = economics['by_fold']['holdout']['arms']
    summary = {
        'member_id': member['member_id'], 'provider': member['provider'], 'model_id': member['model_id'],
        'workspace_review_sha256': result['workspace_review_sha256'],
        'joint_review_sha256': evidence['joint_review_sha256'] if evidence else None,
        'joint_evidence_summary': None if evidence is None else {
            'source_case_count': evidence['source_case_count'],
            'arms': evidence['arms'], 'joint_evidence_gates': evidence['joint_evidence_gates'],
            'document_coverage_gates': evidence['document_coverage_gates'],
            'paired_candidate_minus_control': evidence['paired_candidate_minus_control'],
        },
        'retained_inventory_sha256': result['retained_inventory_sha256'],
        'economics_report_sha256': economics['report_sha256'],
        'original_decision': original, 'output_only_decision': result['decision'],
        'effort_gate': effort_gate, 'decision': combined,
        'effort': effort_report,
        'holdout_cost_per_qualified_success_minor': {
            arm: holdout[arm]['cost_per_qualified_success_minor'] for arm in ab.ARMS},
        'holdout_case_metrics': decision,
    }
    return summary


def _cross_provider(cases, members, primary):
    """Report worst/best within-provider contrast bounds, not pooled cases."""
    result = {}
    for metric in ('stable_success', 'any_wrong'):
        pairs = []
        for m in members:
            bounds, counts = gate.paired_bounds(m['holdout_case_metrics'], metric, primary)
            pairs.append({'member_id': m['member_id'], **gate.describe(bounds),
                          'case_comparisons': counts})
        lo = min(gate.parse(p['lower']) for p in pairs)
        hi = max(gate.parse(p['upper']) for p in pairs)
        result[metric] = {'range_across_provider_bounds': gate.describe((lo, hi)),
                          'within_provider_contrasts': pairs}
    # Each unique case appears once in this consistency inventory even
    # when evaluated using multiple different provider workspaces.
    matrix = []
    indexes = [{r['case_id']: r for r in m['holdout_case_metrics']} for m in members]
    for cid in cases:
        row = {'case_id': cid, 'arms': {}}
        for arm in ab.ARMS:
            row['arms'][arm] = {
                'all_providers_stable_success': gate.all_true([idx[cid]['arms'][arm]['stable_success']
                                                              for idx in indexes]),
                'any_provider_consequential_wrong_action': gate.any_true([idx[cid]['arms'][arm]['any_wrong']
                                                                         for idx in indexes]),
            }
        matrix.append(row)
    result['metric_scope'] = 'submitted_output_quality_and_consequential_wrong_action_only'
    result['unique_case_consistency'] = matrix
    return result


@replay.unchanged_sources
def review(roots, frozen, pin, inputs, *, source_data=None, options=None, reconcile=None, confirmed=False):
    require(confirmed is True, 'Explicit local provider suite review required')
    ids = [m['member_id'] for m in frozen['members']]
    require(isinstance(inputs, dict) and set(inputs) == set(ids),
            'Every preregistered provider must be reviewed; no omission')
    source_inputs = None
    if frozen['specification']['evidence_scope'] == 'joint_required':
        require(isinstance(source_data, dict) and set(source_data) == set(ids),
                'Every joint provider requires retained source evidence')
        source_inputs = {mid: {k: source_data[mid][k] for k in ('source_plan', 'joint_criteria')}
                         for mid in ids}
    else:
        require(source_data is None, 'Output-only suite does not review joint source evidence')
    verify(roots, frozen, pin, source_inputs=source_inputs, options=options)
    before = {m['member_id']: ws.status(roots[m['member_id']], m['workspace_sha256']) for m in frozen['members']}
    results = [_member_review(roots[m['member_id']], m, inputs[m['member_id']], frozen,
                              source_data=None if source_data is None else source_data[m['member_id']],
                              options=options, reconcile=reconcile) for m in frozen['members']]
    for m, result in zip(frozen['members'], results):
        mid = m['member_id']
        require(ws.status(roots[mid], m['workspace_sha256']) == before[mid]
                and result['retained_inventory_sha256'] == before[mid]['external_inventory_sha256'],
                'Provider attempt inventory changed during suite review')
        require([r['case_id'] for r in result['holdout_case_metrics']] == frozen['holdout_case_ids'],
                'Provider holdout population changed')
    verify(roots, frozen, pin, source_inputs=source_inputs, options=options)
    dispositions = [r['decision'] for r in results]
    decision = ('criteria_not_met' if 'criteria_not_met' in dispositions else
                'additional_evidence_required' if 'additional_evidence_required' in dispositions
                else 'declared_criteria_met_review_required')
    body = {
        'format': FORMAT, 'suite_sha256': pin, 'evidence_scope': frozen['specification']['evidence_scope'],
        'primary_arm': frozen['primary_arm'], 'currency': frozen['currency'],
        'unique_holdout_cases': len(frozen['holdout_case_ids']),
        'provider_count': len(results), 'planned_provider_slots': frozen['planned_provider_slots'],
        'members': results, 'cross_provider_consistency': _cross_provider(
            frozen['holdout_case_ids'], results, frozen['primary_arm']),
        'decision': decision, 'provider_ranked': False,
        'independent_case_population_pooled': False, 'provider_identity_verified': False,
        'semantic_arm_comparability_verified': False, 'population_inference_performed': False,
        'business_outcomes_verified': False, 'cash_savings_inferred': False,
        'execution_authorized': False,
        'interpretation': 'All declared providers must meet the chosen finite-cohort gates. '
                          'Cross-provider consistency is not provider ranking, independent sample '
                          'pooling or proof of generalization, causal ROI or deployment readiness.',
    }
    report = {**body, 'suite_review_sha256': ab.digest(body)}
    ws.json_bytes(report)
    return report


def _load_members(spec, directory, *, reviewing=False):
    root = ws.private_dir(directory)
    ids = [m['member_id'] for m in spec['members']]
    require(all(ws.safe_case_id(mid) for mid in ids), 'Invalid member directory name')
    ws.exact_names(root, ids)
    roots, inputs, sources = {}, {}, {}
    for mid in ids:
        folder = ws.private_dir(root / mid)
        roots[mid] = ws.private_dir(folder / 'workspace')
        expected = {'workspace'}
        if reviewing:
            expected.add('review.json')
            inputs[mid] = ws.load_json(folder / 'review.json')
        if spec['evidence_scope'] == 'joint_required':
            expected.update(('source-plan.json', 'joint-criteria.json'))
            sources[mid] = {'source_plan': ws.load_json(folder / 'source-plan.json'),
                            'joint_criteria': ws.load_json(folder / 'joint-criteria.json')}
            if reviewing:
                expected.update(('assignments.json', 'assignments-pin.json', 'source-documents'))
                sources[mid].update(assignments=ws.load_json(folder / 'assignments.json'),
                                    assignments_sha256=ws.load_json(folder / 'assignments-pin.json'),
                                    documents_dir=ws.private_dir(folder / 'source-documents'))
        ws.exact_names(folder, expected)
    return roots, inputs, sources if spec['evidence_scope'] == 'joint_required' else None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('freeze', 'review'):
        p = sub.add_parser(name)
        p.add_argument('--members', type=Path, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        if name == 'freeze':
            p.add_argument('--specification', type=Path, required=True)
            p.add_argument('--output', type=Path, required=True)
        else:
            p.add_argument('--suite', type=Path, required=True)
            p.add_argument('--suite-sha256', required=True)
            group = p.add_mutually_exclusive_group(required=True)
            group.add_argument('--output', type=Path)
            group.add_argument('--verify-report', type=Path)
    a = parser.parse_args(argv)
    try:
        frozen = None if a.command == 'freeze' else ws.load_json(a.suite)
        spec = ws.load_json(a.specification) if frozen is None else frozen['specification']
        roots, inputs, sources = _load_members(spec, a.members, reviewing=frozen is not None)
        options, reconcile = source._local_checkers() if sources is not None else (None, None)
        if frozen is None:
            result = freeze(roots, spec, source_inputs=sources, options=options, confirmed=True)
            pin = result['suite_sha256']
        else:
            result = review(roots, frozen, a.suite_sha256, inputs, source_data=sources,
                            options=options, reconcile=reconcile, confirmed=True)
            pin = result['suite_review_sha256']
        if a.output:
            output.disjoint_outputs([a.output], [a.members])
            require(not a.output.exists() and not a.output.is_symlink() and a.output.parent.is_dir(),
                    'Use new private output outside member custody')
            collector.save(a.output, ws.json_bytes(result))
        else:
            require(collector.load(a.verify_report, ws.MAX_JSON) == ws.json_bytes(result),
                    'Saved suite report differs from exact recomputation')
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Provider suite refused; inspect matched case basis, private artifacts and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
