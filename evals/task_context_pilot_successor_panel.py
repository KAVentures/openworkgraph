"""Conservative exact reuse screening for a fresh successor pilot panel.

Both complete local input lineages are recomputed. The successor holdout is
checked against every previous case and its own other cases. Explicitly
approved shared baseline artifacts are permitted; this is not semantic
deduplication, sampling independence, or a fresh holdout attestation.
"""
import argparse
from collections import defaultdict
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_gate as gate
from . import task_context_pilot_input_lineage as lineage
from . import task_context_pilot_provider_suite as suite
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

SPEC = 'openworkgraph.task-context-successor-panel-spec.v1'
PLAN = 'openworkgraph.task-context-successor-panel-plan.v1'
FORMAT = 'openworkgraph.task-context-successor-panel-review.v1'
CHAIN_FIELDS = ('roots', 'frozen', 'enrollment_spec', 'evidence_spec', 'context_plan',
                'request_plan', 'enrollment_plan', 'pins', 'paths')
CONFIG_FIELDS = ('member_id', 'provider', 'model_id', 'settings_sha256',
                 'capture_profile', 'request_encoding')
COLLISIONS = ('prior_case_id', 'prior_source_state', 'prior_request',
              'prior_nonbaseline_artifact', 'unapproved_shared_baseline',
              'successor_source_state', 'successor_request',
              'successor_nonbaseline_artifact', 'successor_unapproved_shared_baseline',
              'prior_source_target')
MAX_SHARED = 2000
MAX_COLLISIONS = 48000
require = ab.require


def specification(previous, successor, shared_baseline_sha256=()):
    """Explicit allowlist of exact shared native baseline content, not permission."""
    return {'format': SPEC, 'previous_suite_sha256': previous['frozen']['suite_sha256'],
            'successor_suite_sha256': successor['frozen']['suite_sha256'],
            'allowed_shared_baseline_sha256': list(shared_baseline_sha256)}


def _chain(chain, source_inputs, options):
    gate.exact(chain, CHAIN_FIELDS, 'original retained panel chain')
    return lineage.audit(*(chain[k] for k in CHAIN_FIELDS),
                         source_inputs=source_inputs, options=options, confirmed=True)


def _paths(chain):
    result = list(chain['roots'].values()) + list(chain['paths'].values())
    # Freeze data contain original source registrations, not source documents.
    # Source-document custody is checked again by the original suite review.
    return result


def _roster(frozen):
    return [{k: row[k] for k in CONFIG_FIELDS} for row in frozen['members']]


def _strata_policy(spec):
    value = spec['strata']
    return None if value is None else {k: v for k, v in value.items() if k != 'assignments'}


def _joint_policy(data):
    if data is None:
        return None
    return {mid: row['joint_criteria']['thresholds'] for mid, row in data.items()}


def _matching(previous, successor, previous_sources, successor_sources):
    a, b = previous['frozen'], successor['frozen']
    require(a['suite_sha256'] != b['suite_sha256'], 'Successor must be a distinct frozen suite')
    for key in ('primary_arm', 'currency', 'replicates'):
        require(ws.same_json(a[key], b[key]), 'Successor changed original ' + key)
    for key in ('review_mode', 'evidence_scope', 'minimum_effort_reduction_bps'):
        require(ws.same_json(a['specification'][key], b['specification'][key]),
                'Successor changed original ' + key)
    require(ws.same_json(_roster(a), _roster(b)), 'Successor provider configuration changed')
    ap, bp = previous['enrollment_spec'], successor['enrollment_spec']
    require(ws.same_json(ap['criteria'], bp['criteria']), 'Successor output criteria changed')
    require(ws.same_json(_strata_policy(ap), _strata_policy(bp)), 'Successor stratum policy changed')
    require(ws.same_json(_joint_policy(previous_sources), _joint_policy(successor_sources)),
            'Successor joint source criteria changed')
    require(len(b['holdout_case_ids']) >= len(a['holdout_case_ids']),
            'Successor holdout cannot shrink relative to the prior panel')
    return {
        'configuration_sha256': ab.digest(_roster(a)),
        'output_criteria_sha256': ab.digest(ap['criteria']),
        'stratum_policy_sha256': ab.digest(_strata_policy(ap)),
        'joint_criteria_policy_sha256': ab.digest(_joint_policy(previous_sources)),
        'minimum_effort_reduction_bps': a['specification']['minimum_effort_reduction_bps'],
    }


