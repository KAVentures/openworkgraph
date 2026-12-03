"""Reproduce every retained review declaration and note for one pilot follow-up."""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_customer_pilot_followup as followup
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_review_history as history
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-followup-review-history-index.v1'
MAX_INDEX_BYTES = 256 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _binding(row):
    matrix.exact(row, ('declaration_path', 'declaration_sha256', 'note_index_path',
                       'note_index_sha256', 'inspection_date', 'review_sha256'))
    for field in ('declaration_path', 'note_index_path'):
        path = row[field]
        require(isinstance(path, str) and 1 <= len(path) <= 4096 and Path(path).is_absolute(),
                'Explicit absolute review source path required')
    require(all(matrix.pin(row[key]) for key in ('declaration_sha256', 'note_index_sha256', 'review_sha256')),
            'Independent exact review source pins required')
    review._date(row['inspection_date'])
    return (Path(row['declaration_path']), row['declaration_sha256'], Path(row['note_index_path']),
            row['note_index_sha256'], row['inspection_date'])


def specification(followup_pin, rows):
    require(matrix.pin(followup_pin), 'Exact follow-up pin required')
    result = {'format': SPEC, 'followup_sha256': followup_pin, 'reviews': list(rows)}
    _index(result, digest(result), followup_pin)
    return result


def _index(value, expected, followup_pin):
    matrix.exact(value, ('format', 'followup_sha256', 'reviews'))
    require(value['format'] == SPEC and value['followup_sha256'] == followup_pin
            and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= MAX_INDEX_BYTES, 'Independent exact review history index required')
    rows = value['reviews']
    require(isinstance(rows, list) and 2 <= len(rows) <= history.MAX_SNAPSHOTS
            and len({row['review_sha256'] for row in rows}) == len(rows),
            'Distinct ordered review snapshot population required')
    return [_binding(row) for row in rows]


def _reproduce(index_path, index_pin, expected, review_index, review_index_pin, target=None):
    raw, index = source._read_canonical(review_index, review_index_pin, MAX_INDEX_BYTES)
    bindings = _index(index, review_index_pin, expected)
    extras = [review_index] + ([target] if target is not None else [])
    value, protected = source._sources(index_path, index_pin, extras)
    require(value[followup.PIN] == expected, 'Original follow-up preview changed')
    reports = []
    # The same immutable note or declaration may be retained by multiple
    # snapshots, but output must remain disjoint from every original source.
    for row, args in zip(index['reviews'], bindings):
        declaration, declaration_pin, notes, notes_pin, day = args
        _, note_index = source._read_canonical(notes, notes_pin, source.MAX_INDEX_BYTES)
        _, declared = source._read_canonical(declaration, declaration_pin, review.MAX_BYTES)
        required = {item['note_bytes_sha256'] for item in declared['rows'] if item['state'] in review.SUBMITTED}
        note_paths = source._note_index(note_index, notes_pin, required)
        operator._separate([*protected, declaration, notes, *note_paths.values()])
        report = source._review(index_path, index_pin, expected, *args)
        require(report[review.PIN] == row['review_sha256'], 'Original review preview changed')
        reports.append((report, row['review_sha256']))
    result = history.project(value, expected, reports)
    # Reproduce every input again to detect changes across historical reads.
    require(batch._private_bytes(Path(review_index), MAX_INDEX_BYTES) == raw,
            'Original review history index changed')
    for args, (report, _) in zip(bindings, reports):
        require(source._review(index_path, index_pin, expected, *args) == report,
                'Historical review changed during inspection')
    return result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private review history inspection required')
    return _reproduce(*args)


def retain(*args, target, expected, verify=False, confirmed=False):
    require(confirmed is True, 'Explicit private review history retention required')
    result = _reproduce(*args, target=target)
    return source._saved(result, history.PIN, target, expected, history.MAX_BYTES, verify)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('--index', type=Path, required=True)
        p.add_argument('--index-sha256', required=True)
        p.add_argument('--followup-sha256', required=True)
        p.add_argument('--review-index', type=Path, required=True)
        p.add_argument('--review-index-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = (a.index, a.index_sha256, a.followup_sha256, a.review_index, a.review_index_sha256)
        if a.operation == 'preview':
            result = preview(*args, confirmed=True)
        else:
            result = retain(*args, target=a.output, expected=a.expected_sha256,
                            verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[history.PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private review history refused; inspect exact original declarations.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
