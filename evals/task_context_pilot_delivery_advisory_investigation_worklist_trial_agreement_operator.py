"""Reproduce descriptive agreement between separately retained human declarations.

Every declaration binds the same exact label-masked review preparation. This
offline operator reproduces the original selected sources, not reviewer identity
or independence. No majority vote, consensus label or approval is produced.
"""
import argparse
from copy import deepcopy
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_lineage_scope as scope
from . import task_context_pilot_delivery_advisory_investigation_worklist_trial_adjudication_operator as retained
from . import task_context_pilot_delivery_advisory_trial_adjudication as review
from . import task_context_pilot_delivery_advisory_trial_agreement as agree
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

INDEX = 'openworkgraph.delivery-advisory-trial-review-agreement-index.v1'
MAX_INDEX_BYTES = 64 * 1024
require = agree.require
canonical = agree.canonical


def index(preparation_pin, declarations):
    value = {'format': INDEX, 'preparation_sha256': preparation_pin,
             'declarations': deepcopy(list(declarations))}
    _index(value, preparation_pin)
    return value


def _index(value, expected):
    matrix.exact(value, ('format', 'preparation_sha256', 'declarations'))
    require(value['format'] == INDEX and matrix.pin(expected) and value['preparation_sha256'] == expected,
            'Explicit reviewer roster must bind the exact original preparation')
    rows = value['declarations']
    require(isinstance(rows, list) and 2 <= len(rows) <= agree.MAX_REVIEWERS,
            'Explicit bounded population of separate declarations required')
    paths = []
    for row in rows:
        scope._pair(row)
        path = Path(row['path'])
        require(path.resolve() == path and not path.is_symlink(),
                'Canonical private declaration path required')
        paths.append(path)
    operator._separate(paths)
    require(len({row['sha256'] for row in rows}) == len(rows)
            and len(canonical(value)) <= MAX_INDEX_BYTES,
            'Separate declaration digests and bounded private reviewer roster required')
    return paths


def _pass(source, selection_path, selection_pin, root, preparation_pin, roster, protected):
    declarations = []
    raw_values = []
    for row in roster['declarations']:
        raw, value = operator._canonical_file(Path(row['path']), row['sha256'], review.MAX_DECLARATION_BYTES)
        declarations.append(agree.source(value, row['sha256']))
        raw_values.append(raw)
    material, packet, custody, receipt = retained._retained(
        source, selection_path, selection_pin, root, preparation_pin, protected)
    result = agree.project(*material, packet, custody, custody[review.CUSTODY_PIN], declarations)
    require(all(batch._private_bytes(Path(row['path']), review.MAX_DECLARATION_BYTES) == raw
                for row, raw in zip(roster['declarations'], raw_values)),
            'Original reviewer declarations changed during common preparation reproduction')
    return result


def _values(source, selection_path, selection_pin, root, preparation_pin,
            index_path, index_pin, target=None, additional=()):
    raw, roster = operator._canonical_file(index_path, index_pin, MAX_INDEX_BYTES)
    paths = _index(roster, preparation_pin)
    protected = (Path(index_path), *paths, *((Path(target),) if target is not None else ()),
                 *(Path(path) for path in additional))
    operator._separate([Path(selection_path), Path(root), *protected])
    args = (source, selection_path, selection_pin, root, preparation_pin, roster, protected)
    result = _pass(*args)
    require(_pass(*args) == result and operator._canonical_file(index_path, index_pin, MAX_INDEX_BYTES)[0] == raw,
            'Original reviewer roster or retained source changed during agreement inspection')
    return result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private multi-reviewer comparison required')
    return _values(*args)


def export(*args, confirmed=False):
    require(confirmed is True and matrix.pin(args[-1]), 'Independent reviewer agreement preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[agree.PIN] == expected, 'Original reviewer agreement preview changed')
    operator._save(target, canonical(result), agree.MAX_REPORT_BYTES)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True and matrix.pin(args[-1]), 'Independent retained reviewer agreement digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[agree.PIN] == expected
            and batch._private_bytes(target, agree.MAX_REPORT_BYTES) == canonical(result),
            'Retained reviewer agreement differs from exact original sources')
    return result


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        for flag in ('source-index', 'specification', 'attempt-index', 'trial-report',
                     'selection', 'preparation-root', 'reviewer-index'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    return parser


def main(argv=None):
    parser = _parser()
    a = parser.parse_args(argv)
    source = (a.source_index, a.source_index_sha256, a.specification, a.specification_sha256,
              a.attempt_index, a.attempt_index_sha256, a.trial_report, a.trial_report_sha256)
    args = (source, a.selection, a.selection_sha256, a.preparation_root, a.preparation_root_sha256,
            a.reviewer_index, a.reviewer_index_sha256)
    try:
        if a.operation == 'preview':
            result = preview(*args, confirmed=True)
        else:
            action = export if a.operation == 'export' else verify
            result = action(*args, a.output, a.expected_sha256, confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[agree.PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Reviewer agreement refused; inspect exact shared preparation and reviewer roster.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
