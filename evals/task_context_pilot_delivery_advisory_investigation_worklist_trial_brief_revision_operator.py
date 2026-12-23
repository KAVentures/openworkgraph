"""Compare two independently pinned private brief snapshots without reopening original sources."""
import argparse
from pathlib import Path

from . import task_context_pilot_batch as batch
from . import task_context_pilot_delivery_advisory_investigation_operator as operator
from . import task_context_pilot_delivery_advisory_review_client as client
from . import task_context_pilot_delivery_advisory_trial_brief as brief
from . import task_context_pilot_delivery_advisory_trial_brief_revision as revision
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

require = revision.require
canonical = revision.canonical


def _read(path, expected):
    raw = batch._private_bytes(path, brief.MAX_BYTES)
    value = client.decode(raw, brief.MAX_BYTES)
    require(canonical(value) == raw, 'Retained private brief requires exact canonical JSON')
    brief._brief(value, expected)
    return raw, value


def _values(previous_path, previous_pin, current_path, current_pin, target=None):
    operator._separate([Path(previous_path), Path(current_path), *((Path(target),) if target is not None else ())])
    previous, current = _read(previous_path, previous_pin), _read(current_path, current_pin)
    result = revision.project(previous[1], previous_pin, current[1], current_pin)
    require(_read(previous_path, previous_pin) == previous and _read(current_path, current_pin) == current,
            'Original retained brief changed during snapshot comparison')
    return result


def preview(*args, confirmed=False):
    require(confirmed is True, 'Explicit private retained snapshot comparison required')
    return _values(*args)


def export(*args, confirmed=False):
    require(confirmed is True and matrix.pin(args[-1]), 'Independent snapshot comparison preview required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[revision.PIN] == expected, 'Original snapshot comparison preview changed')
    operator._save(target, canonical(result), revision.MAX_BYTES)
    return result


def verify(*args, confirmed=False):
    require(confirmed is True and matrix.pin(args[-1]), 'Independent retained snapshot comparison digest required')
    params, target, expected = args[:-2], Path(args[-2]), args[-1]
    result = _values(*params, target=target)
    require(result[revision.PIN] == expected
            and batch._private_bytes(target, revision.MAX_BYTES) == canonical(result),
            'Retained snapshot comparison differs from exact original briefs')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        for flag in ('previous-brief', 'current-brief'):
            p.add_argument('--' + flag, type=Path, required=True)
            p.add_argument('--' + flag + '-sha256', required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    args = (a.previous_brief, a.previous_brief_sha256, a.current_brief, a.current_brief_sha256)
    try:
        if a.operation == 'preview':
            result = preview(*args, confirmed=True)
        else:
            action = export if a.operation == 'export' else verify
            result = action(*args, a.output, a.expected_sha256, confirmed=True)
        print(canonical(result).decode('ascii') if a.show_private_json else result[revision.PIN])
    except (ValueError, TypeError, KeyError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Snapshot comparison refused; inspect exact pinned original briefs.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
