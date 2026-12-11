"""Private, local preparation and operator worklist for customer-operated AI pilots.

This workbench freezes existing plan/profile/criteria/strata contracts from
exact human-approved artifacts. It never calls an AI provider or claims the
declared request, source state, settings, or execution order was authentic.
"""
import argparse
from collections import Counter
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_economics as econ
from . import task_context_external_capture as external
from . import task_context_pilot_gate as gate
from . import task_context_pilot_strata as strata

SPEC = 'openworkgraph.task-context-workspace-spec.v1'
FORMAT = 'openworkgraph.task-context-workspace.v1'
STATUS = 'openworkgraph.task-context-workspace-status.v1'
REQUEST_FORMATS = ('plain_utf8', 'openai_chat_json')
INPUT_FILES = ('source.bin', 'control.request', 'observed.request', 'augmented.request')
MAX_SOURCE = 1024 * 1024
MAX_INPUT_TOTAL = 64 * 1024 * 1024
MAX_JSON = collector.MAX_MANIFEST
RESERVED = {'con', 'prn', 'aux', 'nul', *(f'com{i}' for i in range(1, 10)),
            *(f'lpt{i}' for i in range(1, 10))}
require = ab.require


def private_dir(path):
    path = collector.root_dir(path)
    require(not path.is_symlink(), 'Private directory cannot be a symlink')
    return path


def safe_case_id(value):
    return isinstance(value, str) and bool(ab.ID.fullmatch(value)) and value.casefold() not in RESERVED


def exact_names(path, names):
    require({p.name for p in path.iterdir()} == set(names), 'Unexpected or missing workspace path')


def json_bytes(value):
    raw = collector.encode(value)
    require(0 < len(raw) <= MAX_JSON, 'Workspace JSON exceeds byte budget')
    return raw


def load_json(path):
    return collector.decode(collector.load(Path(path), MAX_JSON))


def same_json(a, b):
    # Python equality treats False as equal to 0; compare canonical bytes.
    return json_bytes(a) == json_bytes(b)


def validate_spec(spec):
    gate.exact(spec, ('format', 'model_id', 'settings', 'request_encoding', 'replicates',
                      'profile', 'criteria', 'strata', 'cases'), 'workspace specification')
    require(spec['format'] == SPEC and spec['request_encoding'] in REQUEST_FORMATS,
            'Invalid workspace specification format or request encoding')
    require(isinstance(spec['model_id'], str) and 0 < len(spec['model_id']) <= 200,
            'Explicit model ID required')
    require(isinstance(spec['settings'], dict) and bool(spec['settings']),
            'Explicit shared declared settings required')
    require(isinstance(spec['profile'], dict)
            and spec['profile'].get('request_basis') == 'prepared_input_only',
            'Workspace requests are prepared inputs, not provider request exports')
    require(gate.integer(spec['replicates'], 2, 5), 'Use two to five replicates')
    cases = spec['cases']
    require(isinstance(cases, list) and 1 <= len(cases) <= 200, 'Invalid case count')
    seen = set()
    for case in cases:
        gate.exact(case, ('case_id', 'fold', 'task', 'rubric',
                          'ground_truth_reviewer_id', 'approved'), 'workspace case')
        cid = case['case_id']
        require(safe_case_id(cid) and cid.casefold() not in seen
                and case['fold'] in ('development', 'holdout')
                and case['approved'] is True, 'Unsafe, duplicate or unapproved case')
        seen.add(cid.casefold())
        require(all(isinstance(case[k], str) and bool(case[k].strip())
                    and '\x00' not in case[k] and len(case[k].encode('utf-8')) <= 65536
                    for k in ('task', 'rubric')), 'Invalid task or rubric')
        require(isinstance(case['ground_truth_reviewer_id'], str)
                and ab.ID.fullmatch(case['ground_truth_reviewer_id']), 'Invalid ground truth reviewer')
    require(any(c['fold'] == 'holdout' for c in cases), 'At least one holdout case required')
    json_bytes(spec)


