"""Read exact Git workflow objects to audit CI coverage-sensitive changes.

This is a static, read-only review aid, never an action runner or authorization.
The GitHub runner's expression semantics, external actions, branch protection,
and actual test execution are not established by YAML equality.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from copy import deepcopy
import re
import subprocess

from scripts import ci_batch_audit as tree
from scripts import ci_queue_inventory as q
from scripts import ci_batch_supersession as sup

FORMAT = 'owg.ci-workflow-contract.v1'
MAX_WORKFLOWS = 300
MAX_NODES = 100000
MAX_DEPTH = 60
MAX_CHANGES = 20000
WORKFLOW = re.compile(r'^\.github/workflows/[^/]+\.ya?ml$')
ACTION_FILE = re.compile(r'^\.github/actions/(?:[^/]+/)*action\.ya?ml$')
LOCAL_REFERENCE = re.compile(r'(?<![\w/.-])(?:\./)?(?:scripts|tests|\.github/actions|\.github/workflows)/[A-Za-z0-9_./-]+')
DRAFT_GUARD = "github.event_name != 'pull_request' || github.event.pull_request.draft == false"
CACHE_ACTIONS = {'actions/setup-python@v5', 'actions/setup-python@v6'}
CACHE_FIELDS = {'cache', 'cache-dependency-path'}
QUEUE_EVENTS = {'merge_group'}


def load_yaml(raw):
    """Strict safe subset: no aliases, custom tags, duplicates or YAML 1.1 on/off."""
    import yaml
    from yaml.events import AliasEvent
    from yaml.nodes import MappingNode, ScalarNode

    class Loader(yaml.SafeLoader):
        def __init__(self, stream):
            super().__init__(stream)
            self.nodes = 0
            self.depth = 0

        def compose_node(self, parent, index):
            self.nodes += 1
            self.depth += 1
            tree.require(self.nodes <= MAX_NODES and self.depth <= MAX_DEPTH, 'YAML complexity budget exceeded')
            event = self.peek_event()
            tree.require(not isinstance(event, AliasEvent) and getattr(event, 'anchor', None) is None,
                         'Aliases and anchors require manual workflow review')
            try:
                return super().compose_node(parent, index)
            finally:
                self.depth -= 1

        def construct_mapping(self, node, deep=False):
            tree.require(isinstance(node, MappingNode), 'Expected YAML mapping')
            result = {}
            for k, v in node.value:
                tree.require(isinstance(k, ScalarNode) and k.tag == 'tag:yaml.org,2002:str',
                             'Non-string mapping key requires manual workflow review')
                key = self.construct_object(k, deep=deep)
                tree.require(key not in result and key != '<<', 'Duplicate or merge YAML key')
                result[key] = self.construct_object(v, deep=deep)
            return result

    Loader.yaml_implicit_resolvers = deepcopy(yaml.SafeLoader.yaml_implicit_resolvers)
    for key, resolvers in Loader.yaml_implicit_resolvers.items():
        Loader.yaml_implicit_resolvers[key] = [(tag, pattern) for tag, pattern in resolvers
            if tag not in ('tag:yaml.org,2002:bool', 'tag:yaml.org,2002:timestamp')]
    Loader.add_implicit_resolver('tag:yaml.org,2002:bool', re.compile(r'^(?:true|false|True|False|TRUE|FALSE)$'), list('tTfF'))
    try:
        value = yaml.load(raw, Loader=Loader)
    except yaml.YAMLError as exc:
        raise ValueError('Invalid YAML workflow document') from exc

    def check(v):
        if isinstance(v, dict):
            for k, item in v.items():
                tree.require(isinstance(k, str), 'Non-string YAML key')
                check(item)
        elif isinstance(v, list):
            for item in v:
                check(item)
        else:
            tree.require(v is None or type(v) in (str, bool, int, float), 'Unsupported YAML value')
    check(value)
    tree.digest(value)  # Reject nonfinite scalars and unsupported values.
    tree.require(isinstance(value, dict), 'Expected workflow mapping')
    return value


def parse_workflow(raw):
    doc = load_yaml(raw)
    tree.require('on' in doc and isinstance(doc.get('jobs'), dict) and doc['jobs'], 'Invalid workflow shape')
    tree.require(all(isinstance(job, dict) for job in doc['jobs'].values()), 'Invalid workflow job')
    for job in doc['jobs'].values():
        steps = job.get('steps', [])
        tree.require(isinstance(steps, list) and all(isinstance(s, dict) for s in steps), 'Invalid workflow steps')
    return doc


def event_map(value):
    if isinstance(value, str):
        return {value: None}
    if isinstance(value, list):
        tree.require(all(isinstance(v, str) for v in value) and len(value) == len(set(value)), 'Invalid trigger list')
        return {v: None for v in value}
    tree.require(isinstance(value, dict), 'Invalid workflow triggers')
    tree.require(all(v is None or isinstance(v, dict) for v in value.values()), 'Invalid event options')
    return value


def event_types(value, event):
    options = value or {}
    types = options.get('types')
    if types is None:
        return {'opened', 'synchronize', 'reopened'} if event == 'pull_request' else None
    tree.require(isinstance(types, list) and all(isinstance(t, str) for t in types) and len(set(types)) == len(types), 'Invalid event types')
    return set(types)


def change_kind(path, old, new):
    if path == ('concurrency',):
        return 'scheduling_review'
    if path == ('on',):
        return 'trigger_review'
    if len(path) == 3 and path[0] == 'jobs' and path[-1] == 'if' and old is None and new == DRAFT_GUARD:
        return 'draft_gate_review'
    return 'coverage_sensitive'


def changes(old, new, path=()):
    """Compare values exactly, preserving scalar types and ordered lists."""
    if tree.digest(old) == tree.digest(new):
        return []
    if path in (('on',), ('concurrency',)):
        return [{'path': list(path), 'kind': change_kind(path, old, new), 'before': old, 'after': new}]
    if isinstance(old, dict) and isinstance(new, dict):
        rows = []
        for k in sorted(old.keys() | new.keys()):
            if k not in old or k not in new:
                a, b = old.get(k), new.get(k)
                rows.append({'path': list(path + (k,)), 'kind': change_kind(path + (k,), a, b),
                             'before_present': k in old, 'after_present': k in new, 'before': a, 'after': b})
            else:
                rows.extend(changes(old[k], new[k], path + (k,)))
            tree.require(len(rows) <= MAX_CHANGES, 'Too many semantic differences')
        return rows
    if isinstance(old, list) and isinstance(new, list) and len(old) == len(new):
        rows = []
        for n, (a, b) in enumerate(zip(old, new)):
            rows.extend(changes(a, b, path + (n,)))
            tree.require(len(rows) <= MAX_CHANGES, 'Too many semantic differences')
        return rows
    return [{'path': list(path), 'kind': change_kind(path, old, new), 'before': old, 'after': new}]


def cache_only(old, new):
    if not isinstance(old, dict) or not isinstance(new, dict) or old.get('uses') not in CACHE_ACTIONS:
        return False
    if new.get('uses') != old['uses']:
        return False
    a, b = deepcopy(old), deepcopy(new)
    aw, bw = a.pop('with', {}), b.pop('with', {})
    if not isinstance(aw, dict) or not isinstance(bw, dict) or tree.digest(a) != tree.digest(b):
        return False
    if any(k in aw and tree.digest(aw[k]) != tree.digest(bw.get(k)) for k in aw):
        return False
    extra = set(bw) - set(aw)
    return bool(extra) and extra <= CACHE_FIELDS and bw.get('cache') == 'pip' and isinstance(bw.get('cache-dependency-path'), str)


def trigger_extension(before, after):
    a, b = event_map(before), event_map(after)
    if not set(a) <= set(b):
        return False
    if set(b) - set(a) - QUEUE_EVENTS:
        return False
    for event in a:
        if tree.digest(a[event]) == tree.digest(b[event]):
            continue
        if event != 'pull_request':
            return False
        x, y = deepcopy(a[event] or {}), deepcopy(b[event] or {})
        old_types, new_types = event_types(x, event), event_types(y, event)
        x.pop('types', None)
        y.pop('types', None)
        if tree.digest(x) != tree.digest(y) or not old_types <= new_types or new_types - old_types - {'ready_for_review'}:
            return False
    return True


def classify(old, new):
    """Narrowly distinguish scheduling/cache review from changed execution.

    No category is an approval. Concurrency and draft gates can remove runs,
    even when test commands remain unchanged.
    """
    a, b = deepcopy(old), deepcopy(new)
    review = []
    if a.get('on') != b.get('on') and trigger_extension(a.get('on'), b.get('on')):
        review.append({'path': ['on'], 'kind': 'trigger_extension_review', 'before': a['on'], 'after': b['on']})
        b['on'] = a['on']
    if a.get('concurrency') != b.get('concurrency'):
        review.append({'path': ['concurrency'], 'kind': 'scheduling_review', 'before': a.get('concurrency'), 'after': b.get('concurrency')})
        a.pop('concurrency', None)
        b.pop('concurrency', None)
    for name in sorted(a['jobs'].keys() & b['jobs'].keys()):
        x, y = a['jobs'][name], b['jobs'][name]
        if 'if' not in x and y.get('if') == DRAFT_GUARD:
            review.append({'path': ['jobs', name, 'if'], 'kind': 'draft_gate_review', 'before': None, 'after': y['if']})
            y.pop('if')
        xs, ys = x.get('steps', []), y.get('steps', [])
        if len(xs) == len(ys):
            for n, (p, r) in enumerate(zip(xs, ys)):
                if cache_only(p, r):
                    review.append({'path': ['jobs', name, 'steps', n], 'kind': 'cache_review', 'before': p, 'after': r})
                    ys[n] = p
    residual = changes(a, b)
    for row in residual:
        row['kind'] = 'coverage_sensitive'
    return review, residual


def reference_paths(doc):
    """Extract explicit local workflow/action references and command paths.

    Shell expansion, generated paths, Python imports and remote action code
    cannot be exhaustively resolved by static string scanning.
    """
    refs = set()
    dynamic = False
    def visit(value):
        nonlocal dynamic
        if isinstance(value, dict):
            for key, v in value.items():
                if key == 'uses' and isinstance(v, str) and v.startswith('./'):
                    refs.add(v[2:].rstrip('/'))
                if key == 'run' and isinstance(v, str):
                    refs.update(m.group().removeprefix('./').rstrip('/') for m in LOCAL_REFERENCE.finditer(v))
                    if '${' in v or '$(' in v or re.search(r'\b(?:source|eval|exec)\b', v):
                        dynamic = True
                visit(v)
        elif isinstance(value, list):
            for v in value:
                visit(v)
    visit(doc)
    return refs, dynamic


def resolve_refs(git, entries, doc):
    pending, dynamic = reference_paths(doc)
    seen = set()
    resolved = set()
    unresolved = set()
    while pending:
        path = min(pending)
        pending.remove(path)
        if path in seen:
            continue
        seen.add(path)
        tree.require(len(seen) <= 5000, 'Local reference budget exceeded')
        if path in entries:
            resolved.add(path)
            matched = [path]
        else:
            matched = sorted(p for p in entries if p.startswith(path + '/'))
            if not matched:
                unresolved.add(path)
            resolved.update(matched)
        for p in matched:
            if ACTION_FILE.fullmatch(p) or WORKFLOW.fullmatch(p):
                nested = load_yaml(b''.join(git.blob(entries[p])).decode('utf-8'))
                found, uncertain = reference_paths(nested)
                pending.update(found - seen)
                dynamic = dynamic or uncertain
    return {'paths': sorted(resolved), 'unresolved': sorted(unresolved), 'dynamic_commands_present': dynamic,
            'transitive_runtime_dependencies_verified': False}


def workflow_inventory(git, entries):
    paths = sorted(p for p in entries if WORKFLOW.fullmatch(p))
    tree.require(len(paths) <= MAX_WORKFLOWS, 'Workflow count budget exceeded')
    out = {}
    for path in paths:
        raw = b''.join(git.blob(entries[path])).decode('utf-8')
        doc = parse_workflow(raw)
        out[path] = {'entry': entries[path], 'document': doc, 'name': doc.get('name', path),
                     'events': sorted(event_map(doc['on'])), 'job_ids': sorted(doc['jobs']),
                     'references': resolve_refs(git, entries, doc)}
    return out


SHARD_RUN = 'python -m scripts.ci_native_shards run $SHARD_ARGS'
SHARD_ARGS = '--shard ${{ matrix.shard }} --shards ${{ matrix.shards }}'
SHARD_VERIFY = 'python -m scripts.ci_native_shards verify --shards ${{ matrix.shards }} '


def shard_counts(job):
    """The shard total each operating system declares in a job matrix."""
    rows = job.get('strategy', {}).get('matrix', {}).get('include', [])
    return {row.get('os'): row.get('shards') for row in rows} if isinstance(rows, list) else {}


def native_contract(doc):
    """Check the existing OWG native suite's explicit repeat and database gate.

    The suite is either one unfiltered pytest step or the verified shards of
    scripts/ci_native_shards.py, whose gate compares them with a full collection.
    """
    gate = doc.get('jobs', {}).get('pytest', {})
    sharded = 'pytest-shard' in doc.get('jobs', {})
    job = doc['jobs']['pytest-shard'] if sharded else gate
    steps = job.get('steps', [])
    matrix = job.get('strategy', {}).get('matrix', {})
    required_os = {'ubuntu-latest', 'windows-latest', 'macos-latest'}
    os_values = matrix.get('os', [])
    if sharded:
        verified = (job.get('env', {}).get('SHARD_ARGS') == SHARD_ARGS and gate.get('needs') == 'pytest-shard' and
                    set(gate.get('strategy', {}).get('matrix', {}).get('os', [])) == required_os and
                    shard_counts(job) == shard_counts(gate) and shard_counts(job).keys() == required_os and
                    any(str(s.get('run', '')).startswith(SHARD_VERIFY) and 'if' not in s for s in gate.get('steps', [])))
        normal = [s for s in steps if verified and 'if' not in s and str(s.get('run', '')).startswith(SHARD_RUN + ' --record ')]
        command = SHARD_RUN
    else:
        normal = [s for s in steps if s.get('run') == 'python -m pytest -q' and 'if' not in s]
        command = 'python -m pytest -q'
    repeat = [s for s in steps if s.get('run') == command and s.get('if') == "matrix.os == 'ubuntu-latest'"]
    expected_db = ['test ! -e data/workflow_observer.db', 'test ! -e data/gateway/openworkgraph_gateway.db']
    database = [s for s in steps if s.get('if') == "matrix.os == 'ubuntu-latest'" and
                s.get('shell') == 'bash' and str(s.get('run', '')).strip().splitlines() == expected_db]
    flags = {'three_native_os_present': isinstance(os_values, list) and required_os <= set(os_values),
             'unfiltered_full_suite_step_present': bool(normal), 'linux_full_suite_repeat_present': bool(repeat),
             'linux_no_repository_database_assertion_present': bool(database)}
    if normal and repeat and database:
        flags['full_repeat_and_database_order_preserved'] = steps.index(normal[0]) < steps.index(repeat[0]) < steps.index(database[0])
    else:
        flags['full_repeat_and_database_order_preserved'] = False
    return flags


def audit(git, before, after):
    before, after = git.commit(before), git.commit(after)
    bt, at = git.tree(before), git.tree(after)
    bi, ai = workflow_inventory(git, bt), workflow_inventory(git, at)
    delta = tree.changes(bt, at)
    rows = []
    for path in sorted(bi.keys() | ai.keys()):
        old, new = bi.get(path), ai.get(path)
        if old is None or new is None:
            rows.append({'path': path, 'status': 'added' if old is None else 'removed',
                         'before_blob': old['entry'][2] if old else None, 'after_blob': new['entry'][2] if new else None,
                         'scheduling_or_cache_review': [], 'coverage_sensitive_changes': [{'path': [], 'kind': 'workflow_inventory_changed'}],
                         'changed_local_references': []})
            continue
        scheduling, residual = classify(old['document'], new['document'])
        if old['entry'][:2] != new['entry'][:2]:
            residual.append({'path': [], 'kind': 'workflow_mode_changed'})
        referenced = set(old['references']['paths']) | set(new['references']['paths'])
        related = sorted(referenced & delta.keys())
        rows.append({'path': path, 'status': 'unchanged' if old['entry'] == new['entry'] else 'modified',
                     'before_blob': old['entry'][2], 'after_blob': new['entry'][2],
                     'before_events': old['events'], 'after_events': new['events'], 'before_jobs': old['job_ids'], 'after_jobs': new['job_ids'],
                     'scheduling_or_cache_review': scheduling, 'coverage_sensitive_changes': residual,
                     'changed_local_references': related, 'before_references': old['references'], 'after_references': new['references']})
    def names(inventory):
        result = defaultdict(list)
        for path, entry in inventory.items():
            name = entry['name']
            tree.require(isinstance(name, str), 'Invalid workflow name')
            result[name].append(path)
        return dict(result)
    old_names, new_names = names(bi), names(ai)
    duplicates = sorted(name for name, paths in new_names.items() if len(paths) > 1)
    required = [{'name': name, 'before_paths': old_names.get(name, []), 'after_paths': new_names.get(name, [])}
                for name in sorted(sup.MANDATORY)]
    native_path = '.github/workflows/tests.yml'
    native_before = native_contract(bi[native_path]['document']) if native_path in bi else {}
    native_after = native_contract(ai[native_path]['document']) if native_path in ai else {}
    protected_changes = sorted(p for p in delta if p.startswith('.github/') and not WORKFLOW.fullmatch(p))
    blockers = []
    if any(r['coverage_sensitive_changes'] for r in rows):
        blockers.append('workflow_execution_or_inventory_changed')
    if any(r['changed_local_references'] for r in rows):
        blockers.append('explicit_local_workflow_dependency_changed')
    if protected_changes:
        blockers.append('other_github_configuration_changed')
    if duplicates or any(len(r['after_paths']) != 1 for r in required):
        blockers.append('required_workflow_name_missing_or_ambiguous')
    if not native_after or not all(native_after.values()):
        blockers.append('native_suite_contract_not_established')
    body = {'before': before, 'after': after, 'before_workflow_count': len(bi), 'after_workflow_count': len(ai),
            'workflow_changes': rows, 'required_workflow_names': required, 'duplicate_workflow_names': duplicates,
            'native_contract_before': native_before, 'native_contract_after': native_after,
            'other_github_changes': protected_changes, 'coverage_sensitive_blockers': blockers,
            'scheduling_or_cache_review_required': any(r['scheduling_or_cache_review'] for r in rows),
            'merge_group_present_for_required_workflows': {name: all('merge_group' in ai[p]['events'] for p in new_names[name])
                if len(new_names.get(name, [])) == 1 else False for name in sorted(sup.MANDATORY)},
            'static_workflow_execution_fields_unchanged': not any(r['coverage_sensitive_changes'] for r in rows),
            'test_coverage_equivalence_verified': False, 'branch_protection_verified': False,
            'merge_queue_migration_verified': False, 'merge_authorized': False, 'writes_performed': False}
    return sup.signed(FORMAT, body, 'contract_sha256')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', required=True)
    parser.add_argument('--before', required=True)
    parser.add_argument('--after', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args(argv)
    try:
        result = audit(tree.Git(args.repo), args.before, args.after)
        q.write_json(args.output, result)
    except (ValueError, KeyError, TypeError, OSError, ImportError, OverflowError, RecursionError, subprocess.SubprocessError) as exc:
        parser.exit(2, 'Workflow contract refused: ' + str(exc) + '\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
