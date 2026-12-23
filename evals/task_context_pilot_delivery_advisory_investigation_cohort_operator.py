"""Operate frozen matched cohorts using exact retained outcome source custody.

Every retained source is independently recomputed, with explicit missing
case declarations. Paths are private. The CLI handles one original plan;
the Python API accepts a mapping of exact plan pins to original bases.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_collector as collector
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_comparison as comparison
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_history_operator as archive
from . import task_context_pilot_delivery_advisory_investigation_outcome as outcome
from . import task_context_pilot_delivery_advisory_investigation_outcome_operator as matched
from . import task_context_pilot_delivery_advisory_investigation_cohort as cohort
from . import task_context_pilot_workspace_review as output

INDEX = 'openworkgraph.delivery-advisory-investigation-cohort-index.v1'
MAX_INDEX = 512 * 1024
SOURCE_FIELDS = ('baseline_index', 'baseline_index_sha256',
                 'baseline_report', 'baseline_report_sha256',
                 'extended_index', 'extended_index_sha256',
                 'extended_report', 'extended_report_sha256',
                 'protocol', 'protocol_sha256', 'outcome_report', 'outcome_report_sha256')
ROLES = ('history_index', 'history_report', 'history_index', 'history_report',
         'protocol', 'outcome_report')
require = ab.require
canonical = cohort.canonical


def source_entry(baseline, extended, protocol_path, protocol_pin, outcome_path, outcome_pin):
    require(len(baseline) == len(extended) == 4, 'Complete retained history source tuples required')
    fields = (*baseline, *extended, protocol_path, protocol_pin, outcome_path, outcome_pin)
    return _source(fields)


def _source(fields):
    require(len(fields) == len(SOURCE_FIELDS), 'Complete retained matched outcome custody required')
    result = {}
    for key, value in zip(SOURCE_FIELDS, fields):
        if key.endswith('_sha256'):
            require(ab.pin(value), 'Independent retained matched source digest required')
            result[key] = value
        else:
            result[key] = str(comparison._path(str(value)))
    return result


def entry(case_id, source=None):
    cohort.identifier(case_id)
    if source is not None:
        cohort.exact(source, SOURCE_FIELDS)
        source = _source([source[key] for key in SOURCE_FIELDS])
    return {'case_id': case_id, 'source': source}


def _register(inventory, path, role, pin):
    path = comparison._path(path)
    identity = (role, pin)
    require(path not in inventory or inventory[path] == identity,
            'One retained cohort path has incompatible roles or pins')
    inventory[path] = identity


def _index(spec, spec_pin, value):
    cohort.validate(spec)
    cohort.exact(value, ('format', 'cohort_specification_bytes_sha256', 'cases'))
    require(ab.pin(spec_pin) and value['format'] == INDEX
            and value['cohort_specification_bytes_sha256'] == spec_pin
            and isinstance(value['cases'], list)
            and len(value['cases']) == len(spec['cases']),
            'Every frozen cohort case requires an explicit source or missing declaration')
    inventory = {}
    for original, row in zip(spec['cases'], value['cases']):
        cohort.exact(row, ('case_id', 'source'))
        require(row['case_id'] == original['case_id']
                and row == entry(row['case_id'], row['source']),
                'Frozen cohort source order or identity differs')
        source = row['source']
        if source is None:
            continue
        require(source['protocol_sha256'] == original['protocol_bytes_sha256'],
                'Retained outcome source protocol differs from frozen roster')
        paths = []
        for i, role in enumerate(ROLES):
            path, pin = (source[key] for key in SOURCE_FIELDS[2 * i:2 * i + 2])
            _register(inventory, path, role, pin)
            paths.append(path)
        operator._separate(paths)
    operator._separate(list(inventory))
    require(len(canonical(value)) <= MAX_INDEX, 'Retained cohort source index exceeds byte budget')
    return inventory


def source_index(spec, spec_pin, rows):
    value = {'format': INDEX, 'cohort_specification_bytes_sha256': spec_pin,
             'cases': list(rows)}
    _index(spec, spec_pin, value)
    return value


def _base_scope(bases, spec, rows):
    expected = {case['investigation_plan_sha256']
                for case, row in zip(spec['cases'], rows) if row['source'] is not None}
    require(isinstance(bases, dict) and set(bases) == expected
            and all(isinstance(base, (tuple, list)) and len(base) == 3 and base[-1] == pin
                    for pin, base in bases.items()),
            'Explicit original plan base required for every retained outcome plan')


def _cache_key(plan_pin, source):
    return plan_pin, tuple(source[key] for key in SOURCE_FIELDS)


def _recompute(base, source, additional):
    baseline = tuple(source[key] for key in SOURCE_FIELDS[:4])
    extended = tuple(source[key] for key in SOURCE_FIELDS[4:8])
    protocol_path, protocol_pin, retained_path, retained_pin = (
        source[key] for key in SOURCE_FIELDS[8:])
    # All extra paths pass through the original source custody boundary checks.
    result = matched._values(base, baseline, extended, protocol_path, protocol_pin,
                             target=retained_path, additional=additional)
    require(result[outcome.PIN] == retained_pin
            and batch._private_bytes(retained_path, outcome.MAX_REPORT) == canonical(result),
            'Retained cohort outcome report differs from exact original recomputation')
    return result


def _retained(bases, spec, rows, additional):
    cache = {}
    results = {}
    for case, row in zip(spec['cases'], rows):
        source = row['source']
        if source is None:
            continue
        plan_pin = case['investigation_plan_sha256']
        key = _cache_key(plan_pin, source)
        if key not in cache:
            cache[key] = _recompute(bases[plan_pin], source, additional)
        results[case['case_id']] = cache[key], source['outcome_report_sha256']
    return results, len(cache)


def _load(spec_path, spec_pin, index_path, index_pin, target=None):
    protected = [Path(spec_path), Path(index_path)]
    if target is not None:
        protected.append(Path(target))
    operator._separate(protected)
    spec_raw, spec = operator._canonical_file(spec_path, spec_pin, cohort.MAX_SPEC_BYTES)
    index_raw, value = operator._canonical_file(index_path, index_pin, MAX_INDEX)
    inventory = _index(spec, spec_pin, value)
    output.disjoint_outputs(protected, inventory)
    return spec_raw, spec, index_raw, value, protected


def _values(bases, spec_path, spec_pin, index_path, index_pin, target=None):
    spec_raw, spec, index_raw, value, protected = _load(spec_path, spec_pin, index_path, index_pin, target)
    rows = value['cases']
    _base_scope(bases, spec, rows)
    # Verify a shared outcome only once per pass, not once per selected criterion.
    retained, unique = _retained(bases, spec, rows, protected)
    report = cohort.project(spec, spec_pin, retained)
    require(_retained(bases, spec, rows, protected) == (retained, unique)
            and operator._canonical_file(spec_path, spec_pin, cohort.MAX_SPEC_BYTES)[0] == spec_raw
            and operator._canonical_file(index_path, index_pin, MAX_INDEX)[0] == index_raw,
            'Original retained cohort source changed during inspection')
    return report


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private retained cohort inspection required')
    return _values(*args)


def export(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent cohort preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[cohort.PIN] == expected, 'Original cohort preview changed')
    operator._save(target, canonical(result), cohort.MAX_REPORT_BYTES)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent cohort report digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[cohort.PIN] == expected
            and batch._private_bytes(target, cohort.MAX_REPORT_BYTES) == canonical(result),
            'Retained cohort differs from exact source recomputation')
    return result


def _index_values(spec_path, spec_pin, rows, target=None):
    raw, spec = operator._canonical_file(spec_path, spec_pin, cohort.MAX_SPEC_BYTES)
    value = source_index(spec, spec_pin, rows)
    inventory = _index(spec, spec_pin, value)
    paths = [Path(spec_path), *((Path(target),) if target is not None else ())]
    operator._separate(paths)
    output.disjoint_outputs(paths, inventory)
    require(operator._canonical_file(spec_path, spec_pin, cohort.MAX_SPEC_BYTES)[0] == raw,
            'Frozen cohort specification changed during index authoring')
    return canonical(value)


def preview_index(spec_path, spec_pin, rows, *, confirmed=False):
    require(confirmed is True, 'Explicit private cohort source index authoring required')
    return collector.sha(_index_values(spec_path, spec_pin, rows))


def export_index(spec_path, spec_pin, rows, target, expected, *, confirmed=False):
    require(confirmed is True and ab.pin(expected), 'Independent cohort index preview required')
    raw = _index_values(spec_path, spec_pin, rows, target)
    require(collector.sha(raw) == expected, 'Original cohort index preview changed')
    operator._save(target, raw, MAX_INDEX)
    return expected


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview-index', 'export-index', 'preview', 'export', 'verify'):
        p = sub.add_parser(name)
        p.add_argument('--cohort-spec', type=Path, required=True)
        p.add_argument('--cohort-spec-sha256', required=True)
        if name.endswith('-index'):
            p.add_argument('--case-source', nargs=13, action='append', required=True,
                           metavar='FIELD', help='CASE and twelve source path/pin fields, or twelve - markers')
            p.add_argument('--confirm-local', action='store_true', required=True)
        else:
            archive._flags(p)
            p.add_argument('--cohort-index', type=Path, required=True)
            p.add_argument('--cohort-index-sha256', required=True)
        if name == 'preview':
            p.add_argument('--show-private-json', action='store_true')
        elif not name.startswith('preview'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def _cli_entry(values):
    case_id, *fields = values
    if all(value == '-' for value in fields):
        return entry(case_id)
    require(all(value != '-' for value in fields), 'Use complete source fields or all absent markers')
    return entry(case_id, _source(fields))


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        if a.command.endswith('-index'):
            params = (a.cohort_spec, a.cohort_spec_sha256, [_cli_entry(row) for row in a.case_source])
            if a.command == 'preview-index':
                digest = preview_index(*params, confirmed=True)
            else:
                digest = export_index(*params, a.output, a.expected_sha256, confirmed=True)
        else:
            base = archive._base(a)
            _, spec = operator._canonical_file(a.cohort_spec, a.cohort_spec_sha256, cohort.MAX_SPEC_BYTES)
            _, index = operator._canonical_file(a.cohort_index, a.cohort_index_sha256, MAX_INDEX)
            _index(spec, a.cohort_spec_sha256, index)
            needed = {case['investigation_plan_sha256']
                      for case, row in zip(spec['cases'], index['cases']) if row['source'] is not None}
            require(not needed or needed == {base[-1]},
                    'CLI supports a single original plan; use explicit multi-base Python API otherwise')
            bases = {base[-1]: base} if needed else {}
            params = (bases, a.cohort_spec, a.cohort_spec_sha256, a.cohort_index, a.cohort_index_sha256)
            if a.command == 'preview':
                result = preview(*params, confirmed=True)
                if a.show_private_json:
                    print(canonical(result).decode('ascii'))
                    return 0
            else:
                operation = export if a.command == 'export' else verify
                result = operation(*params, a.output, a.expected_sha256, confirmed=True)
            digest = result[cohort.PIN]
        print(digest)
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Cohort refused; inspect exact original frozen roster and source custody.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
