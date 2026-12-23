"""Operate ordered retained cohort release histories from exact original custody."""
import argparse
from pathlib import Path

from . import task_context_ablation as ab
from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_history_operator as archive
from . import task_context_pilot_delivery_advisory_investigation_cohort as cohort
from . import task_context_pilot_delivery_advisory_investigation_cohort_operator as retained
from . import task_context_pilot_delivery_advisory_investigation_cohort_revision_operator as revisions
from . import task_context_pilot_delivery_advisory_investigation_cohort_release_history as history
from . import task_context_pilot_workspace_review as output
from . import task_context_pilot_replay as replay

require = ab.require
canonical = cohort.canonical


def release(label, declared_date, index_path, index_pin, report_path, report_pin):
    cohort.identifier(label)
    history._day(declared_date)
    return (label, declared_date, revisions.release(index_path, index_pin, report_path, report_pin))


@replay.unchanged_sources
def _sources(releases):
    require(isinstance(releases, (list, tuple)) and 2 <= len(releases) <= history.MAX_RELEASES,
            'Explicit bounded release source roster required')
    rows = []
    labels = set()
    prior = None
    for row in releases:
        require(isinstance(row, (list, tuple)) and len(row) == 3,
                'Complete release label, date and source tuple required')
        label, date, source = row
        cohort.identifier(label)
        history._day(date)
        require(label.casefold() not in labels and (prior is None or prior <= date),
                'Duplicate release label or backwards declared date')
        labels.add(label.casefold())
        prior = date
        rows.append((label, date, revisions._release(source)))
    return rows


def _values(bases, spec_path, spec_pin, releases, policy, target=None, *, additional=()):
    rows = _sources(releases)
    sources = [row[2] for row in rows]
    protected = [Path(spec_path), *(path for source in sources for path in revisions._paths(source))]
    if target is not None:
        protected.append(Path(target))
    protected.extend(Path(path) for path in additional)
    operator._separate(protected)
    require(policy in history.POLICIES, 'Unknown release history retention policy')
    spec_raw, spec = operator._canonical_file(spec_path, spec_pin, cohort.MAX_SPEC_BYTES)
    inventory = {}
    raw_indices, indices = [], []
    for source in sources:
        raw, value, found = revisions._load(spec, spec_pin, source)
        raw_indices.append(raw)
        indices.append(value)
        inventory = revisions._inventory(inventory, found)
    output.disjoint_outputs(protected, inventory)
    revisions._base_scope(bases, spec, indices)
    values, count = revisions._pass(bases, spec, indices, protected)
    reports = revisions._verify_reports(spec, spec_pin, sources, values)
    declarations = [history.release(label, date, report, source[3])
                    for (label, date, source), report in zip(rows, reports)]
    result = history.project(spec, spec_pin, declarations, policy=policy)
    require(revisions._pass(bases, spec, indices, protected) == (values, count)
            and operator._canonical_file(spec_path, spec_pin, cohort.MAX_SPEC_BYTES)[0] == spec_raw
            and all(operator._canonical_file(source[0], source[1], retained.MAX_INDEX)[0] == raw
                    for source, raw in zip(sources, raw_indices))
            and revisions._verify_reports(spec, spec_pin, sources, values) == reports,
            'Original release history source changed during inspection')
    return result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private retained release history inspection required')
    return _values(*args)


def export(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent release history preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[history.PIN] == expected, 'Original release history preview changed')
    operator._save(target, canonical(result), history.MAX_REPORT_BYTES)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True and ab.pin(args[-1]), 'Independent release history digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[history.PIN] == expected
            and batch._private_bytes(target, history.MAX_REPORT_BYTES) == canonical(result),
            'Retained release history differs from exact recomputation')
    return result


def _source_flags(p):
    archive._flags(p)
    p.add_argument('--cohort-spec', type=Path, required=True)
    p.add_argument('--cohort-spec-sha256', required=True)
    p.add_argument('--release', nargs=6, action='append', required=True, metavar='FIELD',
                   help='LABEL DATE INDEX INDEX_SHA REPORT REPORT_SHA')
    p.add_argument('--policy', choices=history.POLICIES, required=True)


def _source_args(a):
    base = archive._base(a)
    rows = _sources([release(*values) for values in a.release])
    _, spec = operator._canonical_file(a.cohort_spec, a.cohort_spec_sha256, cohort.MAX_SPEC_BYTES)
    indices = [revisions._load(spec, a.cohort_spec_sha256, source)[1]
               for _, _, source in rows]
    needed = {case['investigation_plan_sha256']
              for index in indices for case, row in zip(spec['cases'], index['cases'])
              if row['source'] is not None}
    require(not needed or needed == {base[-1]},
            'CLI supports a single original plan; use explicit multi-base Python API otherwise')
    bases = {base[-1]: base} if needed else {}
    return bases, a.cohort_spec, a.cohort_spec_sha256, rows, a.policy


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name)
        _source_flags(p)
        if name == 'preview':
            p.add_argument('--show-private-json', action='store_true')
        else:
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    try:
        args = _source_args(a)
        if a.command == 'preview':
            result = preview(*args, confirmed=True)
            if a.show_private_json:
                print(canonical(result).decode('ascii'))
                return 0
        else:
            operation = export if a.command == 'export' else verify
            result = operation(*args, a.output, a.expected_sha256, confirmed=True)
        print(result[history.PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Release history refused; inspect exact source custody and retention policy.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