def _inventory(chain):
    """Use original verified workspace manifests and exact context plan inventory."""
    frozen = chain['frozen']
    cases = {r['case_id']: {'fold': r['fold'], 'source': None, 'requests': set(),
                           'artifacts': {}} for r in chain['enrollment_spec']['cases']}
    for member in frozen['members']:
        manifest, _, _ = ws.open_workspace(chain['roots'][member['member_id']],
                                            member['workspace_sha256'])
        for row in manifest['inputs']:
            current = cases[row['case_id']]
            files = {f['name']: f['sha256'] for f in row['files']}
            if current['source'] is None:
                current['source'] = files['source.bin']
            require(current['source'] == files['source.bin'], 'Original common source inventory changed')
            current['requests'].update(files[a + '.request'] for a in ab.ARMS)
    for row in chain['context_plan']['cases']:
        current = cases[row['case_id']]
        for artifact in row['artifact_inventory']:
            pin = artifact['content_sha256']
            if pin is not None:
                current['artifacts'][pin] = artifact['declared_role']
    require(all(ab.pin(r['source']) and r['requests'] for r in cases.values()),
            'Original case inventory incomplete')
    return cases


def _index(cases):
    sources, requests, artifacts = defaultdict(set), defaultdict(set), defaultdict(dict)
    for cid, row in cases.items():
        sources[row['source']].add(cid)
        for pin in row['requests']:
            requests[pin].add(cid)
        for pin, role in row['artifacts'].items():
            artifacts[pin][cid] = role
    return sources, requests, artifacts


def _target_refs(sources):
    if sources is None:
        return set()
    return {target['resource_ref'] for row in sources.values()
            for target in row['source_plan']['specification']['targets']}


def _screen(previous, successor, allowed, previous_sources, successor_sources):
    a, b = _inventory(previous), _inventory(successor)
    old_ids = {cid.casefold(): cid for cid in a}
    old_source, old_request, old_artifact = _index(a)
    new_source, new_request, new_artifact = _index(b)
    rows, counts, used = [], dict.fromkeys(COLLISIONS, 0), set()

    def add(cid, kind, pin, matches):
        require(kind in COLLISIONS and len(rows) < MAX_COLLISIONS, 'Exact overlap budget exceeded')
        rows.append({'successor_case_id': cid, 'kind': kind, 'sha256': pin,
                     'matching_case_ids': sorted(matches)})
        counts[kind] += 1

    def shared(cid, pin, matches, prefix, role):
        roles = set(matches.values()) | {role}
        if roles != {'common_baseline'}:
            add(cid, prefix + 'nonbaseline_artifact', pin, matches)
        elif pin not in allowed:
            add(cid, 'unapproved_shared_baseline' if prefix == 'prior_' else
                'successor_unapproved_shared_baseline', pin, matches)
        else:
            used.add(pin)

    for cid, row in b.items():
        if row['fold'] != 'holdout':
            continue
        if cid.casefold() in old_ids:
            add(cid, 'prior_case_id', None, [old_ids[cid.casefold()]])
        pin = row['source']
        if pin in old_source:
            add(cid, 'prior_source_state', pin, old_source[pin])
        other = new_source[pin] - {cid}
        if other:
            add(cid, 'successor_source_state', pin, other)
        for pin in sorted(row['requests']):
            if pin in old_request:
                add(cid, 'prior_request', pin, old_request[pin])
            other = new_request[pin] - {cid}
            if other:
                add(cid, 'successor_request', pin, other)
        for pin, role in sorted(row['artifacts'].items()):
            # Exact source-state bytes must not be reclassified as baseline.
            if pin in old_source:
                add(cid, 'prior_source_state', pin, old_source[pin])
            other = new_source[pin] - {cid}
            if other:
                add(cid, 'successor_source_state', pin, other)
            if pin in old_artifact:
                shared(cid, pin, old_artifact[pin], 'prior_', role)
            others = {k: v for k, v in new_artifact[pin].items() if k != cid}
            if others:
                shared(cid, pin, others, 'successor_', role)
        # A previous retained artifact must not become a fresh source-state
        # input merely by changing its filename or declared role.
        if row['source'] in old_artifact:
            add(cid, 'prior_source_state', row['source'], old_artifact[row['source']])
        others = {k: v for k, v in new_artifact[row['source']].items() if k != cid}
        if others:
            add(cid, 'successor_source_state', row['source'], others)
    for ref in sorted(_target_refs(previous_sources) & _target_refs(successor_sources)):
        # Resource refs can be sensitive; report only their canonical digest.
        add(None, 'prior_source_target', ab.digest(ref), [])
    require(used == set(allowed), 'Shared baseline allowlist contains unused exact digests')
    return rows, counts, sorted(used)


