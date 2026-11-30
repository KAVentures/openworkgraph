"""Operate immutable investigation evidence and local acceptance histories.

An explicit private index retains every ordered snapshot. All source
reports are independently reproduced from their original declarations
and artifact bytes. Repeated exact sources are reused only within a
single verification pass and rechecked in a second pass.
"""
import argparse
from copy import deepcopy
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_comparison as comparison
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_plan as planning
from . import task_context_pilot_delivery_advisory_investigation_evidence as intake
from . import task_context_pilot_delivery_advisory_investigation_acceptance as acceptance
from . import task_context_pilot_delivery_advisory_investigation_history as history
from . import task_context_pilot_workspace_review as output

INDEX = 'openworkgraph.delivery-advisory-investigation-history-index.v1'
MAX_INDEX = 512 * 1024
MAX_REPORT = 16 * 1024 * 1024
MAX_PATHS = history.MAX_SNAPSHOTS * (operator.MAX_FILES + 5)
require = ab.require
canonical = history.canonical
EVIDENCE_FIELDS = ('declaration', 'declaration_sha256', 'artifact_index', 'artifact_index_sha256',
                   'report', 'report_sha256')
ACCEPTANCE_FIELDS = ('declaration', 'declaration_sha256', 'report', 'report_sha256')


def _source_entry(fields, paths_and_pins):
    require(len(fields) == len(paths_and_pins), 'Explicit retained investigation custody required')
    result = {}
    for key, value in zip(fields, paths_and_pins):
        if key.endswith('_sha256'):
            require(ab.pin(value), 'Independent retained digest required')
            result[key] = value
        else:
            result[key] = str(comparison._path(str(value)))
    return result


def evidence_entry(declaration, declaration_pin, index, index_pin, report, report_pin):
    return _source_entry(EVIDENCE_FIELDS, (declaration, declaration_pin, index, index_pin, report, report_pin))


def acceptance_entry(declaration, declaration_pin, report, report_pin):
    return _source_entry(ACCEPTANCE_FIELDS, (declaration, declaration_pin, report, report_pin))


def entry(snapshot_id, declared_date, evidence=None, acceptance=None):
    planning.identifier(snapshot_id)
    planning.day(declared_date)
    require(evidence is not None or acceptance is None,
            'Acceptance snapshot requires retained evidence')
    if evidence is not None:
        planning.exact(evidence, EVIDENCE_FIELDS)
        evidence = _source_entry(EVIDENCE_FIELDS, [evidence[key] for key in EVIDENCE_FIELDS])
    if acceptance is not None:
        planning.exact(acceptance, ACCEPTANCE_FIELDS)
        acceptance = _source_entry(ACCEPTANCE_FIELDS, [acceptance[key] for key in ACCEPTANCE_FIELDS])
    return {'snapshot_id': snapshot_id, 'declared_date': declared_date,
            'evidence': evidence, 'acceptance': acceptance}


def _register(inventory, path, role, pin):
    """Allow repeated identical source references, never incompatible aliases."""
    path = comparison._path(path)
    identity = (role, pin)
    require(path not in inventory or inventory[path] == identity,
            'One retained path has incompatible snapshot roles or pins')
    inventory[path] = identity
    return path


def _validate(plan_pin, value):
    planning.exact(value, ('format', 'investigation_plan_sha256', 'snapshots'))
    require(ab.pin(plan_pin) and value['format'] == INDEX
            and value['investigation_plan_sha256'] == plan_pin
            and isinstance(value['snapshots'], list)
            and 2 <= len(value['snapshots']) <= history.MAX_SNAPSHOTS,
            'Explicit bounded investigation history index required')
    previous = None
    ids, inventory = set(), {}
    for row in value['snapshots']:
        planning.exact(row, ('snapshot_id', 'declared_date', 'evidence', 'acceptance'))
        require(row == entry(row['snapshot_id'], row['declared_date'], row['evidence'], row['acceptance']),
                'Noncanonical retained snapshot source entry')
        name = row['snapshot_id'].casefold()
        require(name not in ids and (previous is None or row['declared_date'] >= previous),
                'Duplicate snapshot label or backwards declared snapshot date')
        ids.add(name)
        previous = row['declared_date']
        for stage, source in (('evidence', row['evidence']), ('acceptance', row['acceptance'])):
            if source is not None:
                for key in source:
                    if not key.endswith('_sha256'):
                        _register(inventory, source[key], stage + ':' + key, source[key + '_sha256'])
    require(len(inventory) <= MAX_PATHS, 'History source path population exceeds bound')
    operator._separate(list(inventory))
    return value['snapshots'], inventory


def index(plan_pin, snapshots):
    value = {'format': INDEX, 'investigation_plan_sha256': plan_pin,
             'snapshots': deepcopy(list(snapshots))}
    _validate(plan_pin, value)
    require(len(canonical(value)) <= MAX_INDEX, 'Investigation history index exceeds byte budget')
    return value


