"""Private, read-only artifact history of source-bound human review progress.

Each input requires both the retained file byte digest and its independent
logical progress digest. The source-bound progress CLI should independently
verify the input artifacts before comparison if source custody is required.
No declaration, reason, portfolio, source or network is accessed here.
"""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as storage
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_operator as source
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_progress as progress
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_history as history
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

require = matrix.require


def _load(bindings, target=None):
    require(isinstance(bindings, (tuple, list)) and 2 <= len(bindings) <= history.MAX_SNAPSHOTS,
            'Explicit bounded retained progress history bindings required')
    parsed = []
    for row in bindings:
        require(isinstance(row, (tuple, list)) and len(row) == 3,
                'Progress path, independent file digest and logical digest required')
        path, byte_pin, logical_pin = row
        path = Path(path)
        require(matrix.pin(byte_pin) and matrix.pin(logical_pin), 'Exact progress digests required')
        parsed.append((path, byte_pin, logical_pin))
    # Repeated observation content may be supplied in distinct retained
    # files. Reusing an input pathname is refused by the standard guard.
    operator._separate([row[0] for row in parsed] + ([Path(target)] if target is not None else []))
    values, retained, total = [], [], 0
    for path, byte_pin, logical_pin in parsed:
        raw, value = source._read_canonical(path, byte_pin, progress.MAX_BYTES)
        require(raw == matrix.canonical(value), 'Exact canonical progress file bytes required')
        total += len(raw)
        require(total <= history.MAX_INPUT_BYTES, 'Combined retained progress byte budget exceeded')
        values.append((value, logical_pin))
        retained.append((path, raw))
    return values, retained


def _repeat(retained):
    for path, raw in retained:
        require(storage._private_bytes(path, progress.MAX_BYTES) == raw,
                'Original retained progress artifact changed during history inspection')


def preview(bindings, *, target=None, confirmed=False):
    require(confirmed is True, 'Explicit private retained progress history inspection required')
    values, retained = _load(bindings, target)
    result = history.project(values)
    _repeat(retained)
    return result


def retain(bindings, *, target, expected, verify=False, confirmed=False):
    result = preview(bindings, target=target, confirmed=confirmed)
    return source._saved(result, history.PIN, target, expected, history.MAX_BYTES, verify)


def page(bindings, expected, *, transition_ordinal, offset=0, limit=20, changed_only=False, confirmed=False):
    require(confirmed is True, 'Explicit private retained progress history page required')
    values, retained = _load(bindings)
    result = history.page(values, expected, transition_ordinal=transition_ordinal,
                          offset=offset, limit=limit, changed_only=changed_only)
    _repeat(retained)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for name in ('preview', 'export', 'verify', 'page'):
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('--snapshot', nargs=3, action='append', required=True,
                       metavar=('PATH', 'FILE_SHA256', 'PROGRESS_SHA256'))
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if name in ('export', 'verify'):
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
        if name == 'page':
            p.add_argument('--history-sha256', required=True)
            p.add_argument('--transition', type=int, required=True)
            p.add_argument('--offset', type=int, default=0)
            p.add_argument('--limit', type=int, default=20)
            p.add_argument('--changed-jobs-only', action='store_true')
    a = parser.parse_args(argv)
    try:
        if a.operation == 'page':
            require(a.show_private_json, 'Explicit private changed claim disclosure required')
            result = page(a.snapshot, a.history_sha256, transition_ordinal=a.transition,
                          offset=a.offset, limit=a.limit, changed_only=a.changed_jobs_only, confirmed=True)
            field = history.QUERY_PIN
        elif a.operation == 'preview':
            result = preview(a.snapshot, confirmed=True)
            field = history.PIN
        else:
            result = retain(a.snapshot, target=a.output, expected=a.expected_sha256,
                            verify=a.operation == 'verify', confirmed=True)
            field = history.PIN
        print(matrix.canonical(result).decode('ascii') if a.show_private_json else result[field])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private progress history refused; inspect exact retained progress and output bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