def _derive(previous, successor, spec, spec_pin, previous_sources, successor_sources,
            previous_options, successor_options):
    gate.exact(spec, ('format', 'previous_suite_sha256', 'successor_suite_sha256',
                     'allowed_shared_baseline_sha256'), 'successor panel specification')
    require(ab.pin(spec_pin) and ab.digest(spec) == spec_pin and spec['format'] == SPEC,
            'Successor specification or independent digest changed')
    allowed = spec['allowed_shared_baseline_sha256']
    require(isinstance(allowed, list) and len(allowed) <= MAX_SHARED
            and all(ab.pin(p) for p in allowed) and allowed == sorted(set(allowed)),
            'Shared baseline digests must be sorted, unique and bounded')
    require(spec['previous_suite_sha256'] == previous['frozen']['suite_sha256']
            and spec['successor_suite_sha256'] == successor['frozen']['suite_sha256'],
            'Original or successor suite differs from declared policy')
    output.disjoint_outputs(_paths(previous), _paths(successor))
    old = _chain(previous, previous_sources, previous_options)
    new = _chain(successor, successor_sources, successor_options)
    policy = _matching(previous, successor, previous_sources, successor_sources)
    rows, counts, used = _screen(previous, successor, allowed, previous_sources, successor_sources)
    body = {
        'format': PLAN, 'specification_sha256': spec_pin,
        'previous_suite_sha256': spec['previous_suite_sha256'],
        'successor_suite_sha256': spec['successor_suite_sha256'],
        'previous_lineage_sha256': old['input_lineage_sha256'],
        'successor_lineage_sha256': new['input_lineage_sha256'],
        'matched_evaluation_policy': policy, 'primary_arm': successor['frozen']['primary_arm'],
        'previous_unique_cases': old['unique_case_count'],
        'previous_holdout_cases': old['unique_holdout_cases'],
        'successor_holdout_cases': new['unique_holdout_cases'],
        'exact_collision_count': len(rows), 'exact_collision_counts': counts,
        'collisions': rows, 'allowed_shared_baseline_sha256': used,
        'decision': 'exact_reuse_detected' if rows else 'exact_screen_clear_independent_review_required',
        'semantic_independence_verified': False, 'sampling_independence_verified': False,
        'reviewer_blinding_verified': False, 'prospective_registration_verified': False,
        'fresh_holdout_attested': False, 'execution_authorized': False,
        'interpretation': 'Conservative exact local digest screening only. It cannot detect paraphrases, '
                          'related business records, shared employees, unretained data, prior access, '
                          'or semantic leakage. Shared baseline eligibility is declared, not authorized. '
                          'No causal comparison between different panels is established.',
    }
    result = {**body, 'successor_panel_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def _statuses(chain):
    return {m['member_id']: ws.status(chain['roots'][m['member_id']], m['workspace_sha256'])
            for m in chain['frozen']['members']}


def freeze(previous, successor, spec, spec_pin, *, previous_sources=None, successor_sources=None,
           previous_options=None, successor_options=None, confirmed=False):
    require(confirmed is True, 'Explicit private prospective successor inspection required')
    before = _statuses(successor)
    require(all(v['dispositions']['missing'] == v['planned_attempt_count'] for v in before.values()),
            'Freeze successor panel before collecting any attempts')
    args = (previous, successor, spec, spec_pin, previous_sources, successor_sources,
            previous_options, successor_options)
    result = _derive(*args)
    require(_derive(*args) == result and _statuses(successor) == before,
            'Original panel or successor inputs changed during screening')
    return result


def verify(previous, successor, spec, spec_pin, plan, plan_pin, *, previous_sources=None,
           successor_sources=None, previous_options=None, successor_options=None):
    require(isinstance(plan, dict) and ab.pin(plan_pin) and plan.get('successor_panel_sha256') == plan_pin
            and ab.digest({k: v for k, v in plan.items() if k != 'successor_panel_sha256'}) == plan_pin,
            'Successor plan or independent digest changed')
    expected = _derive(previous, successor, spec, spec_pin, previous_sources, successor_sources,
                       previous_options, successor_options)
    require(ws.same_json(plan, expected), 'Successor exact reuse screen no longer reproduces')
    return expected


def review(previous, successor, spec, spec_pin, plan, plan_pin, inputs, suite_review_pin, *,
           previous_sources=None, successor_data=None, previous_options=None,
           successor_options=None, reconcile=None, confirmed=False):
    require(confirmed is True and ab.pin(suite_review_pin), 'Explicit successor review and result pin required')
    successor_sources = None if successor_data is None else {
        mid: {k: row[k] for k in ('source_plan', 'joint_criteria')} for mid, row in successor_data.items()}
    kwargs = dict(previous_sources=previous_sources, successor_sources=successor_sources,
                  previous_options=previous_options, successor_options=successor_options)
    verify(previous, successor, spec, spec_pin, plan, plan_pin, **kwargs)
    before = _statuses(successor)
    original = suite.review(successor['roots'], successor['frozen'], plan['successor_suite_sha256'],
                            inputs, source_data=successor_data, options=successor_options,
                            reconcile=reconcile, confirmed=True)
    require(original['suite_review_sha256'] == suite_review_pin,
            'Original successor suite result differs from independently retained digest')
    verify(previous, successor, spec, spec_pin, plan, plan_pin, **kwargs)
    require(_statuses(successor) == before, 'Successor attempt inventory changed during review')
    decision = ('criteria_not_met' if plan['exact_collision_count'] or original['decision'] == 'criteria_not_met'
                else 'additional_evidence_required' if original['decision'] == 'additional_evidence_required'
                else 'declared_criteria_met_review_required')
    body = {
        'format': FORMAT, 'successor_panel_sha256': plan_pin,
        'previous_suite_sha256': plan['previous_suite_sha256'],
        'successor_suite_sha256': plan['successor_suite_sha256'],
        'original_successor_suite_review_sha256': suite_review_pin,
        'original_successor_suite_decision': original['decision'],
        'original_member_decisions': [{'member_id': m['member_id'], 'decision': m['decision']}
                                      for m in original['members']],
        'exact_reuse_decision': plan['decision'], 'exact_collision_count': plan['exact_collision_count'],
        'exact_collision_counts': plan['exact_collision_counts'],
        'successor_holdout_cases': plan['successor_holdout_cases'], 'decision': decision,
        'original_suite_overridden': False, 'fresh_holdout_attested': False,
        'semantic_independence_verified': False, 'prior_outcome_comparison_performed': False,
        'business_outcomes_verified': False, 'execution_authorized': False,
        'interpretation': 'Original successor suite and exact reuse screen recomputed. '
                          'A clear screen is not independent sampling or a new causal estimate.',
    }
    result = {**body, 'successor_panel_review_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def _load_index(path, reviewing):
    value = lineage._json(path)
    gate.exact(value, ('members', 'suite', 'enrollment_spec', 'evidence_spec', 'context_plan',
                       'request_plan', 'enrollment_plan', 'pins', 'paths'), 'local panel index')
    frozen = lineage._json(value['suite'])
    roots, inputs, data = suite._load_members(frozen['specification'], value['members'], reviewing=reviewing)
    gate.exact(value['paths'], lineage.PATH_FIELDS, 'local panel paths')
    chain = {'roots': roots, 'frozen': frozen,
             **{k: lineage._json(value[k]) for k in CHAIN_FIELDS
                if k not in ('roots', 'frozen', 'paths')},
             'paths': {k: Path(v) for k, v in value['paths'].items()}}
    protected = [Path(value[k]) for k in value if k != 'paths'] + list(chain['paths'].values())
    return chain, inputs, data, protected


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('freeze', 'review'):
        p = sub.add_parser(name)
        for flag in ('previous-index', 'successor-index', 'specification'):
            p.add_argument('--' + flag, type=Path, required=True)
        p.add_argument('--specification-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--previous-review-ready', action='store_true',
                       help='Previous member directory uses the complete review-ready layout')
        if name == 'review':
            p.add_argument('--plan', type=Path, required=True)
            p.add_argument('--plan-sha256', required=True)
            p.add_argument('--suite-review-sha256', required=True)
        group = p.add_mutually_exclusive_group(required=True)
        group.add_argument('--output', type=Path)
        group.add_argument('--verify-report', type=Path)
    a = parser.parse_args(argv)
    try:
        old, _, old_data, old_paths = _load_index(a.previous_index, a.previous_review_ready)
        if a.previous_review_ready and old_data is not None:
            old_data = {mid: {k: row[k] for k in ('source_plan', 'joint_criteria')}
                        for mid, row in old_data.items()}
        new, inputs, new_data, new_paths = _load_index(a.successor_index, a.command == 'review')
        old_options, _ = source._local_checkers() if old_data is not None else (None, None)
        new_options, reconcile = source._local_checkers() if new_data is not None else (None, None)
        spec = lineage._json(a.specification)
        protected = [a.previous_index, a.successor_index, a.specification, *old_paths, *new_paths]
        target = a.output or a.verify_report
        if a.command == 'review':
            protected.append(a.plan)
        output.disjoint_outputs([target], protected)
        if a.command == 'freeze':
            result = freeze(old, new, spec, a.specification_sha256,
                            previous_sources=old_data, successor_sources=new_data,
                            previous_options=old_options, successor_options=new_options, confirmed=True)
            pin = result['successor_panel_sha256']
        else:
            result = review(old, new, spec, a.specification_sha256, lineage._json(a.plan),
                            a.plan_sha256, inputs, a.suite_review_sha256,
                            previous_sources=old_data, successor_data=new_data,
                            previous_options=old_options, successor_options=new_options,
                            reconcile=reconcile, confirmed=True)
            pin = result['successor_panel_review_sha256']
        raw = ws.json_bytes(result)
        if a.output:
            ws.private_dir(target.parent)
            require(not target.exists() and not target.is_symlink(), 'Use a new exclusive report')
            collector.save(target, raw)
        else:
            require(batch._private_bytes(target, ws.MAX_JSON) == raw,
                    'Saved successor report differs from exact recomputation')
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Successor review refused; inspect exact original and successor lineages.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
