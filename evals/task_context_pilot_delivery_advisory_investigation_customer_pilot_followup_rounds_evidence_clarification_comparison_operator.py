"""Reproduce separately retained clarification declarations and compare them locally.

All distinct declaration/index/reason paths enter one original source guard.
A shared exact reason file is permitted only with the same digest and is
reported, never treated as proof of independent human review.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_review_operator as reviewop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_review as review
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_comparison as compare
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

SPEC = 'openworkgraph.delivery-advisory-customer-pilot-clarification-comparison-index.v1'
MAX_INDEX_BYTES = 128 * 1024
require = matrix.require
canonical = matrix.canonical
digest = matrix.digest


def _index(value, expected, intake_pin):
    matrix.exact(value, ('format', 'clarification_intake_sha256', 'reviews'))
    require(value['format'] == SPEC and matrix.pin(intake_pin)
            and value['clarification_intake_sha256'] == intake_pin
            and matrix.pin(expected) and digest(value) == expected
            and len(canonical(value)) <= MAX_INDEX_BYTES,
            'Independent exact clarification comparison index required')
    rows = value['reviews']
    require(isinstance(rows, list) and 2 <= len(rows) <= compare.MAX_REVIEWS,
            'Two to four exact independently retained review bindings required')
    paths = []
    pins = set()
    for row in rows:
        matrix.exact(row, ('declaration_path', 'declaration_bytes_sha256', 'reason_index_path',
                          'reason_index_bytes_sha256', 'review_sha256'))
        require(all(matrix.pin(row[key]) for key in ('declaration_bytes_sha256', 'reason_index_bytes_sha256',
                                                    'review_sha256'))
                and row['review_sha256'] not in pins, 'Distinct exact review digest required')
        pins.add(row['review_sha256'])
        paths.extend((reviewop._path(row['declaration_path']), reviewop._path(row['reason_index_path'])))
    operator._separate(paths)
    return rows, paths


def specification(intake_pin, bindings):
    value = {'format': SPEC, 'clarification_intake_sha256': intake_pin, 'reviews': [
        {'declaration_path': str(declaration), 'declaration_bytes_sha256': declaration_pin,
         'reason_index_path': str(index), 'reason_index_bytes_sha256': index_pin, 'review_sha256': review_pin}
        for declaration, declaration_pin, index, index_pin, review_pin in bindings]}
    _index(value, digest(value), intake_pin)
    return value


def _project(args, intake_pin, value, expected, extras=()):
    rows, paths = _index(value, expected, intake_pin)
    originals = []
    reason_paths = {}
    for row in rows:
        declaration_path = Path(row['declaration_path'])
        index_path = Path(row['reason_index_path'])
        raw, declared = source._read_canonical(declaration_path, row['declaration_bytes_sha256'], review.MAX_BYTES)
        index_raw, reason_index = source._read_canonical(index_path, row['reason_index_bytes_sha256'],
                                                        reviewop.INDEX_LIMIT)
        notes = reviewop._index(reason_index, row['reason_index_bytes_sha256'],
                                row['declaration_bytes_sha256'], review.reasons_required(declared))
        for pin, path in notes.items():
            require(path not in reason_paths or reason_paths[path] == pin,
                    'Shared exact reason path binds conflicting digests')
            reason_paths[path] = pin
        originals.append((row, raw, declared, index_raw, notes))
    protected = [*paths, *sorted(reason_paths), *map(Path, extras)]
    operator._separate(protected)
    original = reviewop._context(args, intake_pin, protected)
    sources = []
    # Each review retains its exact reason population independently, even
    # when the same original reason appears in another review.
    for row, raw, declared, index_raw, notes in originals:
        reasons = reviewop._read_reasons(notes)
        sources.append({'declaration': declared, 'declaration_sha256': row['declaration_bytes_sha256'],
                        'reasons': reasons, 'review_sha256': row['review_sha256']})
    result = compare.project(original, intake_pin, sources)
    for (row, raw, declared, index_raw, notes), retained in zip(originals, sources):
        require(storage._private_bytes(Path(row['declaration_path']), review.MAX_BYTES) == raw
                and storage._private_bytes(Path(row['reason_index_path']), reviewop.INDEX_LIMIT) == index_raw
                and reviewop._read_reasons(notes) == retained['reasons'],
                'Original retained comparison review or reason changed')
    return result


def index_preview(args, intake_pin, bindings, *, target=None, extras=(), confirmed=False):
    require(confirmed is True, 'Explicit private clarification comparison index required')
    value = specification(intake_pin, bindings)
    pin = digest(value)
    report = _project(args, intake_pin, value, pin, [*extras, *([target] if target is not None else [])])
    return value, {'comparison_index_bytes_sha256': pin, 'comparison_sha256': report[compare.PIN],
                   'review_count': report['review_count'], 'claim_count': report['claim_count'],
                   'citation_count': report['citation_count'], 'consensus_selected': False,
                   'execution_authorized': False}


def index_retain(args, intake_pin, bindings, target, expected, *, extras=(), verify=False, confirmed=False):
    value, receipt = index_preview(args, intake_pin, bindings, target=target, extras=extras, confirmed=confirmed)
    reviewop._save_value(value, target, expected, MAX_INDEX_BYTES, verify)
    return receipt


def preview(args, intake_pin, index_path, index_pin, *, target=None, extras=(), confirmed=False):
    require(confirmed is True, 'Explicit private clarification comparison required')
    raw, value = source._read_canonical(index_path, index_pin, MAX_INDEX_BYTES)
    result = _project(args, intake_pin, value, index_pin,
                      [index_path, *extras, *([target] if target is not None else [])])
    require(storage._private_bytes(Path(index_path), MAX_INDEX_BYTES) == raw,
            'Original retained clarification comparison index changed')
    return result


def retain(args, intake_pin, index_path, index_pin, target, expected, *, extras=(), verify=False, confirmed=False):
    result = preview(args, intake_pin, index_path, index_pin, target=target, extras=extras, confirmed=confirmed)
    return source._saved(result, compare.PIN, target, expected, compare.MAX_BYTES, verify)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('index-preview', 'index-export', 'index-verify', 'preview', 'export', 'verify'):
        p = sub.add_parser(name, allow_abbrev=False)
        reviewop._flags(p)
        if name.startswith('index-'):
            p.add_argument('--review', nargs=5, action='append', required=True,
                           metavar=('DECLARATION', 'DECLARATION_SHA256', 'REASON_INDEX',
                                    'REASON_INDEX_SHA256', 'REVIEW_SHA256'))
        else:
            p.add_argument('--comparison-index', type=Path, required=True)
            p.add_argument('--comparison-index-sha256', required=True)
        if name.endswith(('export', 'verify')):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        args = reviewop._args(a)
        if a.operation.startswith('index-'):
            field = 'comparison_index_bytes_sha256'
            if a.operation == 'index-preview':
                _, result = index_preview(*args, a.review, confirmed=True)
            else:
                result = index_retain(*args, a.review, a.output, a.expected_sha256,
                                      verify=a.operation == 'index-verify', confirmed=True)
        else:
            field = compare.PIN
            args += (a.comparison_index, a.comparison_index_sha256)
            if a.operation == 'preview':
                result = preview(*args, confirmed=True)
            else:
                result = retain(*args, a.output, a.expected_sha256,
                                verify=a.operation == 'verify', confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private clarification comparison refused; inspect exact human review and reason bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
