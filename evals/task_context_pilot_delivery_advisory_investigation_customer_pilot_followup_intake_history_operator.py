"""Reproduce exact candidate intake history from retained local return indexes."""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_exchange_operator as exchangeop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_intake_operator as intakeop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_inspect_operator as inspector
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_intake as intake
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_intake_history as history
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix
from . import task_context_pilot_replay as replay

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-followup-intake-history-index.v1'
INDEX_LIMIT = 128 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _binding(row):
    matrix.exact(row, ('return_index_path', 'return_index_bytes_sha256', 'inspection_date',
                       'intake_package_sha256'))
    raw = row['return_index_path']
    require(isinstance(raw, str) and 1 <= len(raw) <= 4096 and Path(raw).is_absolute()
            and matrix.pin(row['return_index_bytes_sha256']) and matrix.pin(row['intake_package_sha256']),
            'Exact original candidate intake binding required')
    review._date(row['inspection_date'])
    return Path(raw), row['return_index_bytes_sha256'], row['inspection_date']


def specification(selection_pin, rows):
    value = {'format': SPEC, 'selection_sha256': selection_pin, 'intakes': list(rows)}
    _index(value, digest(value), selection_pin)
    return value


def _index(value, expected, selection_pin):
    matrix.exact(value, ('format', 'selection_sha256', 'intakes'))
    require(value['format'] == SPEC and value['selection_sha256'] == selection_pin
            and matrix.pin(selection_pin) and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= INDEX_LIMIT, 'Independent exact intake history index required')
    rows = value['intakes']
    require(isinstance(rows, list) and 2 <= len(rows) <= history.MAX_SNAPSHOTS
            and len({row['intake_package_sha256'] for row in rows}) == len(rows),
            'Distinct ordered candidate intake population required')
    return [_binding(row) for row in rows]


def _snapshot(base, row, args, protected):
    index_path, index_pin, day = args
    raw, index = source._read_canonical(index_path, index_pin, intakeop.INDEX_LIMIT)
    roots = intakeop._index(index, index_pin, base[-1])
    operator._separate([*protected, index_path, *roots.values()])
    files, receipt = intakeop._material(*base, index_path, index_pin, day)
    require(receipt[intakeop.PIN] == row['intake_package_sha256'],
            'Original candidate intake package preview changed')
    report = inspector._json(files[intakeop.REPORT], intake.MAX_BYTES)
    candidate = inspector._json(files[intakeop.REVIEW], review.MAX_BYTES)
    return report, report[intake.PIN], candidate, candidate[review.PIN]


@replay.unchanged_sources
def _material(base, rows, bindings, protected):
    value, original, selection, plan = exchangeop._material(*base, extras=protected)
    snapshots = [_snapshot(base, row, args, protected) for row, args in zip(rows, bindings)]
    result = history.project(value, base[2], original, base[3][-1], selection, base[-1], snapshots)
    require(exchangeop._material(*base, extras=protected) == (value, original, selection, plan)
            and all(_snapshot(base, row, args, protected) == prior
                    for row, args, prior in zip(rows, bindings, snapshots)),
            'Original candidate intake history changed during review')
    return result


def index_preview(*base, rows, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private intake history authoring required')
    index = specification(base[-1], rows)
    pin = digest(index)
    bindings = _index(index, pin, base[-1])
    result = _material(base, index['intakes'], bindings, [target] if target is not None else [])
    return index, {'history_index_bytes_sha256': pin, 'intake_history_sha256': result[history.PIN],
                   'snapshot_count': result['snapshot_count'], 'candidate_adopted': False}


def index_retain(*base, rows, target, expected, verify=False, confirmed=False):
    value, receipt = index_preview(*base, rows=rows, target=target, confirmed=confirmed)
    require(matrix.pin(expected) and receipt['history_index_bytes_sha256'] == expected,
            'Original intake history index preview changed')
    raw = canonical(value)
    if not verify:
        operator._save(Path(target), raw, INDEX_LIMIT)
    require(batch._private_bytes(Path(target), INDEX_LIMIT) == raw, 'Retained intake history index differs')
    return receipt


def preview(*base, history_index, history_index_pin, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private intake history preview required')
    raw, index = source._read_canonical(history_index, history_index_pin, INDEX_LIMIT)
    bindings = _index(index, history_index_pin, base[-1])
    protected = [history_index] + ([target] if target is not None else [])
    result = _material(base, index['intakes'], bindings, protected)
    require(batch._private_bytes(Path(history_index), INDEX_LIMIT) == raw,
            'Original intake history index changed')
    return result


def retain(*base, history_index, history_index_pin, target, expected, verify=False, confirmed=False):
    result = preview(*base, history_index=history_index, history_index_pin=history_index_pin,
                     target=target, confirmed=confirmed)
    return source._saved(result, history.PIN, target, expected, history.MAX_BYTES, verify)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('index-preview', 'index-export', 'index-verify', 'preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        exchangeop.review_flags(p)
        exchangeop.selection_flags(p)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name.startswith('index-'):
            p.add_argument('--intake', nargs=4, action='append', required=True,
                            metavar=('RETURN_INDEX', 'INDEX_SHA256', 'DATE', 'INTAKE_PACKAGE_SHA256'))
        else:
            p.add_argument('--history-index', type=Path, required=True)
            p.add_argument('--history-index-sha256', required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        base = (*exchangeop.review_args(a), a.selection, a.selection_sha256)
        if a.operation.startswith('index-'):
            field = 'history_index_bytes_sha256'
            rows = [{'return_index_path': str(Path(path).absolute()), 'return_index_bytes_sha256': pin,
                     'inspection_date': day, 'intake_package_sha256': package_pin}
                    for path, pin, day, package_pin in a.intake]
            if a.operation == 'index-preview':
                _, result = index_preview(*base, rows=rows, confirmed=True)
            else:
                result = index_retain(*base, rows=rows, target=a.output, expected=a.expected_sha256,
                                      verify=a.operation == 'index-verify', confirmed=True)
        else:
            field = history.PIN
            kwargs = {'history_index': a.history_index, 'history_index_pin': a.history_index_sha256,
                      'confirmed': True}
            if a.operation == 'preview':
                result = preview(*base, **kwargs)
            else:
                result = retain(*base, target=a.output, expected=a.expected_sha256,
                                verify=a.operation == 'verify', **kwargs)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private intake history refused; inspect exact original candidate sources.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