def validate_inputs(spec, data):
    """Validate exact in-memory prepared input bytes with the original constraints."""
    validate_spec(spec)
    require(isinstance(data, dict) and set(data) == {c['case_id'] for c in spec['cases']},
            'Invalid prepared case input population')
    total = 0
    settings_pin = ab.digest(spec['settings'])
    for case in spec['cases']:
        files = data[case['case_id']]
        require(isinstance(files, dict) and set(files) == set(INPUT_FILES),
                'Unexpected or missing prepared input file')
        for name in INPUT_FILES:
            raw = files[name]
            limit = MAX_SOURCE if name == 'source.bin' else collector.MAX_REQUEST
            require(isinstance(raw, bytes) and 0 < len(raw) <= limit,
                    'Invalid exact prepared input bytes')
            total += len(raw)
            require(total <= MAX_INPUT_TOTAL, 'Total retained input budget exceeded')
            if name != 'source.bin':
                if spec['request_encoding'] == 'openai_chat_json':
                    require(collector.request_settings(raw, spec['model_id']) == settings_pin,
                            'JSON request differs from the declared shared settings')
                else:
                    value = raw.decode('utf-8')
                    require(bool(value.strip()) and '\x00' not in value, 'Invalid exact text request')
        require(len({collector.sha(files[a + '.request']) for a in ab.ARMS}) == len(ab.ARMS),
                'Every arm needs distinct exact prepared request bytes')


def read_inputs(spec, root):
    """Read only fixed filenames under validated private case directories."""
    validate_spec(spec)
    root = private_dir(root)
    exact_names(root, [c['case_id'] for c in spec['cases']])
    data = {}
    total = 0
    for case in spec['cases']:
        cid = case['case_id']
        folder = private_dir(root / cid)
        exact_names(folder, INPUT_FILES)
        files = {}
        for name in INPUT_FILES:
            limit = MAX_SOURCE if name == 'source.bin' else collector.MAX_REQUEST
            raw = collector.load(folder / name, limit)
            total += len(raw)
            require(total <= MAX_INPUT_TOTAL, 'Total retained input budget exceeded')
            files[name] = raw
        data[cid] = files
    validate_inputs(spec, data)
    return data


def derive(spec, inputs):
    """Rebuild all original contracts from the same exact local bytes."""
    cases = []
    materials = {}
    inventory = []
    for case in spec['cases']:
        cid = case['case_id']
        files = inputs[cid]
        task = case['task']
        cases.append({
            'case_id': cid, 'fold': case['fold'],
            'source_state_sha256': collector.sha(files['source.bin']),
            'task_sha256': collector.sha(task.encode('utf-8')),
            'request_sha256_by_arm': {a: collector.sha(files[a + '.request']) for a in ab.ARMS},
        })
        materials[cid] = {k: case[k] for k in ('task', 'rubric', 'ground_truth_reviewer_id', 'approved')}
        inventory.append({'case_id': cid, 'files': [
            {'name': name, 'sha256': collector.sha(files[name]), 'bytes': len(files[name])}
            for name in INPUT_FILES]})
    settings = {'model_id': spec['model_id'], 'settings_sha256': ab.digest(spec['settings'])}
    plan = ab.plan(cases, settings, spec['replicates'])
    pp = plan['plan_sha256']
    profile = external.freeze_profile(plan, pp, spec['profile'])
    criteria = gate.freeze(plan, pp, materials, spec['criteria'])
    cp = criteria['criteria_sha256']
    cost_template = econ.template(plan, pp, profile['profile']['provider'], criteria['thresholds']['currency'])
    artifacts = {'specification': spec, 'plan': plan, 'materials': materials,
                 'profile': profile, 'criteria': criteria, 'cost-template': cost_template}
    if spec['strata'] is not None:
        artifacts['strata'] = strata.freeze(plan, pp, materials, criteria, cp, spec['strata'])
    # Verify size before creating anything; aggregate retained input bytes
    # are separately limited and never included in the manifest itself.
    raw = {name: json_bytes(value) for name, value in artifacts.items()}
    body = {
        'format': FORMAT, 'plan_sha256': pp, 'profile_sha256': profile['profile_sha256'],
        'criteria_sha256': cp,
        'strata_sha256': artifacts['strata']['strata_sha256'] if 'strata' in artifacts else None,
        'request_encoding': spec['request_encoding'], 'case_count': len(cases),
        'planned_attempt_count': len(plan['slots']), 'inputs': inventory,
        'artifacts': {name: {'sha256': collector.sha(value), 'bytes': len(value)}
                      for name, value in raw.items()},
        'prepared_requests_only': True, 'actual_request_transmission_verified': False,
        'source_state_verified': False, 'semantic_arm_comparability_verified': False,
        'prospective_registration_verified': False, 'execution_authorized': False,
    }
    manifest = {**body, 'workspace_sha256': ab.digest(body)}
    json_bytes(manifest)
    return manifest, artifacts, raw


