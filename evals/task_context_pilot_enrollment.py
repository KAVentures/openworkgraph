"""Enroll common approved cases and provider-specific exact requests.

Freeze every original workspace before copying any inputs. Finalize only the
explicitly selected suite scope, before any attempts exist. No provider
invocation, source permission, or deployment authority is established.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_gate as gate
from . import task_context_pilot_provider_suite as suite
from . import task_context_pilot_source_cohort as source
from . import task_context_pilot_workspace as ws
from . import task_context_pilot_workspace_review as output

SPEC = 'openworkgraph.task-context-enrollment-spec.v1'
PLAN = 'openworkgraph.task-context-enrollment-plan.v1'
RECEIPT = 'openworkgraph.task-context-enrollment-receipt.v1'
MAX_TOTAL_BYTES = 128 * 1024 * 1024
MEMBER_FIELDS = ('member_id', 'model_id', 'settings', 'request_encoding', 'profile')
COMMON_FIELDS = ('cases', 'criteria', 'strata', 'replicates')
require = ab.require


def _specification(spec):
    gate.exact(spec, ('format', *COMMON_FIELDS, 'review_mode', 'evidence_scope',
                      'minimum_effort_reduction_bps', 'members'), 'enrollment specification')
    require(spec['format'] == SPEC and spec['review_mode'] in output.MODES
            and spec['evidence_scope'] in suite.SCOPES, 'Invalid enrollment format or scope')
    reduction = spec['minimum_effort_reduction_bps']
    require(reduction is None or gate.integer(reduction, 0, 10000), 'Invalid effort threshold')
    members = spec['members']
    require(isinstance(members, list) and 2 <= len(members) <= suite.MAX_MEMBERS,
            'Enroll two to eight matched providers')
    ids, providers, result = set(), set(), {}
    for member in members:
        gate.exact(member, MEMBER_FIELDS, 'provider enrollment')
        mid = member['member_id']
        require(ws.safe_case_id(mid) and mid.casefold() not in ids, 'Invalid or duplicate member ID')
        ids.add(mid.casefold())
        value = {'format': ws.SPEC, **{k: spec[k] for k in COMMON_FIELDS},
                 **{k: member[k] for k in MEMBER_FIELDS if k != 'member_id'}}
        ws.validate_spec(value)
        provider = value['profile'].get('provider')
        require(isinstance(provider, str) and bool(provider.strip())
                and provider.casefold() not in providers, 'Distinct declared provider labels required')
        providers.add(provider.casefold())
        result[mid] = value
    require(len(spec['cases']) * spec['replicates'] * len(ab.ARMS) * len(members) <= suite.MAX_SLOTS,
            'Enrollment attempt budget exceeded')
    ws.json_bytes(spec)
    return result


def _load(spec, source_root, request_root):
    specs = _specification(spec)
    source_root, request_root = ws.private_dir(source_root), ws.private_dir(request_root)
    output.disjoint_outputs([source_root], [request_root])
    cases = [c['case_id'] for c in spec['cases']]
    ws.exact_names(source_root, cases)
    ws.exact_names(request_root, specs)
    common, total = {}, 0
    for cid in cases:
        folder = ws.private_dir(source_root / cid)
        ws.exact_names(folder, ['source.bin'])
        raw = batch._private_bytes(folder / 'source.bin', ws.MAX_SOURCE)
        common[cid] = raw
        total += len(raw)
        require(total <= MAX_TOTAL_BYTES, 'Enrollment input budget exceeded')
    # Bound total replicated workspace bytes, not just unique corpus bytes.
    total *= len(specs)
    require(total <= MAX_TOTAL_BYTES, 'Enrollment replicated input budget exceeded')
    data, names = {}, [a + '.request' for a in ab.ARMS]
    for mid, member_spec in specs.items():
        folder = ws.private_dir(request_root / mid)
        ws.exact_names(folder, cases)
        inputs = {}
        for cid in cases:
            case = ws.private_dir(folder / cid)
            ws.exact_names(case, names)
            files = {'source.bin': common[cid]}
            for name in names:
                raw = batch._private_bytes(case / name, collector.MAX_REQUEST)
                total += len(raw)
                require(total <= MAX_TOTAL_BYTES, 'Enrollment input budget exceeded')
                files[name] = raw
            inputs[cid] = files
        ws.validate_inputs(member_spec, inputs)
        data[mid] = inputs
    return specs, data, total


def _derive(spec, specs, data, total):
    entries, workspace_pins, basis = [], set(), None
    for mid, member_spec in specs.items():
        manifest, artifacts, _ = ws.derive(member_spec, data[mid])
        current = suite._match_basis(artifacts)
        if basis is None:
            basis = current
        require(ws.same_json(current, basis), 'Original common case basis differs')
        pin = manifest['workspace_sha256']
        require(pin not in workspace_pins, 'Duplicate original workspace fingerprint')
        workspace_pins.add(pin)
        entries.append({
            'member_id': mid, 'workspace_sha256': pin,
            'plan_sha256': manifest['plan_sha256'], 'profile_sha256': manifest['profile_sha256'],
            'criteria_sha256': manifest['criteria_sha256'], 'strata_sha256': manifest['strata_sha256'],
            'planned_slots': manifest['planned_attempt_count'],
            'input_inventory_sha256': ab.digest(manifest['inputs']),
        })
    body = {
        'format': PLAN, 'specification_sha256': ab.digest(spec),
        'evidence_scope': spec['evidence_scope'], 'review_mode': spec['review_mode'],
        'minimum_effort_reduction_bps': spec['minimum_effort_reduction_bps'],
        'matched_case_basis_sha256': ab.digest(basis), 'members': entries,
        'common_case_count': len(spec['cases']),
        'unique_holdout_cases': sum(c['fold'] == 'holdout' for c in spec['cases']),
        'planned_provider_slots': sum(m['planned_slots'] for m in entries),
        'replicated_input_bytes': total, 'source_state_verified': False,
        'semantic_arm_comparability_verified': False, 'prospective_registration_verified': False,
        'execution_authorized': False,
    }
    result = {**body, 'enrollment_sha256': ab.digest(body)}
    ws.json_bytes(result)
    return result


def preflight(spec, source_root, request_root, *, confirmed=False):
    require(confirmed is True, 'Explicit approval to inspect the common corpus and requests required')
    specs, data, total = _load(spec, source_root, request_root)
    result = _derive(spec, specs, data, total)
    require(_load(spec, source_root, request_root) == (specs, data, total),
            'Enrollment inputs changed during preflight')
    return result


def _check_plan(plan, pin):
    require(isinstance(plan, dict) and ab.pin(pin) and plan.get('enrollment_sha256') == pin
            and ab.digest({k: v for k, v in plan.items() if k != 'enrollment_sha256'}) == pin,
            'Enrollment plan or independent digest changed')


def prepare(spec, source_root, request_root, plan, pin, destination, *, confirmed=False):
    """Prepare all original workspaces from a previously approved exact preflight."""
    require(confirmed is True, 'Explicit approval to create all original workspaces required')
    _check_plan(plan, pin)
    specs, data, total = _load(spec, source_root, request_root)
    require(ws.same_json(_derive(spec, specs, data, total), plan),
            'Enrollment preflight changed')
    destination = Path(destination)
    ws.private_dir(destination.parent)
    output.disjoint_outputs([destination], [source_root, request_root])
    require(not destination.exists() and not destination.is_symlink(),
            'Use a new exclusive enrollment destination')
    require(_load(spec, source_root, request_root) == (specs, data, total),
            'Enrollment inputs changed before preparation')
    destination.mkdir(mode=0o700)
    for member in plan['members']:
        mid = member['member_id']
        folder = destination / mid
        folder.mkdir(mode=0o700)
        manifest = ws._write_prepared(specs[mid], data[mid], folder / 'workspace')
        require(manifest['workspace_sha256'] == member['workspace_sha256'],
                'Prepared original workspace differs from approved plan')
    require(_load(spec, source_root, request_root) == (specs, data, total),
            'Enrollment inputs changed during preparation')
    roots = _verify_workspaces(destination, plan, pin, registered=False)
    body = {'format': RECEIPT, 'enrollment_sha256': pin,
            'prepared_members': [{'member_id': m['member_id'], 'workspace_sha256': m['workspace_sha256']}
                                 for m in plan['members']],
            'prepared_member_count': len(roots),
            'joint_source_registration_required': plan['evidence_scope'] == 'joint_required',
            'suite_frozen': False, 'atomic_preparation_verified': False,
            'execution_authorized': False}
    return {**body, 'preparation_sha256': ab.digest(body)}


def _verify_workspaces(directory, plan, pin, *, registered):
    _check_plan(plan, pin)
    root = ws.private_dir(directory)
    members = plan['members']
    ids = [m['member_id'] for m in members]
    require(all(ws.safe_case_id(mid) for mid in ids) and len(ids) == len(set(ids)),
            'Invalid original enrollment member IDs')
    ws.exact_names(root, ids)
    roots = {}
    basis = None
    for member in members:
        mid = member['member_id']
        folder = ws.private_dir(root / mid)
        expected = {'workspace'}
        if registered and plan['evidence_scope'] == 'joint_required':
            expected.update(('source-plan.json', 'joint-criteria.json'))
        ws.exact_names(folder, expected)
        path = ws.private_dir(folder / 'workspace')
        manifest, artifacts, _ = ws.open_workspace(path, member['workspace_sha256'])
        require(all(manifest[k] == member[k] for k in
                    ('plan_sha256', 'profile_sha256', 'criteria_sha256', 'strata_sha256'))
                and manifest['planned_attempt_count'] == member['planned_slots']
                and ab.digest(manifest['inputs']) == member['input_inventory_sha256'],
                'Original enrolled workspace changed')
        current = suite._match_basis(artifacts)
        if basis is None:
            basis = current
        require(ws.same_json(basis, current)
                and ab.digest(current) == plan['matched_case_basis_sha256'],
                'Original matched case basis changed')
        status = ws.status(path, member['workspace_sha256'])
        require(status['dispositions']['missing'] == status['planned_attempt_count'],
                'Finalize enrollment before collecting any attempts')
        roots[mid] = path
    return roots


def finalize(directory, plan, pin, registration_pins=None, *, options=None, confirmed=False):
    """Freeze the existing original suite, requiring explicit joint registration if selected."""
    require(confirmed is True, 'Explicit original suite scope confirmation required')
    roots = _verify_workspaces(directory, plan, pin, registered=True)
    scope = plan['evidence_scope']
    require(scope in suite.SCOPES and plan['review_mode'] in output.MODES,
            'Invalid original enrollment scope')
    if scope == 'joint_required':
        require(isinstance(registration_pins, dict) and set(registration_pins) == set(roots)
                and callable(options), 'Independently pinned source registration required for every member')
    else:
        require(registration_pins is None, 'Output-only enrollment cannot accept joint registration')
    sources, rows = {}, []
    for member in plan['members']:
        mid = member['member_id']
        sp, jc = None, None
        if scope == 'joint_required':
            pins = registration_pins[mid]
            gate.exact(pins, ('source_plan_sha256', 'joint_criteria_sha256'), 'source registration pins')
            sp, jc = pins['source_plan_sha256'], pins['joint_criteria_sha256']
            require(ab.pin(sp) and ab.pin(jc), 'Invalid independently retained joint registration pins')
            folder = roots[mid].parent
            sources[mid] = {'source_plan': ws.load_json(folder / 'source-plan.json'),
                            'joint_criteria': ws.load_json(folder / 'joint-criteria.json')}
        rows.append({'member_id': mid, 'workspace_sha256': member['workspace_sha256'],
                     'source_plan_sha256': sp, 'joint_criteria_sha256': jc})
    spec = {'format': suite.SPEC, 'members': rows, 'evidence_scope': scope,
            'review_mode': plan['review_mode'],
            'minimum_effort_reduction_bps': plan['minimum_effort_reduction_bps']}
    frozen = suite.freeze(roots, spec, source_inputs=sources if scope == 'joint_required' else None,
                          options=options, confirmed=True)
    require(frozen['matched_case_basis_sha256'] == plan['matched_case_basis_sha256']
            and frozen['planned_provider_slots'] == plan['planned_provider_slots'],
            'Final original suite differs from enrollment')
    require(_verify_workspaces(directory, plan, pin, registered=True) == roots,
            'Original enrolled workspace changed during finalization')
    if scope == 'joint_required':
        for mid, data in sources.items():
            require(ws.same_json(ws.load_json(roots[mid].parent / 'source-plan.json'), data['source_plan'])
                    and ws.same_json(ws.load_json(roots[mid].parent / 'joint-criteria.json'), data['joint_criteria']),
                    'Source registration changed during finalization')
    return frozen


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preflight', 'prepare', 'finalize'):
        p = sub.add_parser(name)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--output', type=Path, required=True)
        if name != 'finalize':
            for field in ('specification', 'sources', 'requests'):
                p.add_argument('--' + field, type=Path, required=True)
        if name != 'preflight':
            p.add_argument('--enrollment', type=Path, required=True)
            p.add_argument('--enrollment-sha256', required=True)
        if name == 'prepare':
            p.add_argument('--receipt', type=Path, required=True)
        if name == 'finalize':
            p.add_argument('--members', type=Path, required=True)
            p.add_argument('--registration-pins', type=Path)
    a = parser.parse_args(argv)
    try:
        protected = [getattr(a, k) for k in
                     ('specification', 'sources', 'requests', 'enrollment', 'members', 'registration_pins')
                     if getattr(a, k, None) is not None]
        output.disjoint_outputs([a.output], protected)
        require(not a.output.exists() and not a.output.is_symlink(), 'Use a new exclusive output')
        ws.private_dir(a.output.parent)
        if a.command == 'preflight':
            result = preflight(ws.load_json(a.specification), a.sources, a.requests, confirmed=True)
            digest = result['enrollment_sha256']
        else:
            plan = ws.load_json(a.enrollment)
            if a.command == 'prepare':
                output.disjoint_outputs([a.receipt], [a.output, *protected])
                require(not a.receipt.exists() and not a.receipt.is_symlink(), 'Use a new private receipt')
                ws.private_dir(a.receipt.parent)
                result = prepare(ws.load_json(a.specification), a.sources, a.requests, plan,
                                 a.enrollment_sha256, a.output, confirmed=True)
                collector.save(a.receipt, ws.json_bytes(result))
                print(result['preparation_sha256'])
                return 0
            pins = None if a.registration_pins is None else ws.load_json(a.registration_pins)
            options, _ = source._local_checkers() if plan['evidence_scope'] == 'joint_required' else (None, None)
            result = finalize(a.members, plan, a.enrollment_sha256, pins, options=options, confirmed=True)
            digest = result['suite_sha256']
        collector.save(a.output, ws.json_bytes(result))
        print(digest)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Enrollment refused or interrupted; inspect the original common corpus and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