def _artifact_inventory(rows, plan_pin, inventory):
    """Read independently pinned evidence slot/index declarations before reports."""
    processed = set()
    for row in rows:
        source = row['evidence']
        if source is None:
            continue
        identity = tuple(source[key] for key in EVIDENCE_FIELDS)
        if identity in processed:
            continue
        processed.add(identity)
        _, declaration = operator._canonical_file(source['declaration'], source['declaration_sha256'],
                                                   intake.MAX_DECLARATION)
        _, index_value = operator._canonical_file(source['artifact_index'], source['artifact_index_sha256'],
                                                   operator.MAX_INDEX)
        indexed, paths = operator._index(index_value, plan_pin, source['declaration_sha256'])
        slots = {}
        for task in declaration['tasks']:
            for artifact in task['artifacts']:
                if artifact['state'] == 'retained':
                    key = (task['task_id'], artifact['artifact_id'])
                    require(key not in slots and ab.pin(artifact['bytes_sha256']),
                            'Invalid repeated retained artifact slot')
                    slots[key] = artifact
        require(set(slots) == {(row['task_id'], row['artifact_id']) for row in indexed},
                'History artifact index must contain exactly retained slots')
        for item, path in zip(indexed, paths):
            key = (item['task_id'], item['artifact_id'])
            _register(inventory, str(path), ('artifact', *key), slots[key]['bytes_sha256'])
    require(len(inventory) <= MAX_PATHS, 'History source path population exceeds bound')
    operator._separate(list(inventory))
    return inventory


def _evidence_args(base, source):
    return (*base, Path(source['declaration']), source['declaration_sha256'],
            Path(source['artifact_index']), source['artifact_index_sha256'])


def _registered(inventory, path, role, pin):
    canonical_path = comparison._path(str(path))
    require(inventory.get(canonical_path) == (role, pin),
            'History source differs from independently checked path inventory')


def _evidence_pass(plan, plan_pin, source, inventory):
    declaration, declaration_pin = source['declaration'], source['declaration_sha256']
    index, index_pin = source['artifact_index'], source['artifact_index_sha256']
    _registered(inventory, declaration, 'evidence:declaration', declaration_pin)
    _registered(inventory, index, 'evidence:artifact_index', index_pin)
    _registered(inventory, source['report'], 'evidence:report', source['report_sha256'])
    raw, value = operator._canonical_file(declaration, declaration_pin, intake.MAX_DECLARATION)
    index_raw, index_value = operator._canonical_file(index, index_pin, operator.MAX_INDEX)
    rows, paths = operator._index(index_value, plan_pin, declaration_pin)
    slots = {(row['task_id'], slot['artifact_id']): slot
             for row in value['tasks'] for slot in row['artifacts'] if slot['state'] == 'retained'}
    for row, path in zip(rows, paths):
        key = (row['task_id'], row['artifact_id'])
        require(key in slots, 'History artifact slot differs from checked inventory')
        _registered(inventory, path, ('artifact', *key), slots[key]['bytes_sha256'])
    result = operator._evidence_from_verified_plan(
        plan, plan_pin, declaration, declaration_pin, index, index_pin,
        raw, value, index_raw, rows, paths)
    return operator._report(source['report'], source['report_sha256'], result, intake.PIN)


def _acceptance_pass(plan, plan_pin, evidence, evidence_pin, source, inventory):
    declaration, declaration_pin = source['declaration'], source['declaration_sha256']
    _registered(inventory, declaration, 'acceptance:declaration', declaration_pin)
    _registered(inventory, source['report'], 'acceptance:report', source['report_sha256'])
    result = operator._acceptance_from_verified_evidence(
        plan, plan_pin, evidence, evidence_pin, declaration, declaration_pin)
    return operator._report(source['report'], source['report_sha256'], result, acceptance.PIN)


def _read_pass(plan, plan_pin, rows, inventory):
    """Reuse one independently reproduced plan within an exact bounded read pass."""
    evidence_cache = {}
    decision_cache = {}
    snapshots = []
    for row in rows:
        source, decision_source = row['evidence'], row['acceptance']
        observed = decision = evidence_pin = decision_pin = None
        if source is not None:
            key = tuple(source[name] for name in EVIDENCE_FIELDS)
            evidence_pin = source['report_sha256']
            if key not in evidence_cache:
                evidence_cache[key] = _evidence_pass(plan, plan_pin, source, inventory)
            observed = evidence_cache[key]
        if decision_source is not None:
            decision_key = (key, tuple(decision_source[name] for name in ACCEPTANCE_FIELDS))
            decision_pin = decision_source['report_sha256']
            if decision_key not in decision_cache:
                decision_cache[decision_key] = _acceptance_pass(
                    plan, plan_pin, observed, evidence_pin, decision_source, inventory)
            decision = decision_cache[decision_key]
        snapshots.append(history.snapshot(row['snapshot_id'], row['declared_date'],
                                          observed, evidence_pin, decision, decision_pin))
    return snapshots