def ensure_new_directory(input_root, destination):
    destination = Path(destination)
    require(not destination.exists() and not destination.is_symlink(),
            'Use a new exclusive workspace directory')
    source, dest = Path(input_root).resolve(), destination.resolve()
    require(source != dest and source not in dest.parents and dest not in source.parents
            and dest.parent.is_dir(), 'Input and workspace directories must be disjoint and nonnested')
    return dest


def prepare(spec, source_root, destination, *, confirmed=False):
    """Freeze and write a new private workspace; never overwrite on retry."""
    require(confirmed is True, 'Inspect all source and prepared request files before copying')
    dest = ensure_new_directory(source_root, destination)
    inputs = read_inputs(spec, source_root)
    return _write_prepared(spec, inputs, dest)


def _write_prepared(spec, inputs, dest):
    """Write previously validated in-memory inputs into an exclusive workspace."""
    validate_inputs(spec, inputs)
    dest = Path(dest)
    require(not dest.exists() and not dest.is_symlink() and dest.parent.is_dir(),
            'Use a new exclusive workspace directory')
    manifest, _, artifacts = derive(spec, inputs)
    # No partial directory cleanup on error: preserve custody, use a new
    # destination if interrupted. This is not a transactional filesystem.
    dest.mkdir(mode=0o700)
    inputs_dest = dest / 'inputs'
    inputs_dest.mkdir(mode=0o700)
    for cid, files in inputs.items():
        folder = inputs_dest / cid
        folder.mkdir(mode=0o700)
        for name, raw in files.items():
            collector.save(folder / name, raw)
    for name, raw in artifacts.items():
        collector.save(dest / (name + '.json'), raw)
    (dest / 'runs').mkdir(mode=0o700)
    collector.save(dest / 'manifest.json', json_bytes(manifest))
    # Reopen actual bytes and verify, not simply return the in-memory digest.
    opened, _, _ = open_workspace(dest, manifest['workspace_sha256'])
    require(same_json(opened, manifest), 'Workspace changed during preparation')
    return manifest


def open_workspace(root, workspace_pin):
    """Validate independent manifest pin and recompute every immutable artifact."""
    require(ab.pin(workspace_pin), 'Independent workspace digest required')
    root = private_dir(root)
    saved = load_json(root / 'manifest.json')
    require(isinstance(saved, dict) and saved.get('format') == FORMAT
            and saved.get('workspace_sha256') == workspace_pin
            and ab.digest({k: v for k, v in saved.items() if k != 'workspace_sha256'}) == workspace_pin,
            'Workspace manifest or independent pin changed')
    spec = load_json(root / 'specification.json')
    inputs = read_inputs(spec, root / 'inputs')
    manifest, artifacts, raw = derive(spec, inputs)
    require(same_json(saved, manifest), 'Workspace inputs or frozen contracts changed')
    exact_names(root, {'inputs', 'runs', 'manifest.json',
                       *(name + '.json' for name in artifacts)})
    for name, expected in raw.items():
        actual = collector.load(root / (name + '.json'), MAX_JSON)
        require(actual == expected, 'Workspace artifact bytes changed')
    private_dir(root / 'runs')
    return manifest, artifacts, inputs


