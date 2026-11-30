"""Operate retained cohort revisions without changing the frozen denominator.

Both releases are independently reproduced from original outcome, history
and investigation custody. Repeated source tuples are cached only inside
one verification pass. An exact retention policy concerns report identity,
not chronological order, a real-world effect or execution permission.
"""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_history_operator as archive
from . import task_context_pilot_delivery_advisory_investigation_cohort as cohort
from . import task_context_pilot_delivery_advisory_investigation_cohort_operator as retained
from . import task_context_pilot_delivery_advisory_investigation_cohort_revision as revision
from . import task_context_pilot_workspace_review as output

require = ab.require
canonical = cohort.canonical


def release(index, index_pin, report, report_pin):
    """An explicit retained cohort index/report tuple."""
    require(ab.pin(index_pin) and ab.pin(report_pin),
            'Independent retained cohort release pins required')
    return Path(index), index_pin, Path(report), report_pin


def _release(source):
    require(isinstance(source, (tuple, list)) and len(source) == 4,
            'Complete retained cohort release required')
    return release(*source)


def _paths(source):
    return [source[0], source[2]]


def _load(spec, spec_pin, source):
    index, index_pin, report, report_pin = source
    raw, value = operator._canonical_file(index, index_pin, retained.MAX_INDEX)
    inventory = retained._index(spec, spec_pin, value)
    return raw, value, inventory


def _inventory(before, after):
    """Shared original files may recur only in the same role and at the same pin."""
    result = dict(before)
    for path, identity in after.items():
        require(path not in result or result[path] == identity,
                'Cohort releases assign incompatible custody to the same original path')
        result[path] = identity
    operator._separate(list(result))
    return result


def _base_scope(bases, spec, indices):
    needed = {case['investigation_plan_sha256']
              for index in indices
              for case, row in zip(spec['cases'], index['cases'])
              if row['source'] is not None}
    require(isinstance(bases, dict) and set(bases) == needed
            and all(isinstance(base, (tuple, list)) and len(base) == 3 and base[-1] == pin
                    for pin, base in bases.items()),
            'Explicit original plan base required for every retained release source')


def _pass(bases, spec, indices, protected):
    cache = {}
    releases = []
    for index in indices:
        values = {}
        for case, row in zip(spec['cases'], index['cases']):
            source = row['source']
            if source is None:
                continue
            plan_pin = case['investigation_plan_sha256']
            key = retained._cache_key(plan_pin, source)
            if key not in cache:
                cache[key] = retained._recompute(bases[plan_pin], source, protected)
            values[case['case_id']] = cache[key], source['outcome_report_sha256']
        releases.append(values)
    return releases, len(cache)


def _verify_reports(spec, spec_pin, sources, values):
    reports = []
    for source, mapping in zip(sources, values):
        result = cohort.project(spec, spec_pin, mapping)
        require(result[cohort.PIN] == source[3]
                and batch._private_bytes(source[2], cohort.MAX_REPORT_BYTES) == canonical(result),
                'Retained cohort release differs from exact original recomputation')
        reports.append(result)
    return reports


def _values(bases, spec_path, spec_pin, previous, current, policy, target=None):
    before, after = _release(previous), _release(current)
    protected = [Path(spec_path), *_paths(before), *_paths(after)]
    if target is not None:
        protected.append(Path(target))
    operator._separate(protected)
    require(policy in revision.POLICIES, 'Unknown cohort revision policy')
    spec_raw, spec = operator._canonical_file(spec_path, spec_pin, cohort.MAX_SPEC_BYTES)
    before_raw, before_index, before_inventory = _load(spec, spec_pin, before)
    after_raw, after_index, after_inventory = _load(spec, spec_pin, after)
    inventory = _inventory(before_inventory, after_inventory)
    output.disjoint_outputs(protected, inventory)
    indices = (before_index, after_index)
    sources = (before, after)
    _base_scope(bases, spec, indices)
    values, count = _pass(bases, spec, indices, protected)
    old, new = _verify_reports(spec, spec_pin, sources, values)
    result = revision.compare(spec, spec_pin, old, before[3], new, after[3], policy=policy)
    # A second source pass is independent of the first cache.
    require(_pass(bases, spec, indices, protected) == (values, count)
            and operator._canonical_file(spec_path, spec_pin, cohort.MAX_SPEC_BYTES)[0] == spec_raw
            and operator._canonical_file(before[0], before[1], retained.MAX_INDEX)[0] == before_raw
            and operator._canonical_file(after[0], after[1], retained.MAX_INDEX)[0] == after_raw
            and _verify_reports(spec, spec_pin, sources, values) == [old, new],
            'Original retained cohort releases changed during comparison')
    return result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private retained cohort revision required')
    return _values(*args)


def export(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent cohort revision preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[revision.PIN] == expected, 'Original cohort revision preview changed')
    operator._save(target, canonical(result), cohort.MAX_REPORT_BYTES)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent cohort revision report digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[revision.PIN] == expected
            and batch._private_bytes(target, cohort.MAX_REPORT_BYTES) == canonical(result),
            'Retained cohort revision differs from exact recomputation')
    return result


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name)
        archive._flags(p)
        p.add_argument('--cohort-spec', type=Path, required=True)
        p.add_argument('--cohort-spec-sha256', required=True)
        for side in ('previous', 'current'):
            for field in ('index', 'report'):
                p.add_argument('--' + side + '-' + field, type=Path, required=True)
                p.add_argument('--' + side + '-' + field + '-sha256', required=True)
        p.add_argument('--policy', choices=revision.POLICIES, required=True)
        if name == 'preview':
            p.add_argument('--show-private-json', action='store_true')
        else:
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def _side(a, name):
    return release(*(getattr(a, name + '_' + field) for field in (
        'index', 'index_sha256', 'report', 'report_sha256')))


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        base = archive._base(a)
        before, after = _side(a, 'previous'), _side(a, 'current')
        _, spec = operator._canonical_file(a.cohort_spec, a.cohort_spec_sha256, cohort.MAX_SPEC_BYTES)
        indices = [_load(spec, a.cohort_spec_sha256, source)[1] for source in (before, after)]
        needed = {case['investigation_plan_sha256']
                  for index in indices for case, row in zip(spec['cases'], index['cases'])
                  if row['source'] is not None}
        require(not needed or needed == {base[-1]},
                'CLI supports a single original plan; use explicit multi-base Python API otherwise')
        bases = {base[-1]: base} if needed else {}
        args = (bases, a.cohort_spec, a.cohort_spec_sha256, before, after, a.policy)
        if a.command == 'preview':
            result = preview(*args, confirmed=True)
            if a.show_private_json:
                print(canonical(result).decode('ascii'))
                return 0
        else:
            operation = export if a.command == 'export' else verify
            result = operation(*args, a.output, a.expected_sha256, confirmed=True)
        print(result[revision.PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Cohort revision refused; inspect exact frozen release custody and policy.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