def _values(base, value, index_path=None, target=None):
    require(len(base) == 3, 'Original retained investigation plan custody required')
    plan_args, plan_path, plan_pin = base
    rows, inventory = _validate(plan_pin, value)
    inventory = _artifact_inventory(rows, plan_pin, inventory)
    protected = [*operator._human_paths(plan_args[0], plan_args[1]), plan_args[3], plan_path]
    operator._separate(protected)
    output.disjoint_outputs(list(inventory), protected)
    if index_path is not None:
        output.disjoint_outputs([index_path], [*protected, *inventory])
    if target is not None:
        output.disjoint_outputs([target], [*protected, *inventory,
                                          *((index_path,) if index_path is not None else ())])
    candidates = [*inventory]
    if index_path is not None:
        candidates.append(index_path)
    if target is not None:
        candidates.append(target)
    candidate_set = output.OutputTargets(*candidates) if candidates else None
    plan = operator._plan_retained(*base, target=candidate_set)
    snapshots = _read_pass(plan, plan_pin, rows, inventory)
    result = history.project(plan, plan_pin, snapshots)
    require(len(canonical(result)) <= MAX_REPORT, 'Retained investigation history exceeds byte budget')
    _, check_inventory = _validate(plan_pin, value)
    require(_artifact_inventory(rows, plan_pin, check_inventory) == inventory,
            'Original retained investigation history inventory changed during inspection')
    checked_plan = operator._plan_retained(*base, target=candidate_set)
    require(checked_plan == plan
            and _read_pass(checked_plan, plan_pin, rows, check_inventory) == snapshots,
            'Original retained investigation history changed during inspection')
    return result


def preview_index(base, snapshots, *, confirmed=False):
    require(confirmed is True, 'Explicit private history index authoring required')
    value = index(base[-1], snapshots)
    _values(base, value)
    return collector.sha(canonical(value))


def export_index(base, snapshots, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent history index preview required')
    value = index(base[-1], snapshots)
    target = Path(target)
    _values(base, value, target=target)
    raw = canonical(value)
    require(collector.sha(raw) == expected, 'Original history index preview changed')
    operator._save(target, raw, MAX_INDEX)
    return expected


def _retained(base, index_path, index_pin, target=None):
    raw, value = operator._canonical_file(index_path, index_pin, MAX_INDEX)
    result = _values(base, value, index_path, target)
    require(operator._canonical_file(index_path, index_pin, MAX_INDEX)[0] == raw,
            'Original history index changed during inspection')
    return result


def preview(base, index_path, index_pin, *, confirmed=False):
    require(confirmed is True, 'Explicit private history inspection required')
    return _retained(base, index_path, index_pin)


def export(base, index_path, index_pin, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent history preview required')
    result = _retained(base, index_path, index_pin, Path(target))
    require(result[history.PIN] == expected, 'Original history preview changed')
    operator._save(target, canonical(result), MAX_REPORT)
    return result


def verify(base, index_path, index_pin, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent history report digest required')
    result = _retained(base, index_path, index_pin, Path(target))
    require(result[history.PIN] == expected
            and batch._private_bytes(target, MAX_REPORT) == canonical(result),
            'Retained history report differs from exact recomputation')
    return result


def _base(a):
    return (operator._args(a, 'plan', False), a.investigation_plan_report,
            a.investigation_plan_report_sha256)


def _flags(p):
    operator._flags(p, 'plan', False)
    p.add_argument('--investigation-plan-report', type=Path, required=True)
    p.add_argument('--investigation-plan-report-sha256', required=True)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview-index', 'export-index', 'preview', 'export', 'verify'):
        p = sub.add_parser(name)
        _flags(p)
        if name.endswith('-index'):
            p.add_argument('--snapshot', nargs=12, action='append', required=True,
                           metavar='FIELD',
                           help='ID DATE EV_DECL EV_DECL_PIN ART_INDEX ART_PIN EV_REPORT EV_PIN '
                                'ACCEPT_DECL ACCEPT_DECL_PIN ACCEPT_REPORT ACCEPT_PIN; use - for all absent fields')
        else:
            p.add_argument('--history-index', type=Path, required=True)
            p.add_argument('--history-index-sha256', required=True)
        if name.startswith('preview'):
            p.add_argument('--show-private-json', action='store_true')
        else:
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def _optional_entry(values, build):
    if all(value == '-' for value in values):
        return None
    require(all(value != '-' for value in values), 'Use complete source tuple or all absent markers')
    return build(*values)


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        base = _base(a)
        if a.command.endswith('-index'):
            snapshots = [entry(values[0], values[1],
                               _optional_entry(values[2:8], evidence_entry),
                               _optional_entry(values[8:12], acceptance_entry))
                         for values in a.snapshot]
            if a.command == 'preview-index':
                digest = preview_index(base, snapshots, confirmed=True)
                result = index(base[-1], snapshots)
            else:
                digest = export_index(base, snapshots, a.output, a.expected_sha256, confirmed=True)
        else:
            params = (base, a.history_index, a.history_index_sha256)
            if a.command == 'preview':
                result = preview(*params, confirmed=True)
            else:
                operation = export if a.command == 'export' else verify
                result = operation(*params, a.output, a.expected_sha256, confirmed=True)
            digest = result[history.PIN]
        if a.command.startswith('preview') and a.show_private_json:
            print(canonical(result).decode('ascii'))
        else:
            print(digest)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'History refused; inspect exact source, snapshot declarations and independent pins.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