def _external_args(root, artifacts):
    plan, profile = artifacts['plan'], artifacts['profile']
    return plan, plan['plan_sha256'], profile, profile['profile_sha256'], Path(root) / 'runs'


def _slot_states(plan, current):
    recorded = {r['slot_id']: r for r in current['rows']}
    interrupted = set(current['interrupted'])
    rows = []
    for index, slot in enumerate(plan['slots'], 1):
        sid = slot['slot_id']
        disposition = recorded[sid]['status'] if sid in recorded else 'interrupted' if sid in interrupted else 'missing'
        rows.append({
            'planned_index': index, 'slot_id': sid, 'case_id': slot['case_id'],
            'arm': slot['arm'], 'replicate': slot['replicate'], 'order': slot['order'],
            'request_sha256': slot['request_sha256'], 'status': disposition,
            'can_import': disposition == 'missing',
        })
    return rows


def status(root, workspace_pin):
    """Read-only operator worklist; no source, request, or output contents."""
    manifest, artifacts, _ = open_workspace(root, workspace_pin)
    plan = artifacts['plan']
    current = external.inventory(*_external_args(root, artifacts))
    rows = _slot_states(plan, current)
    counts = dict.fromkeys(('completed', 'failed', 'timeout', 'interrupted', 'missing'), 0)
    counts.update(Counter(row['status'] for row in rows))
    next_slot = next((r for r in rows if r['can_import']), None)
    folds = {c['case_id']: c['fold'] for c in plan['cases']}
    groups = {}
    for fold in ('development', 'holdout'):
        groups[fold] = {}
        for arm in ab.ARMS:
            selected = [r for r in rows if folds[r['case_id']] == fold and r['arm'] == arm]
            subtotal = dict.fromkeys(counts, 0)
            subtotal.update(Counter(r['status'] for r in selected))
            groups[fold][arm] = {'planned': len(selected), 'dispositions': subtotal}
    require(external.inventory(*_external_args(root, artifacts)) == current,
            'Attempt inventory changed during inspection')
    open_workspace(root, workspace_pin)
    body = {
        'format': STATUS, 'workspace_sha256': workspace_pin,
        'plan_sha256': manifest['plan_sha256'], 'profile_sha256': manifest['profile_sha256'],
        'planned_attempt_count': len(rows), 'dispositions': counts,
        'by_fold_and_arm': groups, 'slots': rows, 'next_missing_slot': next_slot,
        'external_inventory_sha256': ab.digest(current),
        'all_slots_have_terminal_receipts': counts['missing'] == counts['interrupted'] == 0,
        'execution_order_verified': False, 'provider_transmission_verified': False,
        'quality_review_performed': False, 'execution_authorized': False,
        'interpretation': 'Planned order is an operator suggestion. A completed receipt is not a successful business task.',
    }
    result = {**body, 'status_sha256': ab.digest(body)}
    json_bytes(result)
    return result


def _slot_inputs(root, workspace_pin, slot_id):
    _, artifacts, inputs = open_workspace(root, workspace_pin)
    plan = artifacts['plan']
    slot = collector.slot_for(plan, plan['plan_sha256'], slot_id)
    request = inputs[slot['case_id']][slot['arm'] + '.request']
    require(collector.sha(request) == slot['request_sha256'], 'Prepared request changed')
    return artifacts, slot, request


def export_request(root, workspace_pin, slot_id, destination, *, confirmed=False):
    """Explicit local request copy only; never transmit to any provider."""
    require(confirmed is True, 'Inspect and approve the exact request for local export')
    artifacts, slot, raw = _slot_inputs(root, workspace_pin, slot_id)
    current = external.inventory(*_external_args(root, artifacts))
    require(slot_id not in {r['slot_id'] for r in current['rows']} | set(current['interrupted']),
            'Do not export a request to retry a recorded or interrupted slot')
    dest = Path(destination)
    resolved, private = dest.resolve(), Path(root).resolve()
    require(not dest.exists() and not dest.is_symlink() and resolved != private
            and private not in resolved.parents and resolved.parent.is_dir(),
            'Use a new output file outside the private workspace')
    collector.save(resolved, raw)
    return {'slot_id': slot_id, 'request_sha256': slot['request_sha256'], 'bytes': len(raw),
            'actual_request_transmission_verified': False, 'execution_authorized': False}


def import_attempt(root, workspace_pin, slot_id, disposition, response_path=None,
                   elapsed_ms=None, *, confirmed=False):
    """Record one explicitly selected exact prepared-input attempt."""
    require(confirmed is True, 'Explicit local attempt import confirmation required')
    artifacts, slot, raw = _slot_inputs(root, workspace_pin, slot_id)
    current = external.inventory(*_external_args(root, artifacts))
    require(slot_id not in {r['slot_id'] for r in current['rows']} | set(current['interrupted']),
            'Do not retry or overwrite a recorded or interrupted slot')
    if response_path is not None:
        path = Path(response_path)
        private, resolved = Path(root).resolve(), path.resolve()
        require(resolved != private and private not in resolved.parents,
                'Import response from a separate local artifact, not workspace contents')
        response = collector.load(path, collector.MAX_REPLY)
    else:
        response = None
    return external.record(*_external_args(root, artifacts), slot['slot_id'], raw,
                           disposition, response, elapsed_ms=elapsed_ms, confirmed=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('prepare', 'status', 'export-request', 'import-attempt'):
        p = sub.add_parser(name)
        p.add_argument('--workspace', type=Path, required=True)
        if name == 'prepare':
            p.add_argument('--specification', type=Path, required=True)
            p.add_argument('--inputs', type=Path, required=True)
        else:
            p.add_argument('--workspace-sha256', required=True)
        if name in ('export-request', 'import-attempt'):
            p.add_argument('--slot', required=True)
        if name in ('status', 'export-request'):
            p.add_argument('--output', type=Path, required=True)
        if name == 'import-attempt':
            p.add_argument('--status', choices=external.STATUSES, required=True)
            p.add_argument('--response', type=Path)
            p.add_argument('--elapsed-ms', type=int)
        p.add_argument('--confirm-local', action='store_true', required=True)
    a = parser.parse_args(argv)
    try:
        if a.command == 'prepare':
            result = prepare(load_json(a.specification), a.inputs, a.workspace, confirmed=True)
            pin = result['workspace_sha256']
        elif a.command == 'status':
            result = status(a.workspace, a.workspace_sha256)
            out = a.output
            root, dest = a.workspace.resolve(), out.resolve()
            require(not out.exists() and not out.is_symlink() and dest != root
                    and root not in dest.parents and dest.parent.is_dir(),
                    'Use a new status file outside the workspace')
            collector.save(dest, json_bytes(result))
            pin = result['status_sha256']
        elif a.command == 'export-request':
            result = export_request(a.workspace, a.workspace_sha256, a.slot, a.output, confirmed=True)
            pin = result['request_sha256']
        else:
            result = import_attempt(a.workspace, a.workspace_sha256, a.slot, a.status,
                                    a.response, a.elapsed_ms, confirmed=True)
            pin = result['receipt_sha256']
        print(pin)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Pilot workspace operation refused; inspect exact pins, private artifacts and paths.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
